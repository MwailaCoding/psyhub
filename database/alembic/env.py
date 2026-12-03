"""Alembic migration environment for PsychHub database."""

from logging.config import fileConfig
import os
import sys

from alembic import context
from sqlalchemy import engine_from_config, pool, text

# 1. Windows libpq.dll registration hook
if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
    pg_bin_candidates = [
        os.getenv("POSTGRES_BIN_PATH"),
        r"C:\Program Files\PostgreSQL\18\bin",
        r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
        r"C:\Program Files\PostgreSQL\17\bin",
        r"C:\Program Files\PostgreSQL\16\bin",
    ]
    for candidate in pg_bin_candidates:
        if candidate and os.path.isdir(candidate):
            try:
                os.add_dll_directory(candidate)
            except OSError:
                pass

# 2. Add src to sys.path if not present
current_dir = os.path.dirname(os.path.abspath(__file__))
database_root = os.path.dirname(current_dir)
src_dir = os.path.join(database_root, "src")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

# 3. Import Base metadata and all domain models to ensure automatic detection
from psychhub_db.core.base import Base

# Import models module if available so all declared tables register with Base.metadata
try:
    import psychhub_db.models  # noqa: F401
except ImportError:
    pass

# Alembic Config object
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Set target metadata for autogenerate
target_metadata = Base.metadata


def get_url() -> str:
    """Retrieve database URL from environment or alembic.ini."""
    return os.environ.get(
        "PSYCHHUB_DB_URL",
        os.environ.get(
            "PSYCHHUB_DATABASE_URL",
            os.environ.get("DATABASE_URL", config.get_main_option("sqlalchemy.url")),
        ),
    )


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        # Ensure PostgreSQL extension btree_gist exists before creating tables/constraints
        dialect_name = connection.dialect.name
        if dialect_name == "postgresql":
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist;"))
            connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
