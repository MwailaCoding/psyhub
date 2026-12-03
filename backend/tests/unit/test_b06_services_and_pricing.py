"""B06 Unit & Integration Tests: Professional Services & Pricing Catalogue."""
from __future__ import annotations

import uuid
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.tests.unit.test_b05_profiles_and_discovery import _create_authorized_professional


class TestB06ServicesAndPricing:
    """Tests B06 service creation, editing, soft-deactivation, validation, and cross-account ownership."""

    def test_service_catalogue_crud_and_validation(
        self, client: TestClient, db_session: Session
    ):
        """Verifies creating, listing, updating, and deactivating professional services."""
        _, headers, _ = _create_authorized_professional(db_session, client, last_name="Mutuku")

        # 1. Invalid duration (< 15 min schema bound) -> 422
        bad_dur = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Invalid Short Session",
                "description": "Too short session.",
                "service_type": "consultation",
                "duration_minutes": 0,
                "price": "3000.00",
                "currency": "KES",
            },
        )
        assert bad_dur.status_code == 422

        # 2. Invalid negative price -> 422
        bad_price = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Negative Price Session",
                "description": "Invalid negative price.",
                "service_type": "consultation",
                "duration_minutes": 50,
                "price": "-100.00",
                "currency": "KES",
            },
        )
        assert bad_price.status_code == 422

        # 3. Valid service creation
        create_res = client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Couples Therapy Session",
                "description": "90-minute structured couples therapy consultation.",
                "service_type": "couples_therapy",
                "duration_minutes": 90,
                "price": "7500.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        assert create_res.status_code == 201
        svc = create_res.json()
        svc_id = svc["id"]
        assert svc["duration_minutes"] == 90
        assert float(svc["price"]) == 7500.00
        assert svc["is_active"] is True

        # 4. Update service price and duration
        upd_res = client.put(
            f"/api/v1/professionals/me/services/{svc_id}",
            headers=headers,
            json={
                "title": "Extended Couples Therapy",
                "duration_minutes": 60,
                "price": "9000.00",
            },
        )
        assert upd_res.status_code == 200
        assert upd_res.json()["title"] == "Extended Couples Therapy"
        assert upd_res.json()["duration_minutes"] == 60
        assert float(upd_res.json()["price"]) == 9000.00

        # 5. Soft-deactivate service
        del_res = client.delete(f"/api/v1/professionals/me/services/{svc_id}", headers=headers)
        assert del_res.status_code == 200
        assert del_res.json()["is_active"] is False

        # 6. List services confirms service is still stored but inactive
        list_res = client.get("/api/v1/professionals/me/services", headers=headers)
        assert list_res.status_code == 200
        items = list_res.json()
        assert len(items) == 1
        assert items[0]["id"] == svc_id
        assert items[0]["is_active"] is False

    def test_cross_professional_service_modification_blocked(
        self, client: TestClient, db_session: Session
    ):
        """Verifies Practitioner B cannot edit or deactivate Practitioner A's service."""
        _, headers_a, _ = _create_authorized_professional(db_session, client, last_name="PractitionerA")
        _, headers_b, _ = _create_authorized_professional(db_session, client, last_name="PractitionerB")

        svc_a = client.post(
            "/api/v1/professionals/me/services",
            headers=headers_a,
            json={
                "title": "Practitioner A Assessment",
                "description": "Clinical intake assessment.",
                "service_type": "intake",
                "duration_minutes": 60,
                "price": "5000.00",
                "currency": "KES",
            },
        ).json()
        svc_a_id = svc_a["id"]

        # Practitioner B attempts to update Practitioner A's service -> 403 FORBIDDEN
        hack_upd = client.put(
            f"/api/v1/professionals/me/services/{svc_a_id}",
            headers=headers_b,
            json={"price": "0.00"},
        )
        assert hack_upd.status_code == 403
        assert hack_upd.json()["code"] == "FORBIDDEN"

        # Practitioner B attempts to deactivate Practitioner A's service -> 403 FORBIDDEN
        hack_del = client.delete(
            f"/api/v1/professionals/me/services/{svc_a_id}",
            headers=headers_b,
        )
        assert hack_del.status_code == 403
        assert hack_del.json()["code"] == "FORBIDDEN"
