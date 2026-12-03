import hashlib
import json
import uuid
from urllib.parse import urlsplit

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from foundation.permissions import check_employee_permission
from identity.api import error
from inventory.operations import availability
from shipping.operations import has_common_delivery_region
from staff.api import StaffView, valid_key
from .models import CatalogRequest, Category, Product, Sku, SkuPriceVersion, HomeConfig, HomeRequest


def image_ok(value):
    if not isinstance(value, str) or len(value) > 500:
        return False
    try:
        url = urlsplit(value)
        return url.scheme == "https" and url.hostname in settings.CATALOG_ALLOWED_IMAGE_HOSTS and not url.username and not url.password and url.port in (None, 443)
    except ValueError:
        return False


def _event(kind, entity, version):
    module = "content" if kind == "home" else "catalog"
    with connection.cursor() as cursor:
        cursor.execute("""INSERT INTO transaction_outbox
          (event_id,source_module,source_id,source_version,event_type,business_key,payload)
          VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)""",
          [str(uuid.uuid4()), module, str(entity), version, f"{module}.{kind}.changed",
           f"{kind}:{entity}:{version}", json.dumps({"id": str(entity), "version": version})])


def _body(request, allowed, required=()):
    data = request.data
    return data if isinstance(data, dict) and set(data) <= set(allowed) and set(required) <= set(data) else None


def _int(value, minimum=0):
    return type(value) is int and value >= minimum


def _text(value, limit, empty=False):
    return isinstance(value, str) and len(value) <= limit and (empty or bool(value.strip()))


def _category_fields(data):
    if not _text(data.get("title", ""), 100) or not _int(data.get("sort_order", 0)) or type(data.get("visible", False)) is not bool or type(data.get("requires_qualification", False)) is not bool:
        return None
    if data.get("parent_id") is not None and not _int(data["parent_id"], 1):
        return None
    image = data.get("image_url", "")
    if image and not image_ok(image):
        return None
    return {"title": data["title"].strip(), "slug": slugify(data["title"], allow_unicode=True),
            "sort_order": data.get("sort_order", 0), "visible": data.get("visible", False),
            "requires_qualification": data.get("requires_qualification", False), "parent_id": data.get("parent_id"), "image_url": image}


def _sku_fields(value):
    if not isinstance(value, dict) or set(value) - {"sku_code", "spec", "price_fen", "cost_fen", "image_url", "active"} or not {"sku_code", "spec", "price_fen", "cost_fen"} <= set(value):
        return None
    if not _text(value["sku_code"], 100) or not _text(value["spec"], 200) or not _int(value["price_fen"], 1) or not _int(value["cost_fen"]) or type(value.get("active", True)) is not bool:
        return None
    if value.get("image_url") and not image_ok(value["image_url"]):
        return None
    return {**value, "sku_code": value["sku_code"].strip(), "spec": value["spec"].strip()}


def _product_fields(data, partial=False):
    required = () if partial else ("category_id", "title", "images", "description", "after_sale_summary", "skus")
    if not isinstance(data, dict) or set(data) - {"category_id", "title", "images", "description", "after_sale_summary", "skus", "qualification_refs", "qualifications_verified"} or not set(required) <= set(data):
        return None
    if "category_id" in data and not _int(data["category_id"], 1):
        return None
    if "title" in data and not _text(data["title"], 200):
        return None
    if "description" in data and not _text(data["description"], 10000, True):
        return None
    if "after_sale_summary" in data and not _text(data["after_sale_summary"], 500, True):
        return None
    if "images" in data and (not isinstance(data["images"], list) or len(data["images"]) > 12 or not all(image_ok(x) for x in data["images"])):
        return None
    if "qualification_refs" in data and (not isinstance(data["qualification_refs"], list) or len(data["qualification_refs"]) > 20 or not all(_text(x, 200) for x in data["qualification_refs"])):
        return None
    if "qualifications_verified" in data and type(data["qualifications_verified"]) is not bool:
        return None
    if "skus" in data and (not isinstance(data["skus"], list) or not 1 <= len(data["skus"]) <= 100 or not all(_sku_fields(s) for s in data["skus"]) or len({s["sku_code"] for s in data["skus"]}) != len(data["skus"])):
        return None
    return data


def _visible(category):
    seen = set()
    while category:
        if category.pk in seen or not category.visible:
            return False
        seen.add(category.pk)
        category = category.parent
    return True


