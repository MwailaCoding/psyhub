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

print("=== CHECKING ALL SUBMODULES ACROSS ALL 14 FILES (FLEXIBLE HEADINGS) ===")

# Submodules can start with ## Submodule, ### Submodule, ## Contract, etc.
submodule_split_pat = re.compile(r"\n(?=#{2,3}\s+(?:Submodule\s+[\d\.]+|Contract\s+\d+|Deliverable\s+\d+|Section\s+[\d\.]+))", re.IGNORECASE)
section_pat = re.compile(r"^#{3,4}\s+(\d+)\.\s+(.*)$", re.MULTILINE)

total_submodules = 0
failures = []

for f in files:
    content = f.read_text(encoding="utf-8")
    chunks = submodule_split_pat.split(content)
    # First chunk is usually doc header / executive summary
    file_submodules = 0
    for chunk in chunks[1:]:
        first_line = chunk.strip().splitlines()[0] if chunk.strip() else ""
        title = first_line.lstrip("#").strip()
        sec_matches = section_pat.findall(chunk)
        if not sec_matches:
            continue
            
        file_submodules += 1
        total_submodules += 1
        
        names = [name.lower().strip() for num, name in sec_matches]
        missing = []
        for idx, req in enumerate(REQUIRED_SECTIONS, 1):
            if not any(req in name for name in names):
                missing.append(f"{idx}. {req}")
                
        if missing:
            failures.append((f.name, title, missing))
            
    print(f"{f.name}: {file_submodules} submodules")

print(f"\nTotal submodules detected across 14 files: {total_submodules}")
print(f"Submodules failing 10-section mandate: {len(failures)}")
for fname, title, missing in failures:
    print(f"  FAILED in {fname} -> '{title}': missing {missing}")

if len(failures) == 0:
    print("SUCCESS: 100% of submodules across all 14 files strictly adhere to the 10-section mandate!")
