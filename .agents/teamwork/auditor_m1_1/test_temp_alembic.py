"""Test alembic behavior in database directory with escaped template."""
import os
import shutil
from alembic.config import Config
from alembic.script import ScriptDirectory

os.chdir("c:/Users/Ledisha/Desktop/PsychHub/database")

with open("alembic.ini", "r") as f:
    lines = f.readlines()

new_lines = [
    line.replace("file_template = %(rev)s_%(slug)s", "file_template = %%(rev)s_%%(slug)s")
    for line in lines
]

with open("alembic_test_temp.ini", "w") as f:
    f.writelines(new_lines)

try:
    cfg = Config("alembic_test_temp.ini")
    script = ScriptDirectory.from_config(cfg)
    print("ScriptDirectory created successfully!")
    print(f"Versions dir: {script.versions}")
    print(f"Heads: {script.get_heads()}")
finally:
    if os.path.exists("alembic_test_temp.ini"):
        os.remove("alembic_test_temp.ini")
