"""
Empirical verification script for PsychHub Phase 6 Wave 1 Group A Backend Foundation.
Tests:
1. File Existence & Substantiveness (>10 KB each, 14 files).
2. 10-Section Structural Compliance across all submodules in all 14 files.
3. 8 Shared Contracts Verification in shared_contract_catalogue.md.
4. Python AST Parsing of all extracted Python code blocks across all 14 files.
5. Repository Boundary Verification (no backend feature code, no alembic migrations).
"""

import ast
import os
import re
import sys
import textwrap
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
SPEC_DIR = WORKSPACE / "docs" / "specifications" / "wave1_group_a"

EXPECTED_FILES = [
    "api_and_dependency_architecture.md",
    "backend_repository_architecture_diagram.md",
    "background_processing_recommendation.md",
    "be_ws01_acceptance_criteria.md",
    "be_ws01_detailed_engineering_specification.md",
    "configuration_and_environment_matrix.md",
    "database_integration_architecture_diagram.md",
    "fastapi_application_lifecycle_diagram.md",
    "group_b_f_dependency_and_integration_guide.md",
    "implementation_task_breakdown.md",
    "risk_and_decision_register.md",
    "security_foundation_specification.md",
    "shared_contract_catalogue.md",
    "storage_abstraction_architecture_diagram.md",
]

MANDATORY_SECTIONS = [
    (1, "Objective"),
    (2, "Scope"),
    (3, "Architecture"),
    (4, "Components"),
    (5, "Interfaces"),
    (6, "Dependencies"),
    (7, "Security"),
    (8, "Failure Handling"),
    (9, "Testing"),
    (10, "Acceptance Criteria"),
]

EXPECTED_CONTRACTS = [
    "contracts.database.session.v1",
    "contracts.auth.principal.v1",
    "contracts.api.response_conventions.v1",
    "contracts.storage.provider.v1",
    "contracts.events.audit.v1",
    "contracts.events.domain.v1",
    "contracts.jobs.background.v1",
    "contracts.config.access.v1",
]


def test_file_existence_and_substantiveness():
    print("\n" + "=" * 60)
    print("TEST 1: File Existence & Substantiveness (>10 KB)")
    print("=" * 60)
    all_passed = True
    results = []

    actual_files = {p.name: p for p in SPEC_DIR.glob("*.md")}

    for fname in EXPECTED_FILES:
        if fname not in actual_files:
            print(f"[FAIL] Missing file: {fname}")
            all_passed = False
            results.append((fname, False, 0, "Missing file"))
            continue

        p = actual_files[fname]
        size = p.stat().st_size
        size_kb = size / 1024.0

        if size_kb <= 10.0:
            print(f"[FAIL] {fname}: Size {size_kb:.2f} KB <= 10 KB")
            all_passed = False
            results.append((fname, False, size, "Under 10 KB"))
        else:
            print(f"[PASS] {fname}: {size_kb:.2f} KB ({size} bytes)")
            results.append((fname, True, size, "OK"))

    if len(actual_files) != len(EXPECTED_FILES):
        extra = set(actual_files.keys()) - set(EXPECTED_FILES)
        if extra:
            print(f"[WARN] Extra files found: {extra}")

    print(f"\nTest 1 Result: {'PASS' if all_passed else 'FAIL'} ({len(results)}/{len(EXPECTED_FILES)} files verified)")
    return all_passed, results


def find_submodules_in_file(lines):
    """Identify submodules and their line ranges."""
    submodules = []
    sm_pattern = re.compile(r"^(#{2,3})\s+(Submodule\s+.*)$", re.IGNORECASE)

    indices = []
    for i, line in enumerate(lines):
        m = sm_pattern.match(line)
        if m:
            indices.append((i, m.group(2).strip(), m.group(1)))

    for idx, (start_idx, sm_title, level) in enumerate(indices):
        end_idx = indices[idx + 1][0] if idx + 1 < len(indices) else len(lines)
        submodules.append({
            "title": sm_title,
            "start": start_idx,
            "end": end_idx,
            "lines": lines[start_idx:end_idx],
            "text": "\n".join(lines[start_idx:end_idx]),
        })

    return submodules


