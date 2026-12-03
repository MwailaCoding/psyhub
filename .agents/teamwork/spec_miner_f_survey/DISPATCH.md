## 2026-11-11T15:21:08Z
You are spec_miner_f_survey, a teamwork_spec_miner for PsychHub Phase 6 Batch 2 — Wave 8 (Group F: Administration, Safeguarding, Communications, Privacy and Platform Operations).

Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_survey\

MANDATORY FIRST STEP:
Read ORIGINAL_REQUEST.md at c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md.

YOUR MISSION:
Exhaustively mine and analyze all 17 specification documents in docs/specifications/wave1_group_f/:
1. 01_BE_WS12_Detailed_Engineering_Specification.md
2. 02_BE_WS13_Operational_Shared_Services_Specification.md
3. 03_Administration_Architecture_Diagram.md
4. 04_Professional_and_Programme_Moderation_Workflows.md
5. 05_Support_and_Complaints_Lifecycle.md
6. 06_Safeguarding_Access_and_Escalation_Model.md
7. 07_Notification_Catalogue_and_Event_Mapping.md
8. 08_Audit_Event_Architecture.md
9. 09_Sensitive_Access_Logging_Specification.md
10. 10_Privacy_and_Data_Subject_Request_Lifecycle.md
11. 11_Retention_and_Legal_Hold_Specification.md
12. 12_API_and_Event_Contract_Catalogue.md
13. 13_Database_Entity_Mapping_to_Phase_5.md
14. 14_Authorization_Matrix.md
15. 15_Security_and_Privacy_Risk_Register.md
16. 16_Test_Scenarios_and_Acceptance_Criteria.md
17. GROUP_F_CONSOLIDATED_SPECIFICATION_PACKAGE.md

Extract and structure into an exhaustive specification report:
- R1 (F01): Administrative RBAC, 8 operational admin roles, permissions matrix, staff lifecycle (onboarding, suspension, deactivation, session revocation), self-assignment/privilege escalation prevention.
- R2 (F02): Moderation queues, entity lifecycles (professional profiles, programmes, content), review states, reason codes, attribution, non-clinical/non-financial boundary rules.
- R3 (F03): Support tickets lifecycle, complaint management, and strictly isolated safeguarding case management (safeguarding lead/officer roles, RLS context, cross-client isolation, restricted evidence access, sensitive-access logging, zero ordinary admin/support access).
- R4 (F04): Event-driven notification subsystem, notification catalogue, templates, outbox event mappings, deduplication/idempotency, safe variable rendering, recipient resolution, strict data minimization (exclude clinical info, safeguarding narratives, tokens, passwords, financial data).
- R5 (F05 & F06): Shared audit event ingestion, sensitive-access logging, secret scrubbing, integrity verification; DSR lifecycle (export, rectification, erasure), legal holds, retention governance.
- R6 (F07 & F00): Approval gate restrictions APP-01 to APP-05; test scenarios and acceptance criteria from doc 16.

DELIVERABLE:
Write your complete report to:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_survey\spec_mining_report.md
and a complete self-contained handoff to:
c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_survey\handoff.md

Do NOT write or modify application source code. Update progress.md as you work.
When done, send a message to caller with the deliverable path and summary.
