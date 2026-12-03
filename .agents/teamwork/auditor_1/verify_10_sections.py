import re
from pathlib import Path

SPEC_DIR = Path(r"c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_a")
files = sorted(SPEC_DIR.glob("*.md"))

REQUIRED_SECTIONS = [
    "objective",
    "scope",
    "architecture",
    "components",
    "interfaces",
    "dependencies",
    "security",
    "failure handling",
    "testing",
    "acceptance criteria"
]

print("=== CHECKING 10-SECTION STRUCTURE ACROSS SUBMODULES ===")
submodule_pat = re.compile(r"^##\s+(?:Submodule\s+[\d\.]+|Contract\s+\d+|Deliverable\s+\d+|Section\s+[\d\.]+|[\d\.]+\s+)(.*)$", re.MULTILINE)
section_pat = re.compile(r"^###\s+(\d+)\.\s+(.*)$", re.MULTILINE)

results = []

for f in files:
    content = f.read_text(encoding="utf-8")
    parts = re.split(r"\n(?=##\s+)", content)
    submodules_in_file = 0
    
    for part in parts:
        first_line = part.strip().splitlines()[0] if part.strip() else ""
        if not first_line.startswith("## "):
            continue
            
        title = first_line.replace("## ", "").strip()
        sec_matches = section_pat.findall(part)
        if sec_matches:
            submodules_in_file += 1
            # lowercased names
            names = [name.lower().strip() for num, name in sec_matches]
            missing = []
            for idx, req in enumerate(REQUIRED_SECTIONS, 1):
                found = any(req in name for name in names)
                if not found:
                    missing.append(f"{idx}. {req}")
                    
            results.append((f.name, title, len(sec_matches), missing))
            
    print(f"File: {f.name} -> {submodules_in_file} submodules checked")

print(f"\nTotal submodules evaluated: {len(results)}")
missing_total = 0
for fname, title, count, missing in results:
    if missing:
        missing_total += 1
        print(f"  FAILED in {fname} -> '{title[:50]}': missing {missing}")
    else:
        print(f"  PASS: [{fname}] '{title[:50]}' (10/10 sections present)")

if missing_total == 0:
    print("\nALL submodules across all specifications strictly contain all 10 mandatory sections!")
else:
    print(f"\nWARNING: {missing_total} submodules have missing sections.")
