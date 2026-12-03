# Group B Unresolved Decision Register

**Document Reference:** `docs/specifications/wave1/group_b/15_Unresolved_Decision_Register.md`  
**Workstream:** BE-WS02, BE-WS03, BE-WS04  
**Programme:** PsychHub Phase 6 Backend Engineering — Group B  
**Authoring Roles:** Agent B00 (Group Lead / Domain Architect)  
**Governing Baseline:** Multi-Agent Parallel Execution Strategy v1.0, Wave 1 Mandatory Boundaries, Phase 6 Master Plan.  
**Document Version:** 1.0.0 (Production-Ready Architecture Specification)  
**Status:** Under Active Review / Requires Formal Sign-Off  
**Timestamp:** 2026-11-10T18:10:00Z  

---

## 1. Register Overview & Governance

This document records all pending architectural decisions, regulatory policy confirmations, and statutory dependencies across the Identity, Authentication, Professional Onboarding, Verification, Profiles, and Services domains.

In strict compliance with Wave 1 Mandatory Boundaries, Group B has avoided inventing final policy rules, statutory approvals, or session lifetimes. Every open item is catalogued below with its working baseline assumption, impact analysis, and required approval authority.

---

## 2. Unresolved Decision Matrix

| Decision ID | Domain / Workstream | Item / Question | Wave 1 Working Assumption | Options Considered | Required Authority | Impact on Implementation | Status |
|---|---|---|---|---|---|---|---|
| `UDR-B-01` | BE-WS03 (Verification) | Formal Statutory Regulatory Board Recognition & Legal Standing in Kenya | Kenyan health statutes (KMPDC Cap 253 for Psychiatrists, KCPA Act No. 14 of 2014 for Psychologists, NCK for Nurses, KNASW for Social Workers) form the baseline. `[NEEDS CONFIRMATION & APPROVAL]` | 1. Direct API integration with boards.<br/>2. Manual verification via registrar portals.<br/>3. Outsourced third-party credentials agency. | PsychHub Legal Counsel & Chief Medical Officer | Dictates primary-source lookup URLs, verifier training, and credential evidence upload requirements. | `OPEN - PENDING LEGAL APPROVAL` |
| `UDR-B-02` | BE-WS03 (Verification) | Professional Indemnity / Malpractice Insurance Coverage Thresholds | Mandatory for medical and clinical categories (KES 10M for Psychiatrists, KES 5M for Psychologists, KES 2M for Counselors). `[NEEDS CONFIRMATION & APPROVAL]` | 1. Mandatory for all clinical practitioners.<br/>2. Recommended/Optional for low-risk coaches.<br/>3. Platform-wide umbrella policy covering all registered practitioners. | PsychHub Risk & Compliance Committee | Determines whether insurance certificate upload is a blocking guard for `ProfessionalAuthorization` issuance. | `OPEN - PENDING RISK APPROVAL` |
| `UDR-B-03` | BE-WS02 (Identity) | Adolescent (13–17) Teleconsultation Consent & Safeguarding Policy | Platform enforces strict $\text{age} \ge 13$ eligibility with NO guardian accounts or dashboards. Adolescents flagged with `age_bracket='13-17'`; clinical teleconsultations gated pending consent workflow. | 1. Digital emancipated minor consent for low-risk counseling.<br/>2. Out-of-band physical parental consent form uploaded to safeguarding portal.<br/>3. Platform restricted to $18+$ only for Wave 1. | Clinical Governance Board & Data Protection Officer | Controls whether clients aged 13–17 can book 1:1 clinical teleconsultations without offline guardian verification. | `OPEN - PENDING CLINICAL GOVERNANCE` |
| `UDR-B-04` | BE-WS02 (Auth) | Production Session Lifetimes & Idle Inactivity Limits | 24-hour inactivity idle timeout (`last_activity + 24h`) and 7-day absolute ceiling (`created_at + 7d`) stored in `auth_sessions`. | 1. 24h idle / 7d absolute (Current).<br/>2. 12h idle / 3d absolute (Higher security).<br/>3. 30d sliding window with biometric re-auth. | Platform Security Lead (Agent A00) | Adjusts constants in `SecurityConfig` and automated session cleanup cron jobs. | `OPEN - PENDING SECURITY SIGN-OFF` |
| `UDR-B-05` | BE-WS02 (Auth) | Ephemeral Password Reset & Email Verification Token Storage | Single-use email verification tokens stored in PostgreSQL `email_verifications`; ephemeral password reset tokens stored in Redis (`auth:pw_reset:{hash}`). | 1. Redis with automated TTL expiry (Current).<br/>2. PostgreSQL table with cron cleanup sweeper.<br/>3. Stateless signed JWT reset tokens. | Shared Architecture Group (Group A) | Informs dependency on Redis availability during password reset flows. | `OPEN - PENDING GROUP A CONTRACT` |
| `UDR-B-06` | BE-WS04 (Services) | Multi-Currency Settlement & Real-Time Forex Handling | Default currency `'KES'`. Prices stored as fixed `NUMERIC(10,2)`. International clients pay in native currency via Group E payment gateway conversion. | 1. Fixed currency per practitioner (Current).<br/>2. Dual currency listings (KES and USD).<br/>3. Dynamic real-time forex conversion on directory search. | Finance Lead (Group E) & Product Lead | Informs search indexing and currency conversion hooks on booking creation. | `OPEN - PENDING GROUP E FINANCE` |
| `UDR-B-07` | BE-WS03 (Verification) | Verification Rejection Cooldown & Appeals Process | Rejected applicants undergo a mandatory 90-day cooldown before submitting a new application. Informal appeals handled via support ticket. | 1. 90-day cooldown (Current).<br/>2. 30-day cooldown.<br/>3. Immediate reapplication permitted with fresh evidence. | Head of Clinical Onboarding (Group F) | Enforced via database query on `professional_applications` prior to draft creation. | `OPEN - PENDING ONBOARDING POLICY` |

---

## 3. Decision Sign-Off Protocol

Following Wave 1 submission to Agent 00:
1. Legal and regulatory items (`UDR-B-01`, `UDR-B-02`) will be presented to corporate counsel.
2. Clinical items (`UDR-B-03`) will be reviewed by the Clinical Governance Committee.
3. Architecture contracts (`UDR-B-04`, `UDR-B-05`, `UDR-B-06`) will be ratified during the G1 Cross-Group Synchronization Gate.
