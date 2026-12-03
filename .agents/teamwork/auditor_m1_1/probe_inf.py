from decimal import Decimal, InvalidOperation
from psychhub_db.core.types import StrictNumeric

sn = StrictNumeric()
try:
    res = sn.process_bind_param(Decimal("Infinity"), None)
    print("Infinity returned:", res)
except InvalidOperation as e:
    print("Decimal('Infinity') rejected by quantize with InvalidOperation:", e)
