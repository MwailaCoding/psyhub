"""Probe test for Alembic ScriptDirectory with escaped percent."""
import io
import configparser
from alembic.config import Config
from alembic.script import ScriptDirectory

# Read alembic.ini and replace %(rev)s_%(slug)s with %%(rev)s_%%(slug)s
with open("c:/Users/Ledisha/Desktop/PsychHub/database/alembic.ini", "r") as f:
    content = f.read()

fixed_content = content.replace("file_template = %(rev)s_%(slug)s", "file_template = %%(rev)s_%%(slug)s")

# Test in-memory config
temp_ini = "c:/Users/Ledisha/Desktop/PsychHub/.agents/teamwork/auditor_m1_1/test_alembic.ini"
with open(temp_ini, "w") as f:
    f.write(fixed_content)

try:
    cfg = Config(temp_ini)
    script = ScriptDirectory.from_config(cfg)
    print("ScriptDirectory with escaped file_template initialized successfully!")
    print(f"Base: {script.dir}")
    print(f"Versions: {script.get_bases()}")
except Exception as e:
    print(f"Caught error even with fix: {type(e).__name__}: {e}")
