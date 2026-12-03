import re
from pathlib import Path

contract_path = Path(r"c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_a\shared_contract_catalogue.md")
content = contract_path.read_text(encoding="utf-8")

contracts = [
    ("C1", "contracts.database.session.v1"),
    ("C2", "contracts.auth.principal.v1"),
    ("C3", "contracts.api.response_conventions.v1"),
    ("C4", "contracts.storage.provider.v1"),
    ("C5", "contracts.events.audit.v1"),
    ("C6", "contracts.events.domain.v1"),
    ("C7", "contracts.jobs.background.v1"),
    ("C8", "contracts.config.access.v1"),
]

print("=== DETAILED VERIFICATION OF 8 SHARED CONTRACTS ===")
for code, cid in contracts:
    pos = content.find(cid)
    if pos == -1:
        print(f"FAILED: {code} ({cid}) not found!")
        continue
    # find section boundaries
    sub_title = f"Submodule 10.{code[1:]}:"
    sub_pos = content.find(sub_title)
    print(f"\n--- {code}: {cid} ---")
    print(f"Submodule header found: {sub_pos != -1}")
    
    # Check for 10 sections
    # Find next submodule or end of file
    next_idx = int(code[1:]) + 1
    next_sub_title = f"Submodule 10.{next_idx}:"
    end_pos = content.find(next_sub_title) if next_idx <= 8 else len(content)
    section_text = content[sub_pos:end_pos]
    
    sections = [
        "1. Objective", "2. Scope", "3. Architecture", "4. Components",
        "5. Interfaces", "6. Dependencies", "7. Security", "8. Failure Handling",
        "9. Testing", "10. Acceptance Criteria"
    ]
    missing_secs = [s for s in sections if s not in section_text]
    if missing_secs:
        print(f"  Missing sections: {missing_secs}")
    else:
        print(f"  All 10 sections present: YES")
        
    has_protocol = "Protocol" in section_text
    has_basemodel = "BaseModel" in section_text
    has_example = "```python" in section_text
    has_limitations = "Limitations" in section_text or "limitations" in section_text.lower()
    print(f"  Has Protocol: {has_protocol}, Has BaseModel: {has_basemodel}, Has Example/Code: {has_example}, Has Limitations: {has_limitations}")
