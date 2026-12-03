import os
import re
import ast
import sys
from pathlib import Path

SPEC_DIR = Path(r"c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_a")
BACKEND_DIR = Path(r"c:\Users\Ledisha\Desktop\PsychHub\backend")
DATABASE_DIR = Path(r"c:\Users\Ledisha\Desktop\PsychHub\database")

def check_files_existence():
    print("=== CHECK 1: File Existence & Size ===")
    if not SPEC_DIR.exists():
        print(f"FAIL: {SPEC_DIR} does not exist")
        return False
    files = list(SPEC_DIR.glob("*.md"))
    print(f"Found {len(files)} markdown files in {SPEC_DIR}")
    for f in sorted(files):
        sz = f.stat().st_size
        print(f"  {f.name}: {sz:,} bytes")
        if sz < 10000:
            print(f"  WARNING: File {f.name} is smaller than 10KB ({sz} bytes)")
    return len(files) == 14

def check_placeholders():
    print("\n=== CHECK 2: Suspicious Placeholders Scan ===")
    # Look for suspicious placeholders like "TODO: add later", "dummy facade", "implement later", "TBD in future"
    suspicious_patterns = [
        re.compile(r"TODO[:\s]+.*", re.IGNORECASE),
        re.compile(r"FIXME[:\s]+.*", re.IGNORECASE),
        re.compile(r"TBD", re.IGNORECASE),
        re.compile(r"dummy\s+implementation", re.IGNORECASE),
        re.compile(r"placeholder\s+implementation", re.IGNORECASE),
        re.compile(r"mock\s+implementation", re.IGNORECASE),
        re.compile(r"return\s+[\"\']dummy[\"\']", re.IGNORECASE),
        re.compile(r"return\s+[\"\']placeholder[\"\']", re.IGNORECASE),
        re.compile(r"not\s+implemented\s+yet", re.IGNORECASE),
        re.compile(r"add\s+later", re.IGNORECASE),
    ]
    
    files = list(SPEC_DIR.glob("*.md"))
    matches_found = []
    for f in sorted(files):
        lines = f.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, 1):
            for pat in suspicious_patterns:
                m = pat.search(line)
                if m:
                    # Filter out legitimate mentions (e.g., in risk registers, instructions, test mocks, etc.)
                    matches_found.append((f.name, idx, line.strip(), m.group(0)))
                    
    print(f"Total potential placeholder matches: {len(matches_found)}")
    for fname, lno, line, match in matches_found[:40]:
        print(f"  [{fname}:{lno}] Match '{match}': {line[:100]}")
    if len(matches_found) > 40:
        print(f"  ... and {len(matches_found) - 40} more matches")
    return matches_found

def check_python_ast():
    print("\n=== CHECK 3: Python AST Parsing in Specifications ===")
    files = list(SPEC_DIR.glob("*.md"))
    total_blocks = 0
    valid_blocks = 0
    errors = []
    
    code_block_pattern = re.compile(r"```python\s*(.*?)\s*```", re.DOTALL)
    
    for f in sorted(files):
        content = f.read_text(encoding="utf-8")
        blocks = code_block_pattern.findall(content)
        print(f"File: {f.name} - found {len(blocks)} python code blocks")
        for i, code in enumerate(blocks, 1):
            total_blocks += 1
            # Clean up potential template placeholders like `...` or ellipsis
            try:
                ast.parse(code)
                valid_blocks += 1
            except SyntaxError as e:
                # Sometimes code blocks show snippet or partial protocol/function
                errors.append((f.name, i, str(e), code[:120]))
                
    print(f"Total Python blocks extracted: {total_blocks}")
    print(f"Valid Python blocks: {valid_blocks}")
    print(f"Syntax errors: {len(errors)}")
    for fname, bidx, err, snippet in errors:
        print(f"  ERROR in {fname} block {bidx}: {err}\n    Snippet: {snippet.strip()}")
    return len(errors) == 0

def check_shared_contracts():
    print("\n=== CHECK 4: Shared Contracts in shared_contract_catalogue.md ===")
    contract_file = SPEC_DIR / "shared_contract_catalogue.md"
    if not contract_file.exists():
        print("FAIL: shared_contract_catalogue.md not found")
        return False
    content = contract_file.read_text(encoding="utf-8")
    
    required_contracts = [
        "contracts.database.session.v1",
        "contracts.auth.principal.v1",
        "contracts.api.response_conventions.v1",
        "contracts.storage.provider.v1",
        "contracts.events.audit.v1",
        "contracts.events.domain.v1",
        "contracts.jobs.background.v1",
        "contracts.config.access.v1"
    ]
    
    all_found = True
    for c in required_contracts:
        if c in content:
            print(f"  FOUND contract identifier: {c}")
        else:
            print(f"  MISSING contract identifier: {c}")
            all_found = False
            
    # Check for Pydantic v2 and Python protocols
    print("Checking for Protocol and BaseModel definitions:")
    has_protocol = "class " in content and "Protocol" in content
    has_basemodel = "BaseModel" in content
    print(f"  Contains Protocol: {has_protocol}")
    print(f"  Contains BaseModel: {has_basemodel}")
    return all_found and has_protocol and has_basemodel