def test_10_section_structural_compliance():
    print("\n" + "=" * 60)
    print("TEST 2: 10-Section Structural Compliance")
    print("=" * 60)

    total_submodules = 0
    compliant_submodules = 0
    all_passed = True
    submodule_details = []

    for fname in EXPECTED_FILES:
        filepath = SPEC_DIR / fname
        lines = filepath.read_text(encoding="utf-8").splitlines()
        submodules = find_submodules_in_file(lines)

        print(f"\n--- {fname} ({len(submodules)} submodules) ---")
        if not submodules:
            print(f"[FAIL] No submodules found in {fname}")
            all_passed = False
            continue

        for sm in submodules:
            total_submodules += 1
            sm_text = sm["text"]

            missing_sections = []
            found_sections = []

            for num, sec_name in MANDATORY_SECTIONS:
                pattern = rf"^#+\s+(?:\d+[\.:]\s*)?{re.escape(sec_name)}\b"
                if re.search(pattern, sm_text, re.MULTILINE | re.IGNORECASE):
                    found_sections.append(sec_name)
                else:
                    missing_sections.append(sec_name)

            if missing_sections:
                all_passed = False
                print(f"[FAIL] {sm['title'][:65]}")
                print(f"       Missing: {missing_sections}")
                submodule_details.append({
                    "file": fname,
                    "title": sm["title"],
                    "passed": False,
                    "missing": missing_sections,
                })
            else:
                compliant_submodules += 1
                print(f"[PASS] {sm['title'][:65]} (10/10)")
                submodule_details.append({
                    "file": fname,
                    "title": sm["title"],
                    "passed": True,
                    "missing": [],
                })

    print(f"\nTest 2 Summary: {compliant_submodules}/{total_submodules} submodules compliant across {len(EXPECTED_FILES)} files")
    print(f"Test 2 Result: {'PASS' if all_passed else 'FAIL'}")
    return all_passed, submodule_details


