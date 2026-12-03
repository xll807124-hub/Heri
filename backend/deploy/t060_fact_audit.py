"""Read-only local C acceptance audit after browser and HTTP probes."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402
from django.db.models import Sum  # noqa: E402
from inventory.models import InventoryBalance, InventoryLedger  # noqa: E402

receipts = InventoryLedger.objects.filter(kind="receipt", business_key__startswith="t059-receipt-")
adjustments = InventoryLedger.objects.filter(kind="adjustment", business_key__startswith="t059-adjust-")
receipt_count = receipts.count()
adjustment_count = adjustments.count()
receipt_sum = receipts.aggregate(value=Sum("delta_on_hand"))["value"] or 0
adjustment_sum = adjustments.aggregate(value=Sum("delta_on_hand"))["value"] or 0
assert receipt_count and adjustment_count, "Browser C ledger pair missing"
assert receipt_sum + adjustment_sum == 0, "Browser C net inventory movement not zero"
assert not InventoryBalance.objects.filter(reserved__gt=django.db.models.F("on_hand")).exists()
with connection.cursor() as cursor:
    cursor.execute("SELECT count(*) FROM payment_fact")
    payment_count = cursor.fetchone()[0]
    cursor.execute("SELECT count(*) FROM invoice_dispatch")
    invoice_count = cursor.fetchone()[0]
print(f"PASS T060 fact audit: browser receipts={receipt_count}, adjustments={adjustment_count}, "
      f"net={receipt_sum + adjustment_sum}, payment_fact={payment_count}, invoice_dispatch={invoice_count}")
