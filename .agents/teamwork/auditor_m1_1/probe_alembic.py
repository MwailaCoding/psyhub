"""Probe test for Alembic ScriptDirectory and configuration."""
from alembic.config import Config
from alembic.script import ScriptDirectory

try:
    cfg = Config("c:/Users/Ledisha/Desktop/PsychHub/database/alembic.ini")
    script = ScriptDirectory.from_config(cfg)
    print("ScriptDirectory initialized successfully!")
except Exception as e:
    print(f"Caught error: {type(e).__name__}: {e}")
