"""Adversarial stress-testing script for Milestone M2.

Tests boundary conditions, adversarial inputs, and invariant preservation.
"""
from decimal import Decimal
import os
import sys
import uuid
from datetime import datetime, timezone

if sys.platform == "win32":
    for path in [
        r"C:\Program Files\PostgreSQL\18\bin",
        r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
    ]:
        if os.path.isdir(path):
            try:
                os.add_dll_directory(path)
            except Exception:
                pass

REPO_ROOT = r"c:\Users\Ledisha\Desktop\PsychHub"
DB_SRC_PATH = os.path.join(REPO_ROOT, "database", "src")
if DB_SRC_PATH not in sys.path:
    sys.path.insert(0, DB_SRC_PATH)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from psychhub_db.models.identity import User
from psychhub_db.models.marketplace import Programme, Module, Lesson
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalAuthorization
from backend.app.modules.administration.moderation_service import moderation_service
from backend.app.modules.administration.schemas import (
    ModerationCaseCreateRequest,
    ProgrammeSuspensionRequest,
    ProgrammeReinstatementRequest,
    ProgrammeTakedownRequest,
)
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
    PsychHubAPIException,
)

DEFAULT_TEST_DB_URL = os.getenv(
    "PSYCHHUB_TEST_DATABASE_URL",
    os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_db"),
)

