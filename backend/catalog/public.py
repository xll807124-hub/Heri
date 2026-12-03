from .models import Sku


def sku_exists(sku_id):
    """Catalog-owned read operation for stock and delivery configuration."""
    if not str(sku_id).isdigit():
        return False
    return Sku.objects.filter(pk=sku_id, active=True).exists()


def published_price_fen(sku_id):
    """Read-only current list price; checkout must still recalculate and snapshot."""
    if not str(sku_id).isdigit():
        return None
    sku = Sku.objects.select_related("product").filter(pk=sku_id, active=True, product__status="PUBLISHED").first()
    return sku.price_fen if sku else None


def sku_trade_snapshot(sku_id):
    """Return one catalog-owned SKU snapshot for D/E; never expose draft prices."""
    key = str(sku_id)
    if not key.isdigit() or len(key) > 20 or int(key) < 1:
        return {"sku_id": key, "price_fen": None, "price_version": None,
                "sku_active": None, "product_status": None, "orderable": False,
                "reason": "INVALID_SKU_ID"}
    sku = Sku.objects.select_related("product").filter(pk=key).first()
    if sku is None:
        return {"sku_id": key, "price_fen": None, "price_version": None,
                "sku_active": None, "product_status": None, "orderable": False,
                "reason": "SKU_NOT_FOUND"}
    orderable = sku.active and sku.product.status == "PUBLISHED"
    return {"sku_id": key, "price_fen": sku.price_fen if orderable else None,
            "price_version": sku.price_version if orderable else None,
            "sku_active": sku.active, "product_status": sku.product.status,
            "orderable": orderable,
            "reason": None if orderable else ("SKU_INACTIVE" if not sku.active else "PRODUCT_NOT_PUBLISHED")}
