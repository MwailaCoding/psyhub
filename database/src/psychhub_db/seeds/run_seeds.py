"""Idempotent seed data for PsychHub reference and system entities."""

import logging
from decimal import Decimal
import psycopg

logger = logging.getLogger(__name__)

# Canonical roles
ROLES = [
    ("super_admin", "Platform super administrator with unrestricted operational access (excluding air-gapped safeguarding)", True),
    ("platform_admin", "Platform administrator for operational management and staff administration", True),
    ("admin", "Legacy operational administrator alias", True),
    ("clinical_director", "Clinical governance director authorizing practitioner practice", True),
    ("credential_verifier", "Specialist reviewing submitted practitioner credentials", True),
    ("compliance_officer", "Officer handling regulatory compliance, DSRs, and legal holds", True),
    ("safeguarding_lead", "Head of Safeguarding Unit with full safeguarding oversight and statutory escalation", True),
    ("safeguarding_officer", "Designated officer for confidential safeguarding incidents", True),
    ("support_agent", "First-line customer support and ticket management", True),
    ("complaints_officer", "Officer handling formal grievances and disciplinary review referrals", True),
    ("content_moderator", "Educational programme and profile content moderator", True),
    ("moderator", "Legacy content moderator alias", True),
    ("operations_director", "Operations director reviewing privacy, audit, and communications governance", True),
    ("communications_specialist", "Specialist managing notification templates and platform announcements", True),
    ("finance_manager", "Financial operations, payout batch creation/execution, and reconciliation", True),
    ("financial_controller", "Senior financial controller with ledger oversight and payout batch approval", True),
    ("professional", "Qualified mental wellness professional providing services and programmes", True),
    ("client", "Individual user seeking mental wellness services and bookings", True),
    ("learner", "User enrolled in educational programmes and courses", True),
]

# Professional categories
PROFESSIONAL_CATEGORIES = [
    ("psychologist", "Licensed Clinical & Counselling Psychologists", "Licensed psychologist holding master or doctorate in clinical/counselling psychology", True, "Kenya Psychological Association (KPA)"),
    ("psychiatrist", "Medical Doctors specializing in Psychiatry", "Registered medical practitioner with specialist psychiatry qualifications", True, "Kenya Medical Practitioners and Dentists Council (KMPDC)"),
    ("counsellor", "Certified Professional Counsellors", "Accredited counsellor or psychotherapist with recognized diploma/degree", True, "Kenya Association of Professional Counsellors (KAPC)"),
    ("peer_specialist", "Certified Peer Support Specialists", "Trained peer support specialist with lived experience", False, None),
    ("wellness_coach", "Accredited Mental Wellness & Life Coaches", "Certified wellness coach adhering to recognized coaching standards", False, None),
]

# Payment providers
PAYMENT_PROVIDERS = [
    ("mpesa_c2b", "Safaricom M-Pesa Express (STK Push)", "mobile_money", "config/mpesa_c2b"),
    ("mpesa_b2c", "Safaricom M-Pesa B2C Payouts", "mobile_money", "config/mpesa_b2c"),
    ("card_gateway", "Stripe / DPO Card Gateway", "card_gateway", "config/card_gateway"),
]

# Subscription plans
SUBSCRIPTION_PLANS = [
    # Approved Wave 2 Plan
    (
        "therapist_annual_kes",
        "Annual Therapist Subscription",
        "annual",
        Decimal("2000.00"),
        "KES",
        "Annual platform access, directory listing, booking enablement, and programme publishing (365 days).",
        True,
    ),
    # Legacy plans marked inactive
    (
        "basic_pro",
        "Professional Basic",
        "monthly",
        Decimal("2500.00"),
        "KES",
        "Listing, direct bookings, up to 2 programmes",
        False,
    ),
    (
        "standard_pro",
        "Professional Standard",
        "monthly",
        Decimal("5000.00"),
        "KES",
        "Listing, direct bookings, unlimited programmes, video sessions",
        False,
    ),
    (
        "premium_pro",
        "Professional Premium",
        "monthly",
        Decimal("9000.00"),
        "KES",
        "All Standard features + priority directory placement and reduced commission",
        False,
    ),
]

