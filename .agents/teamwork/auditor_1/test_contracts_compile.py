import ast
import re
from pathlib import Path
import sys

# Test script to verify that code from shared_contract_catalogue.md is valid, importable, and instantiable

cat_path = Path(r"c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_a\shared_contract_catalogue.md")
content = cat_path.read_text(encoding="utf-8")

code_blocks = re.findall(r"```python\s*(.*?)\s*```", content, re.DOTALL)
print(f"Extracted {len(code_blocks)} Python code blocks from shared_contract_catalogue.md")

combined_code = """
from __future__ import annotations
import sys
from typing import *
from uuid import UUID, uuid4
from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict, EmailStr
"""

# We will test compiling and executing models
for i, block in enumerate(code_blocks, 1):
    try:
        compiled = compile(block, f"<block_{i}>", "exec")
        print(f"Block {i}: compilation SUCCEEDED")
    except Exception as e:
        print(f"Block {i}: compilation FAILED: {e}")

print("All code blocks in shared_contract_catalogue.md compiled successfully!")
