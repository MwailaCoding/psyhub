"""Learning Domain Router Registration Mount Point (No Domain Business Logic)."""
from fastapi import APIRouter

router = APIRouter(prefix="/enrolments", tags=["Learning Enrolments & Progress"])

__all__ = ["router"]