# Commission rules
COMMISSION_RULES = [
    ("standard_session_commission", "session", Decimal("10.00"), Decimal("0.00"), "KES", True),
    ("standard_programme_commission", "programme", Decimal("10.00"), Decimal("0.00"), "KES", True),
    ("premium_session_commission", "session", Decimal("7.00"), Decimal("0.00"), "KES", False),
]

# Consent types
CONSENT_TYPES = [
    ("terms_of_service", "Terms of Service", "General platform terms of service agreement", True),
    ("privacy_policy", "Privacy Policy", "Platform privacy policy acknowledgement under DPA", True),
    ("telehealth_informed_consent", "Telehealth Informed Consent", "Consent to receive mental wellness services via video conferencing", True),
    ("session_recording_consent", "Session Video Recording Consent", "Explicit consent from all participants for video recording", False),
    ("data_sharing_consent", "Anonymized Research & Analytics Consent", "Optional consent for anonymized platform usage research", False),
]

# Notification templates
NOTIFICATION_TEMPLATES = [
    ("booking_confirmed", "Booking Confirmed", "booking", "Your session has been confirmed", "Your session with {{professional_name}} on {{start_time}} is confirmed.", "in_app,email"),
    ("session_reminder_24h", "Session Reminder (24h)", "session", "Upcoming session in 24 hours", "Reminder: You have a scheduled session with {{name}} tomorrow at {{time}}.", "in_app,email,sms"),
    ("payout_completed", "Payout Completed", "finance", "Your payout has been processed", "Payout of {{currency}} {{amount}} has been sent to {{payout_destination}}.", "in_app,email,sms"),
    ("safeguarding_alert", "Safeguarding Incident Alert", "safeguarding", "Urgent: Safeguarding case assigned", "A new safeguarding case {{case_ref}} requires your immediate attention.", "in_app,email"),
]

# Ledger Chart of Accounts
LEDGER_ACCOUNTS = [
    ("1000", "Cash & Payment Clearing (M-Pesa/Bank)", "asset", "debit", "KES"),
    ("1100", "Accounts Receivable - Clients", "asset", "debit", "KES"),
    ("2000", "Accounts Payable - Professionals", "liability", "credit", "KES"),
    ("2100", "Customer Unearned Revenue / Escrow", "liability", "credit", "KES"),
    ("4000", "Platform Commission Revenue", "revenue", "credit", "KES"),
    ("4100", "Subscription Revenue", "revenue", "credit", "KES"),
    ("5000", "Payment Gateway Processing Fees", "expense", "debit", "KES"),
    ("5100", "Refunds & Adjustments Expense", "expense", "debit", "KES"),
]


