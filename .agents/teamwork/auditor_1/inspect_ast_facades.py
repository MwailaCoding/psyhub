import ast
import re
from pathlib import Path

SPEC_DIR = Path(r"c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_a")
files = sorted(SPEC_DIR.glob("*.md"))

print("=== CHECKING FUNCTION BODIES FOR FACADES ===")
code_block_pat = re.compile(r"```python\s*(.*?)\s*```", re.DOTALL)

facades = []
total_funcs = 0
total_classes = 0

for f in files:
    content = f.read_text(encoding="utf-8")
    blocks = code_block_pat.findall(content)
    for b_idx, block in enumerate(blocks, 1):
        try:
            tree = ast.parse(block)
        except Exception:
            continue
            
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                total_classes += 1
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                total_funcs += 1
                # Check body of function
                # If body is just return constant (e.g. return True, return "dummy") and NOT inside a Protocol
                # Note: Protocols usually have `...` or `pass` or docstring only.
                # Check if parent is Protocol
                body = node.body
                # Check for suspicious returns
                for b in body:
                    if isinstance(b, ast.Return) and b.value is not None:
                        if isinstance(b.value, ast.Constant):
                            # Constant return: check if it's a dummy facade
                            val = b.value.value
                            facades.append((f.name, b_idx, node.name, f"Returns constant: {val}"))
                    elif isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant):
                        pass # docstring or ellipsis (...)

print(f"Total classes found in specs: {total_classes}")
print(f"Total functions/methods found in specs: {total_funcs}")
print(f"Suspicious constant returns / potential facades: {len(facades)}")
for fname, bidx, func_name, reason in facades:
    print(f"  [{fname} block {bidx}] {func_name}: {reason}")