def _staff_page(request):
    if set(request.query_params) - {"page", "page_size"}:
        return None
    try:
        page = int(request.query_params.get("page", "1"))
        size = int(request.query_params.get("page_size", "20"))
    except (TypeError, ValueError):
        return None
    return (page, size) if 1 <= page <= 1000 and 1 <= size <= 100 else None


def _result(entity, status=200, replay=False):
    data = {"id": str(entity.pk), "version": entity.version}
    if isinstance(entity, Product):
        data["status"] = entity.status
    return Response({"data": data, "request_id": uuid.uuid4().hex}, status=200 if replay else status)


class CatalogWriteView(StaffView):
    kind = None

    def write(self, request, operation, data, resource_id="*", entity_id=None):
        key = valid_key(request)
        if not key:
            return error("INVALID_INPUT", 422)
        digest = hashlib.sha256(json.dumps([entity_id, data], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        try:
            with transaction.atomic():
                if check_employee_permission(request.user, "catalog.write", self.kind, str(resource_id)) is None:
                    return error("PERMISSION_DENIED", 403)
                if data.get("qualifications_verified") is True and check_employee_permission(request.user, "catalog.qualification.verify", self.kind, str(resource_id)) is None:
                    return error("PERMISSION_DENIED", 403)
                if "skus" in data and check_employee_permission(request.user, "catalog.cost.write", self.kind, str(resource_id)) is None:
                    return error("PERMISSION_DENIED", 403)
                existing = CatalogRequest.objects.select_for_update().filter(actor=request.user, operation=operation, key=key).first()
                if existing:
                    if existing.digest != digest:
                        return error("IDEMPOTENCY_CONFLICT", 409)
                    return Response({"data": {"id": existing.result_id, "version": existing.result_version,
                                              **({"status": existing.result_status} if existing.result_status else {})},
                                     "request_id": uuid.uuid4().hex}, status=200)
                result = self.apply(data, entity_id)
                if isinstance(result, Response):
                    return result
                CatalogRequest.objects.create(actor=request.user, operation=operation, key=key, digest=digest,
                                              result_id=str(result.pk), result_version=result.version,
                                              result_status=result.status if isinstance(result, Product) else "")
                return _result(result, 201 if entity_id is None and operation.endswith("create") else 200)
        except IntegrityError:
            return error("UNIQUE_CONFLICT", 409)


class CategoryView(CatalogWriteView):
    kind = "category"

    @transaction.atomic
    def get(self, request, id=None):
        if check_employee_permission(request.user, "catalog.read", "category", str(id or "*")) is None:
            return error("PERMISSION_DENIED", 403)
        if id is not None:
            category = Category.objects.filter(pk=id).first()
            return Response({"data": self._row(category), "request_id": uuid.uuid4().hex}) if category else error("CATEGORY_NOT_FOUND", 404)
        paging = _staff_page(request)
        if paging is None:
            return error("INVALID_INPUT", 422)
        page, size = paging
        rows = list(Category.objects.order_by("sort_order", "pk")[(page - 1) * size:page * size + 1])
        return Response({"data": {"items": [self._row(c) for c in rows[:size]], "page": page,
                                  "has_next": len(rows) > size}, "request_id": uuid.uuid4().hex})

    @staticmethod
    def _row(category):
        return {"id": str(category.pk), "parent_id": str(category.parent_id) if category.parent_id else None,
                "title": category.title, "image_url": category.image_url, "sort_order": category.sort_order,
                "visible": category.visible, "requires_qualification": category.requires_qualification,
                "version": category.version}

    def post(self, request):
        data = _body(request, {"parent_id", "title", "image_url", "sort_order", "visible", "requires_qualification"}, {"title"})
        fields = _category_fields(data) if data is not None else None
        return self.write(request, "category.create", fields) if fields and fields["slug"] else error("INVALID_INPUT", 422)

    def patch(self, request, id):
        data = _body(request, {"parent_id", "title", "image_url", "sort_order", "visible", "requires_qualification", "version"}, {"version"})
        if data is None or not _int(data["version"], 1):
            return error("INVALID_INPUT", 422)
        return self.write(request, "category.update", data, id, id)

    def apply(self, data, entity_id):
        if entity_id is None:
            fields = data
            if fields["parent_id"] and not Category.objects.filter(pk=fields["parent_id"]).exists():
                return error("CATEGORY_NOT_FOUND", 404)
            category = Category.objects.create(**fields)
        else:
            category = Category.objects.select_for_update().filter(pk=entity_id).first()
            if not category:
                return error("CATEGORY_NOT_FOUND", 404)
            if category.version != data["version"]:
                return error("VERSION_CONFLICT", 409)
            fields = _category_fields({**{x: getattr(category, x) for x in ("title", "sort_order", "visible", "requires_qualification", "parent_id", "image_url")}, **{k: v for k, v in data.items() if k != "version"}})
            if fields is None or not fields["slug"]:
                return error("INVALID_INPUT", 422)
            ancestor = fields["parent_id"]
            while ancestor:
                if ancestor == category.pk:
                    return error("CATEGORY_CYCLE", 422)
                ancestor = Category.objects.filter(pk=ancestor).values_list("parent_id", flat=True).first()
            if not fields["visible"]:
                descendants = {category.pk}
                while True:
                    found = set(Category.objects.filter(parent_id__in=descendants).values_list("pk", flat=True))
                    next_ids = descendants | found
                    if next_ids == descendants:
                        break
                    descendants = next_ids
                if Product.objects.filter(category_id__in=descendants, status="PUBLISHED").exists():
                    return error("CATEGORY_IN_USE", 409)
            if fields["visible"] and fields["parent_id"]:
                parent = Category.objects.select_related("parent").filter(pk=fields["parent_id"]).first()
                if not parent:
                    return error("CATEGORY_NOT_FOUND", 404)
                if not _visible(parent) and Product.objects.filter(category=category, status="PUBLISHED").exists():
                    return error("CATEGORY_IN_USE", 409)
            if fields["requires_qualification"] and not category.requires_qualification and Product.objects.filter(category=category, status="PUBLISHED", qualifications_verified=False).exists():
                return error("QUALIFICATION_NOT_VERIFIED", 409)
            for name, value in fields.items():
                setattr(category, name, value)
            category.version += 1
            category.save()
        _event("category", category.pk, category.version)
        return category


class ProductView(CatalogWriteView):
    kind = "product"

    @transaction.atomic
    def get(self, request, id=None):
        if check_employee_permission(request.user, "catalog.read", "product", str(id or "*")) is None:
            return error("PERMISSION_DENIED", 403)
        cost = check_employee_permission(request.user, "catalog.cost.read", "product", str(id or "*")) is not None
        qualification = check_employee_permission(request.user, "catalog.qualification.read", "product", str(id or "*")) is not None
        if id is not None:
            product = Product.objects.select_related("category").prefetch_related("skus").filter(pk=id).first()
            return Response({"data": self._row(product, cost, qualification), "request_id": uuid.uuid4().hex}) if product else error("PRODUCT_NOT_FOUND", 404)
        paging = _staff_page(request)
        if paging is None:
            return error("INVALID_INPUT", 422)
        page, size = paging
        rows = list(Product.objects.select_related("category").order_by("-pk")[(page - 1) * size:page * size + 1])
        return Response({"data": {"items": [self._row(p, cost, qualification, summary=True) for p in rows[:size]],
                                  "page": page, "has_next": len(rows) > size}, "request_id": uuid.uuid4().hex})

    @staticmethod
    def _row(product, cost, qualification, summary=False):
        row = {"id": str(product.pk), "category_id": str(product.category_id), "title": product.title,
               "status": product.status, "version": product.version, "published_at": product.published_at}
        if summary:
            return row
        row.update({"images": product.images, "description": product.description,
                    "after_sale_summary": product.after_sale_summary, "qualifications_verified": product.qualifications_verified,
                    "skus": [{"id": str(s.pk), "sku_code": s.sku_code, "spec": s.spec, "price_fen": s.price_fen,
                              "price_version": s.price_version, "image_url": s.image_url, "active": s.active,
                              **({"cost_fen": s.cost_fen} if cost else {})}
                             for s in product.skus.all().order_by("pk")]})
        if qualification:
            row["qualification_refs"] = product.qualification_refs
        return row

    def post(self, request):
        data = _product_fields(request.data)
        return self.write(request, "product.create", data) if data else error("INVALID_INPUT", 422)

    def patch(self, request, id):
        data = _body(request, {"category_id", "title", "images", "description", "after_sale_summary", "skus", "qualification_refs", "qualifications_verified", "version"}, {"version"})
        if data is None or not _int(data["version"], 1) or _product_fields({k: v for k, v in data.items() if k != "version"}, True) is None:
            return error("INVALID_INPUT", 422)
        return self.write(request, "product.update", data, id, id)

    def apply(self, data, entity_id):
        if entity_id is None:
            if not Category.objects.filter(pk=data["category_id"]).exists():
                return error("CATEGORY_NOT_FOUND", 404)
            if any(Sku.objects.filter(sku_code=s["sku_code"]).exists() for s in data["skus"]):
                return error("SKU_CODE_CONFLICT", 409)
            product = Product.objects.create(**{k: v for k, v in data.items() if k not in ("skus", "qualifications_verified")})
        else:
            product = Product.objects.select_for_update().filter(pk=entity_id).first()
            if not product:
                return error("PRODUCT_NOT_FOUND", 404)
            if product.version != data["version"]:
                return error("VERSION_CONFLICT", 409)
            if "category_id" in data and not Category.objects.filter(pk=data["category_id"]).exists():
                return error("CATEGORY_NOT_FOUND", 404)
            next_category = Category.objects.select_related("parent").get(pk=data.get("category_id", product.category_id))
            if product.status == "PUBLISHED":
                if not _visible(next_category):
                    return error("CATEGORY_NOT_VISIBLE", 409)
                if next_category.requires_qualification and (not product.qualifications_verified or "qualification_refs" in data):
                    return error("QUALIFICATION_NOT_VERIFIED", 409)
            for raw in data.get("skus", []):
                if Sku.objects.filter(sku_code=raw["sku_code"]).exclude(product=product).exists():
                    return error("SKU_CODE_CONFLICT", 409)
            for name, value in data.items():
                if name not in ("version", "skus", "qualifications_verified"):
                    setattr(product, name, value)
            if "qualification_refs" in data:
                product.qualifications_verified = False
            if data.get("qualifications_verified") is True:
                if not product.qualification_refs:
                    return error("QUALIFICATION_EVIDENCE_MISSING", 409)
                product.qualifications_verified = True
            product.version += 1
            product.save()
        for raw in data.get("skus", []):
            fields = _sku_fields(raw)
            sku = Sku.objects.select_for_update().filter(sku_code=fields["sku_code"]).first()
            if sku and sku.product_id != product.pk:
                raise IntegrityError("SKU code owned by another product")
            if sku:
                price_changed = (sku.price_fen, sku.cost_fen) != (fields["price_fen"], fields["cost_fen"])
                for name, value in fields.items():
                    setattr(sku, name, value)
                if price_changed:
                    sku.price_version += 1
                sku.save()
                if price_changed:
                    SkuPriceVersion.objects.create(sku=sku, version=sku.price_version, price_fen=sku.price_fen, cost_fen=sku.cost_fen)
            else:
                sku = Sku.objects.create(product=product, **fields)
                SkuPriceVersion.objects.create(sku=sku, version=1, price_fen=sku.price_fen, cost_fen=sku.cost_fen)
        _event("product", product.pk, product.version)
        return product


class ProductStatusView(CatalogWriteView):
    kind = "product"

    def post(self, request, id, action):
        if action not in ("publish", "unpublish"):
            return error("INVALID_INPUT", 422)
        data = _body(request, {"version"}, {"version"})
        if data is None or not _int(data["version"], 1):
            return error("INVALID_INPUT", 422)
        self.action = action
        return self.write(request, f"product.{action}", data, id, id)

    def apply(self, data, entity_id):
        product = Product.objects.select_for_update().select_related("category").filter(pk=entity_id).first()
        if not product:
            return error("PRODUCT_NOT_FOUND", 404)
        if product.version != data["version"]:
            return error("VERSION_CONFLICT", 409)
        if (self.action == "publish" and product.status == "PUBLISHED") or (self.action == "unpublish" and product.status != "PUBLISHED"):
            return error("INVALID_STATE", 409)
        if self.action == "publish":
            skus = list(Sku.objects.select_for_update().filter(product=product, active=True).order_by("pk"))
            if not _visible(product.category) or not product.images or not all(image_ok(x) for x in product.images) or not product.after_sale_summary.strip() or not skus:
                return error("PUBLISH_REQUIREMENTS_MISSING", 409)
            if product.category.requires_qualification and (not product.qualification_refs or not product.qualifications_verified):
                return error("QUALIFICATION_NOT_VERIFIED", 409)
            ids = [str(s.pk) for s in skus]
            if not any(availability(x)["available"] > 0 for x in ids) or not has_common_delivery_region(ids):
                return error("FULFILLMENT_NOT_READY", 409)
            product.status = "PUBLISHED"
            product.published_at = timezone.now()
        else:
            product.status = "UNPUBLISHED"
        product.version += 1
        product.save()
        _event("product", product.pk, product.version)
        return product


class CategoriesView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        rows = Category.objects.select_related("parent").order_by("sort_order", "id")
        return Response({"data": [{"id": str(c.pk), "parent_id": str(c.parent_id) if c.parent_id else None,
                                    "title": c.title, "image_url": c.image_url, "sort_order": c.sort_order}
                                   for c in rows if _visible(c)], "request_id": uuid.uuid4().hex})


class ProductDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, id):
        product = Product.objects.select_related("category").filter(pk=id, status="PUBLISHED").first()
        if not product or not _visible(product.category):
            return error("PRODUCT_NOT_FOUND", 404)
        skus = []
        for sku in product.skus.filter(active=True).order_by("pk"):
            stock = availability(str(sku.pk))
            skus.append({"id": str(sku.pk), "spec": sku.spec, "price_fen": sku.price_fen,
                         "price_version": sku.price_version, "image_url": sku.image_url,
                         "stock_status": stock["stock_status"],
                         "orderable": stock["available"] > 0 and has_common_delivery_region([str(sku.pk)])})
        return Response({"data": {"id": str(product.pk), "title": product.title, "images": product.images,
                                  "description": product.description, "category": {"id": str(product.category_id), "title": product.category.title},
                                  "skus": skus, "after_sale_summary": product.after_sale_summary},
                         "request_id": uuid.uuid4().hex})


def _card(product):
    skus = list(product.skus.filter(active=True).order_by("price_fen", "pk"))
    if not skus:
        return None
    stocks = [availability(str(item.pk)) for item in skus]
    eligible = [item for item, stock in zip(skus, stocks)
                if stock["available"] > 0 and has_common_delivery_region([str(item.pk)])]
    orderable = bool(eligible)
    sku = eligible[0] if eligible else skus[0]
    return {"id": str(product.pk), "title": product.title, "cover_image_url": product.images[0] if product.images else "",
            "min_price_fen": sku.price_fen, "price_version": sku.price_version,
            "stock_status": "IN_STOCK" if any(s["available"] > 0 for s in stocks) else "OUT_OF_STOCK", "orderable": orderable}


class ProductsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        args = request.query_params
        if set(args) - {"category_id", "q", "sort", "page", "page_size"}:
            return error("INVALID_INPUT", 422)
        try:
            page = int(args.get("page", "1"))
            size = int(args.get("page_size", "20"))
            category_id = int(args["category_id"]) if "category_id" in args else None
        except (TypeError, ValueError):
            return error("INVALID_INPUT", 422)
        query = args.get("q", "").strip()
        sort = args.get("sort", "default")
        if page < 1 or page > 1000 or size < 1 or size > 100 or len(query) > 100 or sort not in {"default", "price_asc", "price_desc", "newest"} or (category_id is not None and category_id < 1):
            return error("INVALID_INPUT", 422)
        rows = Product.objects.filter(status="PUBLISHED", skus__active=True).distinct().select_related("category").prefetch_related("skus")
        if category_id is not None:
            rows = rows.filter(category_id=category_id)
        if query:
            rows = rows.filter(title__icontains=query)
        cards = [(p, _card(p)) for p in rows if _visible(p.category)]
        cards = [(p, c) for p, c in cards if c]
        if sort.startswith("price_"):
            cards.sort(key=lambda pair: (pair[1]["min_price_fen"], pair[0].pk), reverse=sort == "price_desc")
        elif sort == "newest":
            cards.sort(key=lambda pair: (pair[0].published_at or pair[0].created_at, pair[0].pk), reverse=True)
        else:
            cards.sort(key=lambda pair: (not pair[1]["orderable"], -(pair[0].published_at or pair[0].created_at).timestamp(), pair[0].pk))
        offset = (page - 1) * size
        return Response({"data": {"items": [c for _, c in cards[offset:offset + size]], "page": page,
                                  "has_next": len(cards) > offset + size}, "request_id": uuid.uuid4().hex})


def _home_visible_product(pid):
    product = Product.objects.select_related("category").filter(pk=pid, status="PUBLISHED").first()
    return product if product and _visible(product.category) else None


class HomeView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        config = HomeConfig.objects.filter(pk=1).first()
        if not config:
            return Response({"data": {"banners": [], "featured_products": [], "config_version": 0}, "request_id": uuid.uuid4().hex})
        now = timezone.now()
        banners = [dict(id=index + 1, image_url=b["image_url"], target_type=b["target_type"], target_id=str(b["target_id"]))
                   for index, b in enumerate(config.banners)
                   if parse_datetime(b["starts_at"]) <= now < parse_datetime(b["ends_at"])
                   and _home_visible_product(b["target_id"])]
        featured = [_card(p) for pid in config.featured_product_ids if (p := _home_visible_product(pid))]
        return Response({"data": {"banners": banners, "featured_products": [c for c in featured if c],
                                  "config_version": config.version}, "request_id": uuid.uuid4().hex})


class StaffHomeView(StaffView):
    @transaction.atomic
    def get(self, request):
        if check_employee_permission(request.user, "content.read", "home", "1") is None:
            return error("PERMISSION_DENIED", 403)
        config = HomeConfig.objects.filter(pk=1).first()
        return Response({"data": {"banners": config.banners if config else [],
                                  "featured_product_ids": config.featured_product_ids if config else [],
                                  "config_version": config.version if config else 0},
                         "request_id": uuid.uuid4().hex})

    def put(self, request):
        data = request.data
        key = valid_key(request)
        if not isinstance(data, dict) or set(data) != {"version", "banners", "featured_product_ids"} or not key or type(data["version"]) is not int or data["version"] < 0 or not isinstance(data["banners"], list) or len(data["banners"]) > 20 or not isinstance(data["featured_product_ids"], list) or len(data["featured_product_ids"]) > 20:
            return error("INVALID_INPUT", 422)
        if len(set(map(str, data["featured_product_ids"]))) != len(data["featured_product_ids"]):
            return error("INVALID_INPUT", 422)
        for banner in data["banners"]:
            if not isinstance(banner, dict) or set(banner) != {"image_url", "target_type", "target_id", "starts_at", "ends_at"} or banner["target_type"] != "product" or not image_ok(banner["image_url"]):
                return error("INVALID_INPUT", 422)
            try:
                start = parse_datetime(banner["starts_at"]) if isinstance(banner["starts_at"], str) else None
                end = parse_datetime(banner["ends_at"]) if isinstance(banner["ends_at"], str) else None
            except ValueError:
                return error("INVALID_INPUT", 422)
            if not start or not end or not timezone.is_aware(start) or not timezone.is_aware(end) or start >= end:
                return error("INVALID_INPUT", 422)
        digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        try:
            with transaction.atomic():
                if check_employee_permission(request.user, "content.write", "home", "1") is None:
                    return error("PERMISSION_DENIED", 403)
                prior = HomeRequest.objects.select_for_update().filter(actor=request.user, key=key).first()
                if prior:
                    return Response({"data": {"config_version": prior.result_version}, "request_id": uuid.uuid4().hex}) if prior.digest == digest else error("IDEMPOTENCY_CONFLICT", 409)
                config, _ = HomeConfig.objects.get_or_create(pk=1, defaults={"version": 0})
                config = HomeConfig.objects.select_for_update().get(pk=1)
                if config.version != data["version"]:
                    return error("VERSION_CONFLICT", 409)
                if any(not _home_visible_product(pid) for pid in data["featured_product_ids"]) or any(not _home_visible_product(b["target_id"]) for b in data["banners"]):
                    return error("TARGET_NOT_VISIBLE", 409)
                config.banners = data["banners"]
                config.featured_product_ids = data["featured_product_ids"]
                config.version += 1
                config.save()
                HomeRequest.objects.create(actor=request.user, key=key, digest=digest, result_version=config.version)
                _event("home", 1, config.version)
                return Response({"data": {"config_version": config.version}, "request_id": uuid.uuid4().hex})
        except IntegrityError:
            return error("IDEMPOTENCY_CONFLICT", 409)
