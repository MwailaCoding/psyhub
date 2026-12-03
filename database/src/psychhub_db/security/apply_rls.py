"""PostgreSQL Row-Level Security (RLS) policies for PsychHub sensitive domains.

Policies enforce strict multi-tenant and role-based data isolation (PERMISSIVE default-deny
when RLS + FORCE RLS are enabled, zero super_admin bypass on air-gapped safeguarding):
  1. safeguarding_cases & safeguarding_evidence
     - SELECT/UPDATE/DELETE: safeguarding_lead (global) or safeguarding_officer actively assigned.
     - INSERT on safeguarding_cases: safeguarding_lead, safeguarding_officer, or blind-escalation reporters
       (support_agent / platform_admin / complaints_officer with reporter_user_id == app.current_user_id).
     - Platform admin and support roles receive 0 rows on SELECT.
  2. intake_responses
     - Accessible only to the submitting client or an active assigned professional.
  3. consent_records
     - Accessible only to the user themselves, compliance_officer, or safeguarding_lead.
  4. credential_documents
     - Accessible only to the owning professional or compliance/credential verification officers.
"""

import os
import psycopg

RLS_SQL = """
-- =========================================================================
-- Enable Row-Level Security on sensitive tables
-- =========================================================================

ALTER TABLE safeguarding_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE intake_responses ENABLE ROW LEVEL SECURITY;
ALTER TABLE consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE credential_documents ENABLE ROW LEVEL SECURITY;

-- Force RLS even for table owners (NOBYPASSRLS)
ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_evidence FORCE ROW LEVEL SECURITY;
ALTER TABLE intake_responses FORCE ROW LEVEL SECURITY;
ALTER TABLE consent_records FORCE ROW LEVEL SECURITY;
ALTER TABLE credential_documents FORCE ROW LEVEL SECURITY;

-- =========================================================================
-- 1. SAFEGUARDING POLICIES (Air-gapped; zero platform_admin/super_admin SELECT)
-- =========================================================================

DROP POLICY IF EXISTS p_safeguarding_cases_access ON safeguarding_cases;
DROP POLICY IF EXISTS p_safeguarding_cases_select ON safeguarding_cases;
DROP POLICY IF EXISTS p_safeguarding_cases_insert ON safeguarding_cases;
DROP POLICY IF EXISTS p_safeguarding_cases_update ON safeguarding_cases;
DROP POLICY IF EXISTS p_safeguarding_cases_delete ON safeguarding_cases;

CREATE POLICY p_safeguarding_cases_select ON safeguarding_cases
    AS PERMISSIVE
    FOR SELECT
    USING (
        current_setting('app.current_role', true) = 'safeguarding_lead'
        OR (
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND EXISTS (
                SELECT 1 FROM safeguarding_assignments sa
                WHERE sa.case_id = safeguarding_cases.id
                  AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  AND sa.is_active = TRUE
            )
        )
    );

CREATE POLICY p_safeguarding_cases_insert ON safeguarding_cases
    AS PERMISSIVE
    FOR INSERT
    WITH CHECK (
        current_setting('app.current_role', true) IN ('safeguarding_lead', 'safeguarding_officer')
        OR (
            current_setting('app.current_role', true) IN ('support_agent', 'platform_admin', 'complaints_officer')
            AND safeguarding_cases.reporter_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        )
    );

CREATE POLICY p_safeguarding_cases_update ON safeguarding_cases
    AS PERMISSIVE
    FOR UPDATE
    USING (
        current_setting('app.current_role', true) = 'safeguarding_lead'
        OR (
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND EXISTS (
                SELECT 1 FROM safeguarding_assignments sa
                WHERE sa.case_id = safeguarding_cases.id
                  AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  AND sa.is_active = TRUE
            )
        )
    )
    WITH CHECK (
        current_setting('app.current_role', true) = 'safeguarding_lead'
        OR (
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND EXISTS (
                SELECT 1 FROM safeguarding_assignments sa
                WHERE sa.case_id = safeguarding_cases.id
                  AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  AND sa.is_active = TRUE
            )
        )
    );

CREATE POLICY p_safeguarding_cases_delete ON safeguarding_cases
    AS PERMISSIVE
    FOR DELETE
    USING (
        current_setting('app.current_role', true) = 'safeguarding_lead'
    );

DROP POLICY IF EXISTS p_safeguarding_evidence_access ON safeguarding_evidence;
CREATE POLICY p_safeguarding_evidence_access ON safeguarding_evidence
    AS PERMISSIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) = 'safeguarding_lead'
        OR (
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND EXISTS (
                SELECT 1 FROM safeguarding_assignments sa
                WHERE sa.case_id = safeguarding_evidence.case_id
                  AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  AND sa.is_active = TRUE
            )
        )
    )
    WITH CHECK (
        current_setting('app.current_role', true) = 'safeguarding_lead'
        OR (
            current_setting('app.current_role', true) = 'safeguarding_officer'
            AND EXISTS (
                SELECT 1 FROM safeguarding_assignments sa
                WHERE sa.case_id = safeguarding_evidence.case_id
                  AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  AND sa.is_active = TRUE
            )
        )
    );

-- =========================================================================
-- 2. CLINICAL INTAKE POLICIES
-- =========================================================================

DROP POLICY IF EXISTS p_intake_responses_access ON intake_responses;
CREATE POLICY p_intake_responses_access ON intake_responses
    AS PERMISSIVE
    FOR ALL
    USING (
        EXISTS (
            SELECT 1 FROM intake_submissions sub
            WHERE sub.id = intake_responses.submission_id
              AND (
                  sub.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                  OR EXISTS (
                      SELECT 1 FROM client_professional_relationships rel
                      JOIN professional_profiles pp ON pp.id = rel.professional_profile_id
                      WHERE rel.id = sub.relationship_id
                        AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                        AND rel.status = 'active'
                  )
              )
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM intake_submissions sub
            WHERE sub.id = intake_responses.submission_id
              AND sub.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        )
    );

-- =========================================================================
-- 3. CONSENT RECORDS POLICIES
-- =========================================================================

DROP POLICY IF EXISTS p_consent_records_access ON consent_records;
CREATE POLICY p_consent_records_access ON consent_records
    AS PERMISSIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('compliance_officer', 'safeguarding_lead')
        OR consent_records.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    )
    WITH CHECK (
        consent_records.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

-- =========================================================================
-- 4. CREDENTIAL DOCUMENTS POLICIES
-- =========================================================================

DROP POLICY IF EXISTS p_credential_documents_access ON credential_documents;
CREATE POLICY p_credential_documents_access ON credential_documents
    AS PERMISSIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('compliance_officer', 'credential_verifier', 'clinical_director')
        OR EXISTS (
            SELECT 1 FROM professional_credentials pc
            JOIN professional_profiles pp ON pp.id = pc.professional_profile_id
            WHERE pc.id = credential_documents.credential_id
              AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM professional_credentials pc
            JOIN professional_profiles pp ON pp.id = pc.professional_profile_id
            WHERE pc.id = credential_documents.credential_id
              AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
        )
    );
"""


def apply_rls(conn_str: str) -> None:
    """Applies all row-level security policies to PostgreSQL."""
    print("Applying PostgreSQL Row-Level Security (RLS) policies...")
    with psycopg.connect(conn_str) as conn:
        with conn.cursor() as cur:
            cur.execute(RLS_SQL)
        conn.commit()
    print("RLS policies successfully applied and active!")


if __name__ == "__main__":
    target_url = os.getenv(
        "PSYCHHUB_DB_URL",
        os.getenv("DATABASE_URL", "postgresql://postgres:2030@localhost:5432/psychhub_db"),
    ).replace("postgresql+psycopg://", "postgresql://")
    apply_rls(target_url)
