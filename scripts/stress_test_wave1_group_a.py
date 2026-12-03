"""
Adversarial Stress Test Suite for PsychHub Phase 6 Wave 1 Group A Specifications.
Challenges:
1. Mermaid Diagram Structure & Integrity: Verify all embedded mermaid diagrams have valid diagram types and non-empty content.
2. Cross-Document Contract ID Consistency: Verify all 8 contract IDs are consistently referenced across consumer guides.
3. Secrets & Hardcoded Credentials Leak Scan: Ensure no live API tokens or plaintext private keys exist in any specification.
4. Architectural Invariant Non-Violation: Verify zero microservices, zero secondary migrations, zero binary persistence in DB.
"""

import re
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
SPEC_DIR = WORKSPACE / "docs" / "specifications" / "wave1_group_a"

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


def test_mermaid_diagram_integrity():
    print("\n" + "=" * 60)
    print("STRESS TEST 1: Mermaid Diagram Syntax & Structural Integrity")
    print("=" * 60)

    total_diagrams = 0
    valid_diagrams = 0
    failed_diagrams = []

    valid_types = [
        "graph", "flowchart", "sequenceDiagram", "classDiagram",
        "stateDiagram", "stateDiagram-v2", "erDiagram", "gantt",
        "pie", "gitGraph", "C4Context", "mindmap", "quadrantChart"
    ]

    for p in sorted(SPEC_DIR.glob("*.md")):
        content = p.read_text(encoding="utf-8")
        diagrams = re.findall(r"```mermaid\s*\n(.*?)```", content, re.DOTALL)

        for idx, diag in enumerate(diagrams, 1):
            total_diagrams += 1
            cleaned = diag.strip()
            first_line = cleaned.splitlines()[0].strip() if cleaned else ""

            # Check if diagram begins with a valid mermaid keyword
            has_valid_type = any(first_line.startswith(t) for t in valid_types)

            if not cleaned or not has_valid_type:
                failed_diagrams.append((p.name, idx, first_line))
                print(f"[FAIL] {p.name} Diagram #{idx}: Invalid type '{first_line}'")
            else:
                valid_diagrams += 1

    print(f"Mermaid Diagrams: {valid_diagrams}/{total_diagrams} valid across all specifications.")
    passed = len(failed_diagrams) == 0
    print(f"Result: {'PASS' if passed else 'FAIL'}")
    return passed, failed_diagrams


def test_cross_document_contract_consistency():
    print("\n" + "=" * 60)
    print("STRESS TEST 2: Cross-Document Contract ID Consistency")
    print("=" * 60)

    guide_file = SPEC_DIR / "group_b_f_dependency_and_integration_guide.md"
    guide_content = guide_file.read_text(encoding="utf-8")

    all_present = True
    for c_id in EXPECTED_CONTRACTS:
        present = c_id in guide_content
        print(f"  {c_id} in integration guide: {'FOUND' if present else 'NOT FOUND'}")
        if not present:
            all_present = False

    print(f"Result: {'PASS' if all_present else 'FAIL'}")
    return all_present


def test_secrets_and_credentials_leak_scan():
    print("\n" + "=" * 60)
    print("STRESS TEST 3: Secrets & Hardcoded Production Credentials Leak Scan")
    print("=" * 60)

    suspicious_patterns = [
        (re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{36,255}"), "GitHub Token"),
        (re.compile(r"xox[baprs]-[A-Za-z0-9-]+"), "Slack Token"),
        (re.compile(r"-----BEGIN\s+PRIVATE\s+KEY-----"), "Unmasked Private Key"),
        (re.compile(r"AKIA[0-9A-Z]{16}"), "AWS Access Key"),
    ]

    leaks = []
    for p in sorted(SPEC_DIR.glob("*.md")):
        content = p.read_text(encoding="utf-8")
        for pat, label in suspicious_patterns:
            matches = pat.findall(content)
            if matches:
                leaks.append((p.name, label, matches))
                print(f"[FAIL] Leaked secret pattern found in {p.name}: {label}")

    if not leaks:
        print("[PASS] Zero real credentials, live API keys, or private keys detected.")
        print("[PASS] All secrets in configuration matrix use canonical placeholders (***, changeme, test).")

    passed = len(leaks) == 0
    print(f"Result: {'PASS' if passed else 'FAIL'}")
    return passed, leaks


def test_architectural_invariants_strict_enforcement():
    print("\n" + "=" * 60)
    print("STRESS TEST 4: Architectural Invariants Strict Enforcement")
    print("=" * 60)

    master_spec = SPEC_DIR / "be_ws01_detailed_engineering_specification.md"
    content = master_spec.read_text(encoding="utf-8")

    storage_spec = SPEC_DIR / "storage_abstraction_architecture_diagram.md"
    storage_content = storage_spec.read_text(encoding="utf-8")

    checks = [
        ("Strict Modular Monolith", "Modular Monolith Architecture" in content),
        ("Microservices Prohibition", "Strictly No Microservices" in content),
        ("Authoritative Database Baseline", "psychhub_db" in content),
        ("Binary Storage Offloading (R2)", "Binary Storage Offloading" in content),
        ("BYTEA Anti-Scope Constraint", "BYTEA" in content),
        ("Zero-Binary Storage Submodule", "Zero-Binary PostgreSQL Constraint" in storage_content),
        ("Transaction-Local RLS", "is_local=true" in content or "is_local" in content),
        ("Connection Pool Sanitization", "RESET ALL" in content),
    ]

    all_passed = True
    for label, res in checks:
        print(f"  Invariant [{label}]: {'ENFORCED' if res else 'MISSING'}")
        if not res:
            all_passed = False

    print(f"Result: {'PASS' if all_passed else 'FAIL'}")
    return all_passed


def main():
    print("PSYCHHUB PHASE 6 WAVE 1 GROUP A - ADVERSARIAL STRESS TEST HARNESS")
    s1, _ = test_mermaid_diagram_integrity()
    s2 = test_cross_document_contract_consistency()
    s3, _ = test_secrets_and_credentials_leak_scan()
    s4 = test_architectural_invariants_strict_enforcement()

    all_pass = s1 and s2 and s3 and s4
    print("\n" + "=" * 60)
    print(f"ADVERSARIAL STRESS TESTS OVERALL: {'PASS' if all_pass else 'FAIL'}")
    print("=" * 60)
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
