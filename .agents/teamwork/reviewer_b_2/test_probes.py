"""Adversarial stress-test probes for Group B invariants."""
import sys
import os
sys.path.insert(0, os.path.abspath("."))
sys.path.insert(0, os.path.abspath("backend"))

import uuid
from decimal import Decimal
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.api.dependencies.database import get_db
from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.identity import UserRole
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalProfile, ProfessionalService

client = TestClient(app)

def run_probes():
    print("=== Running Adversarial Probes ===")
    
    # Get a DB session
    db_gen = get_db()
    db = next(db_gen)
    
    # -------------------------------------------------------------
    # PROBE 1: Self-Review Prohibition (Invariant 2)
    # -------------------------------------------------------------
    print("\n--- Probe 1: Testing Reviewer Self-Review Prohibition ---")
    user_email = f"self_reviewer_{uuid.uuid4().hex[:6]}@psychhub.co.ke"
    user, _, token = IdentityService.register_user(
        db=db,
        email=user_email,
        password="Password123!",
        first_name="Self",
        last_name="Reviewer",
    )
    IdentityService.verify_email(db, token)
    
    # Grant compliance_officer role to this user
    comp_role = IdentityService._ensure_role(db, "compliance_officer")
    db.add(UserRole(user_id=user.id, role_id=comp_role.id))
    db.flush()
    
    login_res = client.post("/api/v1/auth/login", json={"email": user_email, "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login_res.json()['session_token']}"}
    
    # User creates application for themselves
    cat = ProfessionalServiceManager.ensure_default_category(db)
    app_res = client.post(
        "/api/v1/professionals/applications",
        headers=headers,
        json={"category_id": str(cat.id), "personal_statement": "I am applying to be a therapist.", "years_of_experience": 5},
    )
    app_id = app_res.json()["id"]
    
    # Upload credential
    client.post(
        "/api/v1/professionals/credentials",
        headers=headers,
        json={
            "credential_type": "license",
            "issuing_authority": "KMPDC",
            "credential_number": f"SELF-{uuid.uuid4().hex[:6]}",
            "issue_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "storage_ref": "credentials/self.pdf",
            "file_name": "self.pdf",
            "file_size_bytes": 1000,
            "mime_type": "application/pdf",
            "sha256_checksum": "0" * 64,
        },
    )
    
    # Submit application
    client.post(f"/api/v1/professionals/applications/{app_id}/submit", headers=headers)
    
    # Now user attempts to claim their OWN application
    claim_res = client.post(f"/api/v1/compliance/applications/{app_id}/claim", headers=headers)
    print(f"Self-claim HTTP status: {claim_res.status_code}, response: {claim_res.text}")
    
    # Now user attempts to approve their OWN application
    approve_res = client.post(f"/api/v1/compliance/applications/{app_id}/approve", headers=headers)
    print(f"Self-approve HTTP status: {approve_res.status_code}, response: {approve_res.text}")
    
    if claim_res.status_code == 200 or approve_res.status_code == 200:
        print("FAIL: Probe 1 confirmed VULNERABILITY: Compliance officer successfully approved their OWN application!")
    else:
        print("PASS: Probe 1 blocked self-review.")

    # -------------------------------------------------------------
    # PROBE 2: Restricted Authorization in 3-Factor Conjunction (Invariant 4)
    # -------------------------------------------------------------
    print("\n--- Probe 2: Testing 'restricted' Authorization Status in 3-Factor Conjunction ---")
    # Set authorization status to 'restricted'
    profile = ProfessionalServiceManager.get_or_create_profile(db, user.id)
    auth = db.query(ProfessionalAuthorization).filter(ProfessionalAuthorization.professional_profile_id == profile.id).first()
    if auth:
        auth.authorization_status = "restricted"
        db.flush()
        
        # Add active service
        client.post(
            "/api/v1/professionals/me/services",
            headers=headers,
            json={
                "title": "Supervised Consultation",
                "description": "50-minute supervised session.",
                "service_type": "consultation",
                "duration_minutes": 50,
                "price": "3500.00",
                "currency": "KES",
                "is_active": True,
            },
        )
        
        # Attempt to publish profile
        pub_res = client.post("/api/v1/professionals/me/profile/publish", headers=headers)
        print(f"Publish with 'restricted' status: {pub_res.status_code}, response: {pub_res.text}")
        
        if pub_res.status_code == 403:
            print("FAIL: Probe 2 confirmed DEFECT: 'restricted' authorization is REJECTED by publish_profile!")
        elif pub_res.status_code == 200:
            print("PASS: 'restricted' authorization is accepted.")

    # -------------------------------------------------------------
    # PROBE 3: Service Duration Guardrails (Invariant 7)
    # -------------------------------------------------------------
    print("\n--- Probe 3: Testing Non-standard Service Duration (e.g. 45 min, 120 min) ---")
    dur_45 = client.post(
        "/api/v1/professionals/me/services",
        headers=headers,
        json={
            "title": "Arbitrary 45-min Session",
            "description": "45-minute therapy session.",
            "service_type": "therapy",
            "duration_minutes": 45,
            "price": "4000.00",
            "currency": "KES",
            "is_active": True,
        },
    )
    print(f"Create service with duration=45 min: {dur_45.status_code}, response: {dur_45.text}")
    if dur_45.status_code == 201:
        print("FAIL: Probe 3 confirmed DEFECT: 45-minute duration was ACCEPTED instead of enforcing {30, 50, 60, 90} guardrail!")
    else:
        print("PASS: Non-standard duration blocked.")

if __name__ == "__main__":
    run_probes()
