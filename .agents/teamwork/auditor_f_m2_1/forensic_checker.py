"""Forensic Integrity Checker for Milestone M2 (Moderation & Platform Governance).

Performs:
1. AST parsing and static inspection for test evasion, conditional branching on tests, facade functions.
2. Invariant verification (with_for_update, AdministrativeAction logging, PublicationHistory logging).
3. Guardrail checks (APP-01 zero relationship creation, APP-02 zero ledger mutation).
4. Test suite integrity analysis (no trivial asserts, mock bypasses, self-certifying tautologies).
"""
import ast
import os
import sys
from typing import Dict, List, Set

ROOT_DIR = r"c:\Users\Ledisha\Desktop\PsychHub"

FILES_TO_CHECK = {
    "moderation_service": os.path.join(ROOT_DIR, "backend", "app", "modules", "administration", "moderation_service.py"),
    "router": os.path.join(ROOT_DIR, "backend", "app", "modules", "administration", "router.py"),
    "schemas": os.path.join(ROOT_DIR, "backend", "app", "modules", "administration", "schemas.py"),
    "init": os.path.join(ROOT_DIR, "backend", "app", "modules", "administration", "__init__.py"),
    "test_f02": os.path.join(ROOT_DIR, "backend", "tests", "unit", "test_f02_moderation.py"),
}

results = {
    "facades": [],
    "test_conditional_branches": [],
    "hardcoded_returns": [],
    "app01_violations": [],
    "app02_violations": [],
    "invariants_verified": [],
    "test_suite_issues": [],
}

# 1. Parse AST of production files
for label in ["moderation_service", "router", "schemas", "init"]:
    filepath = FILES_TO_CHECK[label]
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    tree = ast.parse(content, filename=filepath)

    # Check for test-aware branches in production code
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            # Check test condition
            test_str = ast.unparse(node.test)
            if any(term in test_str.lower() for term in ["pytest", "test_", "mock", "unittest", "is_test"]):
                results["test_conditional_branches"].append(f"{label}:{node.lineno} -> if {test_str}")

        # Check for facade functions (empty or trivial return)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Ignore __init__ or dunder or abstract
            if node.name.startswith("__") and node.name.endswith("__"):
                continue
            body = [stmt for stmt in node.body if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant))]
            if len(body) == 1:
                stmt = body[0]
                if isinstance(stmt, ast.Pass):
                    results["facades"].append(f"{label}:{node.name}:{node.lineno} has only 'pass'")
                elif isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant):
                    # Check if constant is just True/None without logic
                    results["facades"].append(f"{label}:{node.name}:{node.lineno} returns constant {stmt.value.value} without logic")

    # Invariant checks on moderation_service
    if label == "moderation_service":
        unparsed = content
        if "with_for_update()" in unparsed:
            results["invariants_verified"].append("with_for_update row locking used in moderation_service")
        else:
            results["invariants_verified"].append("FAIL: with_for_update() missing in moderation_service")

        if "AdministrativeAction(" in unparsed:
            results["invariants_verified"].append("AdministrativeAction audit records created in moderation_service")
        else:
            results["invariants_verified"].append("FAIL: AdministrativeAction audit logging missing in moderation_service")

        if "PublicationHistory(" in unparsed:
            results["invariants_verified"].append("PublicationHistory status transitions recorded in moderation_service")
        else:
            results["invariants_verified"].append("FAIL: PublicationHistory logging missing in moderation_service")

        # Check APP-01: No creation of ClientProfessionalRelationship
        if "ClientProfessionalRelationship(" in unparsed:
            results["app01_violations"].append("moderation_service instantiates ClientProfessionalRelationship")

        # Check APP-02: No mutation of LedgerEntry or LedgerTransaction
        for ledger_term in ["LedgerTransaction(", "LedgerEntry(", "ledger_transactions", "ledger_entries"]:
            if ledger_term in unparsed:
                results["app02_violations"].append(f"moderation_service references '{ledger_term}'")

# 2. Check test suite integrity
test_path = FILES_TO_CHECK["test_f02"]
with open(test_path, "r", encoding="utf-8") as f:
    test_content = f.read()
test_tree = ast.parse(test_content, filename=test_path)

trivial_assert_count = 0
total_asserts = 0
for node in ast.walk(test_tree):
    if isinstance(node, ast.Assert):
        total_asserts += 1
        test_str = ast.unparse(node.test)
        if test_str in ["True", "1 == 1", "not False", "True is True"]:
            trivial_assert_count += 1
            results["test_suite_issues"].append(f"Trivial assert at line {node.lineno}: assert {test_str}")

# Check for mock usage in test_f02_moderation.py
for term in ["mock", "MagicMock", "patch", "monkeypatch"]:
    occurrences = [line for line in test_content.splitlines() if term in line and not line.strip().startswith("#")]
    if occurrences:
        results["test_suite_issues"].append(f"Occurrences of '{term}' in test_f02: {len(occurrences)} lines")

print("=== FORENSIC INTEGRITY AUDIT RESULTS ===")
print("Facades detected:", len(results["facades"]), results["facades"])
print("Test-conditional branches:", len(results["test_conditional_branches"]), results["test_conditional_branches"])
print("APP-01 violations:", len(results["app01_violations"]), results["app01_violations"])
print("APP-02 violations:", len(results["app02_violations"]), results["app02_violations"])
print("Invariants verified:", results["invariants_verified"])
print("Total asserts in test_f02:", total_asserts)
print("Trivial asserts:", trivial_assert_count)
print("Test suite issues:", results["test_suite_issues"])
