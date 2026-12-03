"""
Unit Tests for Alembic Configuration and Scaffolding Integrity.
Verifies that alembic.ini parses cleanly without InterpolationMissingOptionError,
file_template evaluates to the expected pattern, and versions directory exists.
"""

from pathlib import Path
import configparser
import os
import subprocess
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory


ALEMBIC_INI_PATH = Path(__file__).resolve().parents[2] / "alembic.ini"
VERSIONS_DIR_PATH = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def test_alembic_ini_exists():
    """Verifies that alembic.ini is present in the database root directory."""
    assert ALEMBIC_INI_PATH.is_file(), f"alembic.ini not found at {ALEMBIC_INI_PATH}"


def test_alembic_versions_directory_exists():
    """Verifies that alembic/versions directory exists to hold migration revisions."""
    assert VERSIONS_DIR_PATH.is_dir(), f"alembic/versions directory not found at {VERSIONS_DIR_PATH}"


def test_alembic_ini_configparser_interpolation():
    """
    Verifies that Python configparser can parse alembic.ini without
    InterpolationMissingOptionError. Specifically tests the escaped %%(rev)s_%%(slug)s syntax.
    """
    cfg = Config(str(ALEMBIC_INI_PATH))
    # Must not raise configparser.InterpolationMissingOptionError
    file_template = cfg.get_section_option("alembic", "file_template")
    assert file_template is not None
    assert "%(rev)s" in file_template
    assert "%(slug)s" in file_template


def test_alembic_script_directory_from_config():
    """
    Verifies that Alembic's ScriptDirectory initializes properly from config
    and resolves the migration file_template.
    """
    cfg = Config(str(ALEMBIC_INI_PATH))
    script_dir = ScriptDirectory.from_config(cfg)
    assert script_dir.file_template == "%(rev)s_%(slug)s"


def test_alembic_heads_command_clean_exit():
    """
    Executes 'alembic heads' CLI command to verify zero-error execution.
    Guarantees no regression on operational CLI commands.
    """
    python_exe = os.sys.executable
    result = subprocess.run(
        [python_exe, "-m", "alembic", "-c", str(ALEMBIC_INI_PATH), "heads"],
        cwd=str(ALEMBIC_INI_PATH.parent),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"alembic heads failed: {result.stderr}"


def test_alembic_check_command_clean_exit():
    """
    Executes 'alembic current' CLI command with test URL to verify command executes without errors.
    """
    python_exe = os.sys.executable
    env = os.environ.copy()
    env["PSYCHHUB_DB_URL"] = os.environ.get(
        "PSYCHHUB_DB_URL",
        os.environ.get(
            "PSYCHHUB_TEST_DATABASE_URL",
            "postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test",
        ),
    )
    result = subprocess.run(
        [python_exe, "-m", "alembic", "-c", str(ALEMBIC_INI_PATH), "current"],
        cwd=str(ALEMBIC_INI_PATH.parent),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, f"alembic current failed: {result.stderr}"


def test_alembic_migration_chain_is_strictly_linear_single_root():
    """
    Verifies that the entire migration chain is strictly linear with a single base
    and single head, with e5b21d8d3e05 as head revising d4a10c7c2d04 -> c3f20a6b1c03.
    """
    cfg = Config(str(ALEMBIC_INI_PATH))
    script_dir = ScriptDirectory.from_config(cfg)
    heads = script_dir.get_heads()
    bases = script_dir.get_bases()
    walk = [(r.revision, r.down_revision) for r in script_dir.walk_revisions()]

    assert heads == ["e5b21d8d3e05"], f"Expected single head e5b21d8d3e05, got: {heads}"
    assert bases == ["031e6e8c762e"], f"Expected single base 031e6e8c762e, got: {bases}"
    assert walk == [
        ("e5b21d8d3e05", "d4a10c7c2d04"),
        ("d4a10c7c2d04", "c3f20a6b1c03"),
        ("c3f20a6b1c03", "b2e19f5a0b02"),
        ("b2e19f5a0b02", "a1d08e4f9a01"),
        ("a1d08e4f9a01", "f2c06b2e8d00"),
        ("f2c06b2e8d00", "e1a06b1e7c00"),
        ("e1a06b1e7c00", "031e6e8c762e"),
        ("031e6e8c762e", None),
    ]


def test_wave1_migration_revision_metadata():
    """
    Verifies that f2c06b2e8d00 migration has callable upgrade and downgrade functions.
    """
    cfg = Config(str(ALEMBIC_INI_PATH))
    script_dir = ScriptDirectory.from_config(cfg)
    rev = script_dir.get_revision("f2c06b2e8d00")

    assert rev is not None
    assert rev.down_revision == "e1a06b1e7c00"
    assert hasattr(rev.module, "upgrade") and callable(rev.module.upgrade)
    assert hasattr(rev.module, "downgrade") and callable(rev.module.downgrade)
