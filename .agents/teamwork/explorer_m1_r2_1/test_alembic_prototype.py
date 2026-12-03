"""
Prototype test suite for Alembic configuration and operational commands.
"""

import os
import subprocess
import sys
import configparser
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic import command


DATABASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "database"))
ALEMBIC_INI_PATH = os.path.join(DATABASE_DIR, "alembic.ini")
TEST_INI_PATH = os.path.join(os.path.dirname(__file__), "test_alembic.ini")


def test_configparser_file_template_interpolation():
    """Verify alembic.ini file_template parses without InterpolationMissingOptionError."""
    parser = configparser.ConfigParser()
    parser.read(TEST_INI_PATH)
    file_template = parser.get("alembic", "file_template")
    assert file_template == "%(rev)s_%(slug)s"


def test_alembic_script_directory_from_config():
    """Verify ScriptDirectory loads successfully without configparser crash."""
    cfg = Config(TEST_INI_PATH)
    script_dir = ScriptDirectory.from_config(cfg)
    assert script_dir.file_template == "%(rev)s_%(slug)s"


def test_alembic_heads_api():
    """Verify command.heads executes without exception."""
    cfg = Config(TEST_INI_PATH)
    # heads should run cleanly
    command.heads(cfg)


def test_alembic_check_api_with_sqlite():
    """Verify command.check executes cleanly against SQLite in-memory."""
    cfg = Config(TEST_INI_PATH)
    cfg.set_main_option("sqlalchemy.url", "sqlite:///:memory:")
    # check compares metadata against db; should complete without error
    command.check(cfg)


def test_alembic_cli_heads():
    """Verify alembic executable returns exit code 0 on heads."""
    venv_alembic = os.path.join(DATABASE_DIR, "venv", "Scripts", "alembic.exe")
    res = subprocess.run([venv_alembic, "-c", TEST_INI_PATH, "heads"], capture_output=True, text=True)
    assert res.returncode == 0, f"Alembic heads failed: {res.stderr}"


def test_alembic_cli_check_with_sqlite():
    """Verify alembic executable returns exit code 0 on check when PSYCHHUB_DB_URL is set."""
    venv_alembic = os.path.join(DATABASE_DIR, "venv", "Scripts", "alembic.exe")
    env = os.environ.copy()
    env["PSYCHHUB_DB_URL"] = "sqlite:///:memory:"
    res = subprocess.run([venv_alembic, "-c", TEST_INI_PATH, "check"], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"Alembic check failed: {res.stderr}"
