"""Finance Domain Module."""
from backend.app.modules.finance.router import router
from backend.app.modules.finance.service import FinanceService

__all__ = ["router", "FinanceService"]
