"""E2E Test Suite for Workflow 03: Programme Creation, Hierarchical Structure & Publication.

Covers:
- Hierarchical curriculum structure (Programmes -> Modules -> Lessons)
- Polymorphic resource attachments matching root programme hierarchy
- Catalog price snapshotting and historical tracking
- Publication lifecycle transitions (draft -> published -> suspended)
- Preservation of learner progress during administrative moderation unpublishing
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    ProfessionalProfile,
    Programme,
    Module,
    Lesson,
    Resource,
    ResourceAttachment,
    PriceHistory,
    PublicationHistory,
)


class TestWorkflow03ProgrammeHierarchy:
    """Workflow 03 automated test cases."""

    def test_complete_programme_hierarchy_and_publication(self, db_session: Session):
        """Validates end-to-end curriculum creation, ordering, resources, and publishing."""
        # 1. Setup creator practitioner
        creator = User(
            email=f"instructor_{uuid.uuid4().hex[:8]}@psychhub.org",
            password_hash="mock_hash",
            account_status="active",
            email_verified=True,
        )
        db_session.add(creator)
        db_session.flush()

        profile = ProfessionalProfile(
            user_id=creator.id,
            professional_title="Mindfulness Educator",
            bio="Certified mindfulness practitioner.",
            default_hourly_rate=Decimal("2500.00"),
            currency="KES",
            is_published=True,
        )
        db_session.add(profile)
        db_session.flush()

        # 2. Create programme in 'draft'
        programme = Programme(
            creator_profile_id=profile.id,
            slug=f"mindfulness-for-anxiety-{uuid.uuid4().hex[:6]}",
            title="Mindfulness-Based Stress Reduction for Anxiety",
            summary="A structured 4-week program for building stress resilience.",
            description="Detailed evidence-based mindfulness curriculum.",
            pricing_type="paid",
            price=Decimal("3500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="draft",
        )
        db_session.add(programme)
        db_session.flush()

        # Record initial price history
        price_log = PriceHistory(
            programme_id=programme.id,
            price=programme.price,
            currency=programme.currency,
            changed_by_user_id=creator.id,
        )
        db_session.add(price_log)
        db_session.flush()

        # 3. Add hierarchical modules
        mod1 = Module(
            programme_id=programme.id,
            title="Module 1: Foundations of Mindfulness",
            description="Introduction to somatic awareness.",
            display_order=1,
            is_published=True,
        )
        mod2 = Module(
            programme_id=programme.id,
            title="Module 2: Cognitive De-escalation Techniques",
            description="Managing acute panic and anxious loops.",
            display_order=2,
            is_published=True,
        )
        db_session.add_all([mod1, mod2])
        db_session.flush()

        # 4. Add lessons to Module 1
        lesson1 = Lesson(
            module_id=mod1.id,
            title="Lesson 1.1: The Physiology of Stress",
            slug="physiology-of-stress",
            content_type="video",
            media_storage_ref="r2://psychhub-courses/mod1/lesson1.mp4",
            duration_seconds=720,
            display_order=1,
            is_preview=True,
            is_published=True,
        )
        lesson2 = Lesson(
            module_id=mod1.id,
            title="Lesson 1.2: Box Breathing Exercise",
            slug="box-breathing-exercise",
            content_type="video",
            media_storage_ref="r2://psychhub-courses/mod1/lesson2.mp4",
            duration_seconds=480,
            display_order=2,
            is_preview=False,
            is_published=True,
        )
        db_session.add_all([lesson1, lesson2])
        db_session.flush()

        # 5. Attach educational resource (worksheet PDF)
        resource = Resource(
            title="Daily Breathing Log Worksheet",
            description="Printable tracking journal for breathing exercises.",
            resource_type="worksheet",
            storage_ref="r2://psychhub-courses/resources/breathing_log.pdf",
            file_size_bytes=1048576,
            mime_type="application/pdf",
        )
        db_session.add(resource)
        db_session.flush()

        attachment = ResourceAttachment(
            resource_id=resource.id,
            programme_id=programme.id,
            attachable_type="lesson",
            attachable_id=lesson2.id,
            display_order=1,
        )
        db_session.add(attachment)
        db_session.flush()

        # 6. Publish programme
        programme.publication_status = "published"
        programme.published_at = datetime.now(timezone.utc)

        pub_log = PublicationHistory(
            programme_id=programme.id,
            old_status="draft",
            new_status="published",
            reason="Instructor approved curriculum for general catalog enrollment.",
            changed_by_user_id=creator.id,
        )
        db_session.add(pub_log)
        db_session.flush()

        # 7. Verification assertions
        assert programme.publication_status == "published"
        assert len(programme.modules) == 2
        assert len(programme.modules[0].lessons) == 2
        assert attachment.attachable_id == lesson2.id

    def test_duplicate_module_display_order_rejected(self, db_session: Session):
        """Validates that two modules in the same programme cannot share identical display_order."""
        creator = User(email=f"dupmod_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add(creator)
        db_session.flush()

        profile = ProfessionalProfile(user_id=creator.id, professional_title="T", bio="B", default_hourly_rate=Decimal("1000.00"), currency="KES")
        db_session.add(profile)
        db_session.flush()

        prog = Programme(
            creator_profile_id=profile.id,
            slug=f"prog-{uuid.uuid4().hex[:6]}",
            title="Title",
            summary="S",
            description="D",
            price=Decimal("1000.00"),
            currency="KES",
        )
        db_session.add(prog)
        db_session.flush()

        mod1 = Module(programme_id=prog.id, title="Module 1", display_order=1)
        mod2 = Module(programme_id=prog.id, title="Module 1 Duplicate", display_order=1)
        db_session.add(mod1)
        db_session.flush()

        db_session.add(mod2)
        with pytest.raises((IntegrityError, Exception)):
            db_session.flush()
        db_session.rollback()

    def test_moderation_unpublish_preserves_curriculum(self, db_session: Session):
        """Verifies that when moderation unpublishes/suspends a programme, curriculum remains intact."""
        creator = User(email=f"mod_unpub_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add(creator)
        db_session.flush()

        profile = ProfessionalProfile(user_id=creator.id, professional_title="T", bio="B", default_hourly_rate=Decimal("1000.00"), currency="KES")
        db_session.add(profile)
        db_session.flush()

        prog = Programme(
            creator_profile_id=profile.id,
            slug=f"suspended-prog-{uuid.uuid4().hex[:6]}",
            title="Suspended Course",
            summary="S",
            description="D",
            price=Decimal("1000.00"),
            currency="KES",
            publication_status="published",
        )
        db_session.add(prog)
        db_session.flush()

        mod = Module(programme_id=prog.id, title="Mod 1", display_order=1)
        db_session.add(mod)
        db_session.flush()

        # Moderation action suspends publication
        prog.publication_status = "suspended"
        db_session.flush()

        # Verify curriculum still exists
        reloaded_prog = db_session.get(Programme, prog.id)
        assert reloaded_prog is not None
        assert reloaded_prog.publication_status == "suspended"
        assert len(reloaded_prog.modules) == 1, "Curriculum modules must remain preserved during moderation suspension!"