def check_repository_boundary():
    print("\n=== CHECK 5: Repository Boundary & Wave 1 Code Isolation ===")
    # 1. backend directory
    backend_exists = BACKEND_DIR.exists()
    print(f"  Backend directory exists: {backend_exists}")
    if backend_exists:
        backend_files = list(BACKEND_DIR.glob("**/*"))
        print(f"  Backend files count: {len(backend_files)}")
    else:
        print("  PASS: backend/ does not exist. No backend application feature code written.")
        
    # 2. database alembic versions
    alembic_versions = list((DATABASE_DIR / "alembic" / "versions").glob("*.py"))
    print(f"  Alembic version files count: {len(alembic_versions)}")
    for av in alembic_versions:
        print(f"    {av.name}")
    if len(alembic_versions) == 1 and alembic_versions[0].name == "031e6e8c762e_initial_schema.py":
        print("  PASS: Only canonical Phase 5 migration exists in alembic/versions/.")
    else:
        print(f"  FAIL/WARNING: Unexpected migration files: {[a.name for a in alembic_versions]}")
        
    # 3. psychhub_db models
    models_dir = DATABASE_DIR / "src" / "psychhub_db" / "models"
    print(f"  psychhub_db models dir exists: {models_dir.exists()}")
    
    # 4. Check for duplicate models in workspace
    dup_models = []
    for root, dirs, files in os.walk(r"c:\Users\Ledisha\Desktop\PsychHub"):
        if "venv" in root or ".venv" in root or ".git" in root or "database\\src\\psychhub_db" in root or "database\\tests" in root:
            continue
        for f in files:
            if f.endswith(".py"):
                p = Path(root) / f
                text = p.read_text(encoding="utf-8", errors="ignore")
                if "class " in text and "(Base)" in text and "Column" in text:
                    dup_models.append(str(p))
    print(f"  Duplicate ORM models found outside psychhub_db: {len(dup_models)}")
    for dm in dup_models:
        print(f"    {dm}")
        
    return (not backend_exists or len(backend_files) == 0) and len(dup_models) == 0

def check_invariants():
    print("\n=== CHECK 6: Architectural Invariants Verification ===")
    # Check Storage Binary Offloading
    # Search for R2 vs Postgres BLOB prohibition in specs
    files = list(SPEC_DIR.glob("*.md"))
    r2_mentions = 0
    blob_prohibition = 0
    btree_gist_mentions = 0
    ledger_trigger_mentions = 0
    rls_local_mentions = 0
    reset_all_mentions = 0
    
    for f in files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        if "Cloudflare R2" in text or "R2" in text:
            r2_mentions += 1
        if "never" in text.lower() and ("binary" in text.lower() or "bytea" in text.lower() or "blob" in text.lower()):
            blob_prohibition += 1
        if "btree_gist" in text or "ex_slot_reservations_no_overlap" in text:
            btree_gist_mentions += 1
        if "ledger" in text.lower() and ("trigger" in text.lower() or "zero-sum" in text.lower() or "balance" in text.lower()):
            ledger_trigger_mentions += 1
        if "is_local=true" in text.lower() or "set_config" in text:
            rls_local_mentions += 1
        if "RESET ALL" in text or "reset all" in text.lower():
            reset_all_mentions += 1
            
    print(f"  R2 Storage referenced in {r2_mentions}/14 files")
    print(f"  Binary prohibition referenced in {blob_prohibition}/14 files")
    print(f"  btree_gist / exclusion constraint referenced in {btree_gist_mentions}/14 files")
    print(f"  Double-entry ledger balance/triggers referenced in {ledger_trigger_mentions}/14 files")
    print(f"  RLS transaction-local context (is_local/set_config) referenced in {rls_local_mentions}/14 files")
    print(f"  Connection pool sanitization (RESET ALL) referenced in {reset_all_mentions}/14 files")
    
    return True

if __name__ == "__main__":
    check_files_existence()
    check_placeholders()
    check_python_ast()
    check_shared_contracts()
    check_repository_boundary()
    check_invariants()
jyguyguyguy7t9fhtgjhfjhgiuhlih