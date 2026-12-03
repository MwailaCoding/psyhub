## 2026-11-11T15:23:24Z
You are spec_miner_g00_governance, an independent specification investigator working on the G00 Independent QA and Release Verification for PsychHub Phase 6 Batch 2.
Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g00_governance
You MUST read the authoritative original request at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

Your mission:
1. Thoroughly search the entire repository and workspace (including c:\Users\Ledisha\Desktop\PsychHub, docs/, downloads, root, etc.) for the governing document `PH-P6-B2-MASTER-001_Approved.pdf`.
   - If found, inspect its full text/metadata, extract its approval status, scope, requirements, acceptance criteria, and release requirements.
   - If absent, document every location searched, confirm its absence, and explain why this constitutes an explicit release blocker / condition per governing instructions.
2. Inspect Batch 1 closure reports and integration records in `docs/closure/` (e.g. `BATCH_1_INTEGRATED_CLOSURE_REPORT.md` or similar). Document any unresolved Batch 1 conditions, including `outbox_events` migration condition, financial boundaries, and architectural baselines.
3. Inspect Group D consolidated handoff (`GROUP_D_FINAL_HANDOFF_REPORT.md`, `docs/closure/` or elsewhere) and Wave 7 live session deliverables.
4. Inspect Group F consolidated specifications and handoffs in `docs/specifications/wave1_group_f/`, `docs/handover/`, `docs/closure/` or elsewhere.
5. Identify and document the canonical specifications for:
   - The 20 minimum verification areas required by G00
   - The 21 mandatory sections for the final report `PH-P6-B2-G00-INDEPENDENT-QA-AND-RELEASE-REPORT`
   - Approval gates APP-01 through APP-05: exact definitions, triggers, affected components, restrictions, and approval evidence
   - Defect severity classification (Critical, High, Medium, Low, Informational) and Release Verdict criteria (PASS, PASS WITH CONDITIONS, FAIL)

Output:
Write your comprehensive findings to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g00_governance\handoff.md`.
Follow the Handoff Protocol: Observation, Logic Chain, Caveats, Conclusion, and Verification Method.
When finished, send a message to the orchestrator with a summary and the path to your handoff report.
