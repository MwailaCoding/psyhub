"""
PsychHub OpenAPI Custom Metadata and Taxonomy Specification.
"""

from __future__ import annotations

from typing import Any, Dict, List
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

TAGS_METADATA: List[Dict[str, Any]] = [
    {
        "name": "System Health & Observability",
        "description": "Liveness, readiness probes and operational diagnostic status.",
    },
    {
        "name": "Authentication & Sessions",
        "description": "User registration, password recovery, session tokens, and security audits.",
    },
    {
        "name": "User Profiles & Identity",
        "description": "Multi-role central user accounts, profiles, and account lifecycle.",
    },
    {
        "name": "Professional Directory & Practices",
        "description": "Practitioner onboarding, primary-source credential verification, practice authorizations, and directory search.",
    },
    {
        "name": "Educational Programmes & Modules",
        "description": "Psychoeducational courses, curriculum modules, lessons, and resources.",
    },
    {
        "name": "Learning Enrolments & Progress",
        "description": "Programme enrolments, entitlement validation, and lesson completion progress.",
    },
    {
        "name": "Engagements & Clinical Intake",
        "description": "Duty of care boundaries, intake assessments, and informed consent.",
    },
    {
        "name": "Scheduling & Slot Reservations",
        "description": "Availability management, GiST time-exclusion slots, and appointment booking.",
    },
    {
        "name": "Financial Obligations & M-Pesa Transactions",
        "description": "Payment obligations, Daraja STK Push callbacks, double-entry ledger, and payouts.",
    },
    {
        "name": "Platform Operations & Staff Governance",
        "description": "Administrative support, moderation workflows, and compliance auditing.",
    },
    {
        "name": "Safeguarding Operations & Evidence",
        "description": "Isolated clinical safeguarding cases and audit records.",
    },
    {
        "name": "Notifications & User Communications",
        "description": "Transactional email and SMS notification dispatch.",
    },
]


def custom_openapi_schema(app: FastAPI) -> Dict[str, Any]:
    """Generate cached, schema-compliant OpenAPI document with SecuritySchemes."""
    if app.openapi_schema:
        return app.openapi_schema

    settings = getattr(app.state, "settings", None)
    title = settings.app_name if settings else "PsychHub API"

    openapi_schema = get_openapi(
        title=title,
        version="1.0.0",
        description=(
            "PsychHub Digital Mental Wellness Platform — Modular Monolith Backend API.\n\n"
            "Authoritative relational persistence provided by `psychhub_db`.\n"
            "Binary assets stored in private Cloudflare R2 object storage.\n"
            "Transactional Row-Level Security enforced at database level."
        ),
        routes=app.routes,
        tags=TAGS_METADATA,
    )

    components = openapi_schema.setdefault("components", {})
    security_schemes = components.setdefault("securitySchemes", {})
    security_schemes["BearerAuth"] = {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "OpaqueSessionToken",
        "description": "Opaque session token passed in Authorization: Bearer <token>",
    }
    security_schemes["CookieAuth"] = {
        "type": "apiKey",
        "in": "cookie",
        "name": "psychhub_session",
        "description": "HTTP-only session cookie authentication",
    }

    app.openapi_schema = openapi_schema
    return openapi_schema
