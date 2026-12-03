from django.conf import settings
from django.db import models
from django.db.models import Q


class Category(models.Model):
    parent = models.ForeignKey("self", null=True, on_delete=models.PROTECT)
    slug = models.SlugField(max_length=100)
    title = models.CharField(max_length=100)
    image_url = models.URLField(max_length=500, blank=True)
    sort_order = models.IntegerField(default=0)
    visible = models.BooleanField(default=False)
    requires_qualification = models.BooleanField(default=False)
    version = models.PositiveBigIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["parent", "slug"], condition=Q(parent__isnull=False), name="catalog_category_sibling_slug"),
            models.UniqueConstraint(fields=["slug"], condition=Q(parent__isnull=True), name="catalog_category_root_slug"),
        ]


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    title = models.CharField(max_length=200)
    images = models.JSONField(default=list)
    description = models.TextField()
    after_sale_summary = models.CharField(max_length=500)
    qualification_refs = models.JSONField(default=list)
    qualifications_verified = models.BooleanField(default=False)
    status = models.CharField(max_length=20, default="DRAFT")
    version = models.PositiveBigIntegerField(default=1)
    published_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(status__in=["DRAFT", "PUBLISHED", "UNPUBLISHED"]), name="catalog_product_valid_status")]


class Sku(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="skus")
    sku_code = models.CharField(max_length=100, unique=True)
    spec = models.CharField(max_length=200)
    price_fen = models.PositiveBigIntegerField()
    cost_fen = models.PositiveBigIntegerField()
    image_url = models.URLField(max_length=500, blank=True)
    price_version = models.PositiveBigIntegerField(default=1)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(price_fen__gt=0), name="catalog_sku_positive_price")]


class SkuPriceVersion(models.Model):
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT)
    version = models.PositiveBigIntegerField()
    price_fen = models.PositiveBigIntegerField()
    cost_fen = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["sku", "version"], name="catalog_sku_unique_price_version")]


class CatalogRequest(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    operation = models.CharField(max_length=50)
    key = models.CharField(max_length=128)
    digest = models.CharField(max_length=64)
    result_id = models.CharField(max_length=100)
    result_version = models.PositiveBigIntegerField()
    result_status = models.CharField(max_length=20, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actor", "operation", "key"], name="catalog_request_unique_actor_action_key")]


class HomeConfig(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    version = models.PositiveBigIntegerField(default=1)
    banners = models.JSONField(default=list)
    featured_product_ids = models.JSONField(default=list)


class HomeRequest(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    key = models.CharField(max_length=128)
    digest = models.CharField(max_length=64)
    result_version = models.PositiveBigIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actor", "key"], name="catalog_home_request_actor_key")]
