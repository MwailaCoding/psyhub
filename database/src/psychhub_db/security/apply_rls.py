"""PostgreSQL Row-Level Security (RLS) policies for PsychHub sensitive domains.

Policies enforce strict multi-tenant and role-based data isolation for:
  1. safeguarding_cases & safeguarding_evidence
     - Only accessible to safeguarding officers assigned to the case, or super_admin.
     - Platform admin and support roles are strictly blocked.
  2. intake_responses
     - Only accessible to the submitting client, the assigned professional, or super_admin.
  3. consent_records
     - Only accessible to the user themselves, or compliance_officer / super_admin.
  4. credential_documents
     - Only accessible to the owning professional, compliance/verification officers, or super_admin.
"""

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
-- 1. SAFEGUARDING POLICIES
-- =========================================================================

DROP POLICY IF EXISTS p_safeguarding_cases_access ON safeguarding_cases;
CREATE POLICY p_safeguarding_cases_access ON safeguarding_cases
    AS RESTRICTIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) = 'super_admin'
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

DROP POLICY IF EXISTS p_safeguarding_evidence_access ON safeguarding_evidence;
CREATE POLICY p_safeguarding_evidence_access ON safeguarding_evidence
    AS RESTRICTIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) = 'super_admin'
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
    AS RESTRICTIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) = 'super_admin'
        OR EXISTS (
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
    );

-- =========================================================================
-- 3. CONSENT RECORDS POLICIES
-- =========================================================================

DROP POLICY IF EXISTS p_consent_records_access ON consent_records;
CREATE POLICY p_consent_records_access ON consent_records
    AS RESTRICTIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('super_admin', 'compliance_officer')
        OR consent_records.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
    );

-- =========================================================================
-- 4. CREDENTIAL DOCUMENTS POLICIES
-- =========================================================================

DROP POLICY IF EXISTS p_credential_documents_access ON credential_documents;
CREATE POLICY p_credential_documents_access ON credential_documents
    AS RESTRICTIVE
    FOR ALL
    USING (
        current_setting('app.current_role', true) IN ('super_admin', 'compliance_officer')
        OR EXISTS (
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
    apply_rls("postgresql://postgres:@localhost:54331/psychhub_dev")