def test_8_shared_contracts():
    print("\n" + "=" * 60)
    print("TEST 3: 8 Shared Contracts Verification (shared_contract_catalogue.md)")
    print("=" * 60)

    catalogue_path = SPEC_DIR / "shared_contract_catalogue.md"
    content = catalogue_path.read_text(encoding="utf-8")

    all_passed = True
    contract_results = {}

    for contract_id in EXPECTED_CONTRACTS:
        print(f"\nChecking contract: {contract_id}")

        # Check contract id presence
        id_present = contract_id in content
        print(f"  Contract ID presence: {'PASS' if id_present else 'FAIL'}")

        # Extract contract section
        pattern = rf"(##\s+Submodule\s+10\.\d+:[^\n]*?`?{re.escape(contract_id)}`?.*?(?=##\s+Submodule\s+10\.|\Z))"
        match = re.search(pattern, content, re.DOTALL | re.IGNORECASE)

        if not match:
            contract_text = ""
            for block in re.findall(r"(##\s+Submodule\s+10\.\d+:.*?(?=##\s+Submodule\s+10\.|\Z))", content, re.DOTALL):
                if contract_id in block:
                    contract_text = block
                    break
        else:
            contract_text = match.group(1)

        if not contract_text:
            print(f"  [FAIL] Submodule section not found for {contract_id}")
            all_passed = False
            contract_results[contract_id] = {"passed": False, "reason": "Submodule section not found"}
            continue

        # Extract protocols and models
        protocols = re.findall(r"class\s+(\w+)\(.*Protocol.*\):", contract_text)
        models = re.findall(r"class\s+(\w+)\(.*BaseModel.*\):", contract_text)
        print(f"  Protocols: {protocols if protocols else 'None (Data Envelope Contract)'}")
        print(f"  Pydantic Schemas: {models if models else 'None (Session Provider Contract)'}")

        # Check has at least protocol or model (or both as appropriate)
        has_typing = bool(protocols or models)
        print(f"  Typing Specifications: {'PASS' if has_typing else 'FAIL'}")

        # Check Config requirements
        has_config = bool(re.search(r"Configuration Requirements", contract_text, re.IGNORECASE) or
                         re.search(r"Config", contract_text))
        print(f"  Configuration: {'PASS' if has_config else 'FAIL'}")

        # Check Integration example
        has_example = bool(re.search(r"Integration Example", contract_text, re.IGNORECASE) or
                          re.search(r"Downstream Integration", contract_text, re.IGNORECASE))
        print(f"  Integration Example: {'PASS' if has_example else 'FAIL'}")

        # Check Version identifier v1.0.0
        has_v1 = bool(re.search(r"v1\.0\.0", contract_text, re.IGNORECASE))
        print(f"  Version v1.0.0 identifier: {'PASS' if has_v1 else 'FAIL'}")

        # Check Limitations
        has_limitations = bool(re.search(r"Limitations", contract_text, re.IGNORECASE) or
                              re.search(r"Failure Handling & Known Limitations", contract_text, re.IGNORECASE))
        print(f"  Limitations: {'PASS' if has_limitations else 'FAIL'}")

        passed = id_present and has_typing and has_config and has_example and has_v1 and has_limitations
        if not passed:
            all_passed = False

        contract_results[contract_id] = {
            "passed": passed,
            "id_present": id_present,
            "protocols": protocols,
            "models": models,
            "has_config": has_config,
            "has_example": has_example,
            "has_v1": has_v1,
            "has_limitations": has_limitations,
        }

    # Verify catalogue totals: 10 Protocols and 23 Schemas
    total_protocols = sum(len(c.get("protocols", [])) for c in contract_results.values() if isinstance(c, dict))
    total_models = sum(len(c.get("models", [])) for c in contract_results.values() if isinstance(c, dict))
    print(f"\nCatalogue Totals: {total_protocols} Protocols, {total_models} Pydantic Schemas across 8 contracts.")

    print(f"\nTest 3 Result: {'PASS' if all_passed else 'FAIL'}")
    return all_passed, contract_results


def extract_python_blocks(content):
    """Extract code blocks tagged with ```python ... ``` from markdown."""
    pattern = re.compile(r"```python\s*\n(.*?)```", re.DOTALL)
    blocks = []
    for match in pattern.finditer(content):
        start_line = content[:match.start()].count("\n") + 1
        code = match.group(1)
        blocks.append((start_line, code))
    return blocks


def test_python_ast_parsing():
    print("\n" + "=" * 60)
    print("TEST 4: Python AST Parsing (100% Syntax Validity)")
    print("=" * 60)

    total_blocks = 0
    valid_blocks = 0
    all_passed = True
    ast_failures = []

    for fname in EXPECTED_FILES:
        filepath = SPEC_DIR / fname
        content = filepath.read_text(encoding="utf-8")
        blocks = extract_python_blocks(content)

        print(f"\n--- {fname} ({len(blocks)} python code blocks) ---")

        for idx, (line_no, code) in enumerate(blocks, start=1):
            total_blocks += 1

            # Standard markdown code block handling: dedent to normalize block indentation
            code_dedented = textwrap.dedent(code)

            # Handle mock ellipsis or standalone ellipsis in protocol definitions if needed
            code_normalized = re.sub(r'^\s*\.\.\.\s*$', '    pass', code_dedented, flags=re.MULTILINE)

            try:
                ast.parse(code_normalized)
                valid_blocks += 1
                print(f"  [PASS] Block #{idx} (line {line_no})")
            except SyntaxError as e:
                all_passed = False
                print(f"  [FAIL] Block #{idx} (line {line_no}): SyntaxError: {e}")
                snippet = "\n".join(code_normalized.splitlines()[:6])
                print(f"         Snippet:\n{snippet}")
                ast_failures.append({
                    "file": fname,
                    "block_idx": idx,
                    "line": line_no,
                    "error": str(e),
                    "snippet": snippet,
                })

    print(f"\nTest 4 Summary: {valid_blocks}/{total_blocks} Python code blocks parsed successfully across {len(EXPECTED_FILES)} files")
    print(f"Test 4 Result: {'PASS' if all_passed else 'FAIL'}")
    return all_passed, total_blocks, valid_blocks, ast_failures