def run_seeds(conn_str: str) -> None:
    """Executes idempotent UPSERTs for all reference data."""
    print("Beginning idempotent reference data seeding...")
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            # 1. Roles
            for name, desc, is_sys in ROLES:
                cur.execute("""
                    INSERT INTO roles (id, name, description, is_system_role, created_at)
                    VALUES (gen_random_uuid(), %s, %s, %s, clock_timestamp())
                    ON CONFLICT (name) DO UPDATE SET
                        description = EXCLUDED.description,
                        is_system_role = EXCLUDED.is_system_role;
                """, (name, desc, is_sys))
            print(f"  [OK] Seeded {len(ROLES)} roles")

            # 2. Professional Categories
            for code, name, desc, req_lic, reg_body in PROFESSIONAL_CATEGORIES:
                cur.execute("""
                    INSERT INTO professional_categories (id, code, name, description, requires_licensing, regulatory_body, is_active, created_at)
                    VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, TRUE, clock_timestamp())
                    ON CONFLICT (code) DO UPDATE SET
                        name = EXCLUDED.name,
                        description = EXCLUDED.description,
                        requires_licensing = EXCLUDED.requires_licensing,
                        regulatory_body = EXCLUDED.regulatory_body;
                """, (code, name, desc, req_lic, reg_body))
            print(f"  [OK] Seeded {len(PROFESSIONAL_CATEGORIES)} professional categories")

            # 3. Payment Providers
            for code, name, ptype, config_ref in PAYMENT_PROVIDERS:
                cur.execute("""
                    INSERT INTO payment_providers (id, code, name, provider_type, configuration_ref, is_active, created_at)
                    VALUES (gen_random_uuid(), %s, %s, %s, %s, TRUE, clock_timestamp())
                    ON CONFLICT (code) DO UPDATE SET
                        name = EXCLUDED.name,
                        provider_type = EXCLUDED.provider_type,
                        configuration_ref = EXCLUDED.configuration_ref;
                """, (code, name, ptype, config_ref))
            print(f"  [OK] Seeded {len(PAYMENT_PROVIDERS)} payment providers")

            # 4. Subscription Plans
            for pcode, name, interval, price, cur_code, features, is_active in SUBSCRIPTION_PLANS:
                cur.execute("""
                    INSERT INTO subscription_plans (id, plan_code, name, billing_interval, price, currency, features, is_active, created_at)
                    VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, %s, %s, clock_timestamp())
                    ON CONFLICT (plan_code) DO UPDATE SET
                        name = EXCLUDED.name,
                        billing_interval = EXCLUDED.billing_interval,
                        price = EXCLUDED.price,
                        currency = EXCLUDED.currency,
                        features = EXCLUDED.features,
                        is_active = EXCLUDED.is_active;
                """, (pcode, name, interval, price, cur_code, features, is_active))
            print(f"  [OK] Seeded {len(SUBSCRIPTION_PLANS)} subscription plans")

            # 5. Commission Rules
            for rname, ttype, prate, ffee, cur_code, is_active in COMMISSION_RULES:
                cur.execute("""
                    SELECT id FROM commission_rules WHERE rule_name = %s LIMIT 1;
                """, (rname,))
                existing_rule = cur.fetchone()
                if existing_rule:
                    cur.execute("""
                        UPDATE commission_rules
                        SET target_type = %s,
                            percentage_rate = %s,
                            fixed_fee = %s,
                            currency = %s,
                            is_active = %s
                        WHERE id = %s;
                    """, (ttype, prate, ffee, cur_code, is_active, existing_rule[0]))
                else:
                    cur.execute("""
                        INSERT INTO commission_rules (id, rule_name, target_type, percentage_rate, fixed_fee, currency, effective_from, is_active, created_at)
                        VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, clock_timestamp(), %s, clock_timestamp());
                    """, (rname, ttype, prate, ffee, cur_code, is_active))
            print(f"  [OK] Seeded {len(COMMISSION_RULES)} commission rules")

            # 6. Consent Types
            for code, name, desc, is_mand in CONSENT_TYPES:
                cur.execute("""
                    INSERT INTO consent_types (id, code, name, description, is_mandatory)
                    VALUES (gen_random_uuid(), %s, %s, %s, %s)
                    ON CONFLICT (code) DO UPDATE SET
                        name = EXCLUDED.name,
                        description = EXCLUDED.description,
                        is_mandatory = EXCLUDED.is_mandatory;
                """, (code, name, desc, is_mand))
            print(f"  [OK] Seeded {len(CONSENT_TYPES)} consent types")

            # 7. Notification Templates
            for tcode, name, cat, subj, body, channels in NOTIFICATION_TEMPLATES:
                cur.execute("""
                    INSERT INTO notification_templates (id, template_code, name, category, subject_template, body_template, default_channels, is_active, created_at)
                    VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, %s, TRUE, clock_timestamp())
                    ON CONFLICT (template_code) DO UPDATE SET
                        name = EXCLUDED.name,
                        subject_template = EXCLUDED.subject_template,
                        body_template = EXCLUDED.body_template,
                        default_channels = EXCLUDED.default_channels;
                """, (tcode, name, cat, subj, body, channels))
            print(f"  [OK] Seeded {len(NOTIFICATION_TEMPLATES)} notification templates")

            # 8. Ledger Chart of Accounts
            for code, name, atype, nbal, cur_code in LEDGER_ACCOUNTS:
                cur.execute("""
                    INSERT INTO ledger_accounts (id, account_code, account_name, account_type, normal_balance, currency, is_active, created_at)
                    VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, TRUE, clock_timestamp())
                    ON CONFLICT (account_code) DO UPDATE SET
                        account_name = EXCLUDED.account_name,
                        account_type = EXCLUDED.account_type,
                        normal_balance = EXCLUDED.normal_balance;
                """, (code, name, atype, nbal, cur_code))
            print(f"  [OK] Seeded {len(LEDGER_ACCOUNTS)} ledger accounts")

        conn.commit()
    print("Seed data successfully applied to database!")


if __name__ == "__main__":
    run_seeds("postgresql://postgres:@localhost:54331/psychhub_dev")
