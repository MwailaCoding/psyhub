from decimal import Decimal, InvalidOperation
from psychhub_db.core.types import StrictNumeric

sn = StrictNumeric()
try:
    res = sn.process_bind_param(Decimal("NaN"), None)
    print("NaN returned:", res)
except InvalidOperation as e:
    print("Decimal('NaN') rejected by quantize with InvalidOperation:", e)