def run_stress_tests():
    engine = create_engine(DEFAULT_TEST_DB_URL, pool_pre_ping=True)
    SessionFactory = sessionmaker(bind=engine)
    session = SessionFactory()

    print("=== STARTING ADVERSARIAL STRESS TESTS ===")

    # 1. Stress Test: Edge Case on Refund Amount (Negative, Zero)
    admin_id = uuid.uuid4()
    client_id = uuid.uuid4()

    admin_user = User(
        id=admin_id,
        email=f"admin_{uuid.uuid4().hex[:6]}@test.ke",
        password_hash="dummy_hash",
        account_status="active",
    )
    client_user = User(
        id=client_id,
        email=f"client_{uuid.uuid4().hex[:6]}@test.ke",
        password_hash="dummy_hash",
        account_status="active",
    )
    session.add_all([admin_user, client_user])
    session.commit()

    try:
        moderation_service.emit_refund_recommendation(
            db=session,
            admin_user_id=admin_id,
            client_user_id=client_id,
            amount=Decimal("-100.00"),
            currency="KES",
            reason="Negative amount exploit attempt",
        )
        print("FAIL: Negative refund amount accepted!")
    except ValidationError:
        print("PASS: Negative refund amount correctly rejected with ValidationError.")

    try:
        moderation_service.emit_refund_recommendation(
            db=session,
            admin_user_id=admin_id,
            client_user_id=client_id,
            amount=Decimal("0.00"),
            currency="KES",
            reason="Zero amount exploit attempt",
        )
        print("FAIL: Zero refund amount accepted!")
    except ValidationError:
        print("PASS: Zero refund amount correctly rejected with ValidationError.")

    # 2. Stress Test: Case Intake on Non-Existent Polymorphic Targets
    for ctype in ["programme", "lesson", "resource", "profile"]:
        try:
            moderation_service.create_case(
                db=session,
                payload=ModerationCaseCreateRequest(
                    content_type=ctype,
                    content_id=uuid.uuid4(),
                    reason="Flagging completely non-existent entity with plenty of explanation text",
                ),
            )
            print(f"FAIL: create_case accepted non-existent {ctype}!")
        except NotFoundError:
            print(f"PASS: Non-existent {ctype} correctly rejected with NotFoundError.")

    # 3. Stress Test: Case Intake on Illegal / Injection Content Types
    for illegal_type in ["clinical_note", "session", "diagnosis"]:
        try:
            moderation_service.create_case(
                db=session,
                payload=ModerationCaseCreateRequest.model_construct(
                    content_type=illegal_type,
                    content_id=uuid.uuid4(),
                    reason="Attempting injection or clinical type with valid explanation length",
                ),
            )
            print(f"FAIL: create_case accepted illegal content type '{illegal_type}'!")
        except (ValidationError, PsychHubAPIException):
            print(f"PASS: Illegal content type '{illegal_type}' correctly rejected.")

    # 4. Stress Test: Double Suspension / Invalid Reinstatement
    prof = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=admin_id,
        professional_title="Psychologist",
        headline="Stress Tester",
        bio="Licensed clinical stress tester bio.",
        default_hourly_rate=Decimal("3500.00"),
        is_published=True,
    )
    session.add(prof)
    session.flush()

    prog = Programme(
        id=uuid.uuid4(),
        creator_profile_id=prof.id,
        slug=f"stress-prog-{uuid.uuid4().hex[:6]}",
        title="Stress Test Programme",
        summary="Summary",
        description="Desc",
        pricing_type="free",
        publication_status="published",
    )
    session.add(prog)
    session.flush()

    mod_ids = []
    lesson_ids = []
    for i in range(3):
        m = Module(id=uuid.uuid4(), programme_id=prog.id, title=f"Module {i}", display_order=i, is_published=True)
        session.add(m)
        session.flush()
        mod_ids.append(m.id)
        for j in range(2):
            l = Lesson(id=uuid.uuid4(), module_id=m.id, title=f"Lesson {j}", slug=f"l-{i}-{j}-{uuid.uuid4().hex[:4]}", display_order=j, is_published=True)
            session.add(l)
            session.flush()
            lesson_ids.append(l.id)
    session.commit()

    principal = AuthenticatedPrincipal(
        id=admin_id,
        email=admin_user.email,
        roles=["content_moderator", "platform_admin"],
        permissions=["moderation:read", "moderation:write"],
    )

    # First suspension
    moderation_service.suspend_programme(
        db=session,
        programme_id=prog.id,
        payload=ProgrammeSuspensionRequest(reason="Adversarial stress test suspension with sufficient chars"),
        principal=principal,
    )
    session.commit()

    # Second suspension must fail
    try:
        moderation_service.suspend_programme(
            db=session,
            programme_id=prog.id,
            payload=ProgrammeSuspensionRequest(reason="Second suspension attempt with sufficient chars"),
            principal=principal,
        )
        print("FAIL: Double suspension accepted!")
    except ConflictError:
        print("PASS: Double suspension rejected with ConflictError.")

    # Verify hierarchy untouched
    for mid in mod_ids:
        assert session.get(Module, mid) is not None, "Module was deleted!"
    for lid in lesson_ids:
        assert session.get(Lesson, lid) is not None, "Lesson was deleted!"
    print("PASS: Hierarchy completely preserved; 0 child records deleted.")

    # Reinstatement
    moderation_service.reinstate_programme(
        db=session,
        programme_id=prog.id,
        payload=ProgrammeReinstatementRequest(reason="Reinstating stress test programme with sufficient chars"),
        principal=principal,
    )
    session.commit()

    # Reinstating an already published programme must fail
    try:
        moderation_service.reinstate_programme(
            db=session,
            programme_id=prog.id,
            payload=ProgrammeReinstatementRequest(reason="Second reinstatement attempt with sufficient chars"),
            principal=principal,
        )
        print("FAIL: Reinstating already published programme accepted!")
    except PsychHubAPIException:
        print("PASS: Reinstating published programme rejected.")

    # 5. Stress Test: Decoupled Practice Suspension User Status Invariant
    moderation_service.suspend_professional_practice(
        db=session,
        profile_id=prof.id,
        admin_user_id=admin_id,
        reason="Regulatory suspension stress test with sufficient chars",
    )
    session.commit()

    # Verify user account status remains active
    refreshed_user = session.get(User, admin_id)
    assert refreshed_user.account_status == "active", f"User account status mutated to {refreshed_user.account_status}!"
    print("PASS: Practitioner user account status strictly remains 'active'.")

    session.close()
    print("=== ALL ADVERSARIAL STRESS TESTS COMPLETED SUCCESSFULLY ===")

if __name__ == "__main__":
    run_stress_tests()