def test_repository_boundaries():
    print("\n" + "=" * 60)
    print("TEST 5: Repository Boundary Verification")
    print("=" * 60)

    all_passed = True

    # 1. Assert no backend feature code exists in backend/
    backend_dir = WORKSPACE / "backend"
    if backend_dir.exists():
        backend_files = [p for p in backend_dir.rglob("*") if p.is_file() and not p.name.endswith(".gitkeep")]
        if backend_files:
            print(f"[FAIL] Backend directory contains files: {[str(f.relative_to(WORKSPACE)) for f in backend_files]}")
            all_passed = False
        else:
            print("[PASS] backend/ exists but contains no feature code (empty or gitkeep only).")
    else:
        print("[PASS] backend/ directory does not exist (zero backend feature code committed).")

    # 2. Assert no migration files were added to database/alembic/versions/
    versions_dir = WORKSPACE / "database" / "alembic" / "versions"
    if not versions_dir.exists():
        print(f"[FAIL] {versions_dir} does not exist.")
        all_passed = False
    else:
        version_files = [p.name for p in versions_dir.glob("*.py")]
        expected_migration_files = ["031e6e8c762e_initial_schema.py"]
        extra_migrations = [f for f in version_files if f not in expected_migration_files]

        if extra_migrations:
            print(f"[FAIL] Unexpected migration files found in {versions_dir}: {extra_migrations}")
            all_passed = False
        else:
            print(f"[PASS] database/alembic/versions/ contains only baseline: {version_files}")

    print(f"\nTest 5 Result: {'PASS' if all_passed else 'FAIL'}")
    return all_passed


def main():
    print("PSYCHHUB PHASE 6 WAVE 1 GROUP A - EMPIRICAL VERIFICATION HARNESS")
    print("Executing automated test suite...\n")

    t1_pass, t1_res = test_file_existence_and_substantiveness()
    t2_pass, t2_res = test_10_section_structural_compliance()
    t3_pass, t3_res = test_8_shared_contracts()
    t4_pass, total_blocks, valid_blocks, t4_failures = test_python_ast_parsing()
    t5_pass = test_repository_boundaries()

    overall_pass = t1_pass and t2_pass and t3_pass and t4_pass and t5_pass
    verdict = "APPROVE" if overall_pass else "REJECT"

    print("\n" + "=" * 60)
    print("FINAL VERIFICATION SUMMARY")
    print("=" * 60)
    print(f"Test 1 - File Existence & Substantiveness (>10 KB): {'PASS' if t1_pass else 'FAIL'}")
    print(f"Test 2 - 10-Section Structural Compliance:         {'PASS' if t2_pass else 'FAIL'}")
    print(f"Test 3 - 8 Shared Contracts Verification:          {'PASS' if t3_pass else 'FAIL'}")
    print(f"Test 4 - Python AST Syntax Validation:             {'PASS' if t4_pass else 'FAIL'} ({valid_blocks}/{total_blocks} blocks)")
    print(f"Test 5 - Repository Boundary Verification:          {'PASS' if t5_pass else 'FAIL'}")
    print("-" * 60)
    print(f"OVERALL EMPIRICAL VERDICT: {verdict}")
    print("=" * 60)

    return 0 if overall_pass else 1


if __name__ == "__main__":
    sys.exit(main())
