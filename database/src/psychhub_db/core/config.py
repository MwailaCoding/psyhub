"""
Database Configuration Module.
Provides centralized, validated configuration for PostgreSQL connectivity,
connection pool parameters, and multi-role URL derivation.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from sqlalchemy.engine import URL, make_url


def ensure_windows_libpq() -> None:
    """Ensure Windows can locate libpq.dll for psycopg C-extension."""
    if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
        candidates = [
            os.getenv("POSTGRES_BIN_PATH"),
            r"C:\Program Files\PostgreSQL\18\bin",
            r"C:\Program Files\PostgreSQL\18\pgAdmin 4\runtime",
            r"C:\Program Files\PostgreSQL\17\bin",
            r"C:\Program Files\PostgreSQL\16\bin",
        ]
        for path in candidates:
            if path and os.path.isdir(path):
                try:
                    os.add_dll_directory(path)
                    break
                except OSError:
                    continue


# Run DLL registration early upon module import
ensure_windows_libpq()


@dataclass(frozen=True)
class DatabaseSettings:
    """
    Immutable database settings container.
    Reads from environment variables with fallback to PostgreSQL 18.6 local defaults.
    """

    # Connection parameters
    host: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_PORT", "5432")))
    user: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_USER", "db_app"))
    password: str = field(
        default_factory=lambda: os.getenv(
            "PSYCHHUB_DB_PASSWORD",
            os.getenv("PSYCHHUB_APP_PASSWORD", "app_dev_secret_2026"),
        )
    )
    name: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_NAME", "psychhub_dev"))
    schema: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_SCHEMA", "public"))
    sslmode: str = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_SSLMODE", "prefer"))

    # Direct override URL (if provided)
    url_override: str | None = field(default_factory=lambda: os.getenv("PSYCHHUB_DB_URL"))

    # Test database override
    test_db_name: str = field(default_factory=lambda: os.getenv("PSYCHHUB_TEST_DB_NAME", "psychhub_test"))
    test_url_override: str | None = field(default_factory=lambda: os.getenv("PSYCHHUB_TEST_DB_URL"))

    # Connection pool parameters
    pool_size: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_POOL_SIZE", "10")))
    max_overflow: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_MAX_OVERFLOW", "20")))
    pool_timeout: float = field(default_factory=lambda: float(os.getenv("PSYCHHUB_DB_POOL_TIMEOUT", "30.0")))
    pool_recycle: int = field(default_factory=lambda: int(os.getenv("PSYCHHUB_DB_POOL_RECYCLE", "1800")))
    pool_pre_ping: bool = field(
        default_factory=lambda: os.getenv("PSYCHHUB_DB_POOL_PRE_PING", "true").lower() in ("true", "1", "yes")
    )
    echo: bool = field(
        default_factory=lambda: os.getenv("PSYCHHUB_DB_ECHO", "false").lower() in ("true", "1", "yes")
    )
    echo_pool: bool = field(
        default_factory=lambda: os.getenv("PSYCHHUB_DB_ECHO_POOL", "false").lower() in ("true", "1", "yes")
    )

    def _normalize_driver(self, raw_url: str, async_driver: bool = False) -> str:
        """Ensure driver scheme points to psycopg 3."""
        target_driver = "postgresql+psycopg_async" if async_driver else "postgresql+psycopg"
        url = make_url(raw_url)
        if url.drivername in ("postgresql", "postgres", "postgresql+psycopg2"):
            url = url.set(drivername=target_driver)
        elif async_driver and url.drivername == "postgresql+psycopg":
            url = url.set(drivername=target_driver)
        elif not async_driver and url.drivername == "postgresql+psycopg_async":
            url = url.set(drivername=target_driver)
        return url.render_as_string(hide_password=False)

    def get_sync_url(self) -> str:
        """Construct synchronous database URL using psycopg 3."""
        if self.url_override:
            return self._normalize_driver(self.url_override, async_driver=False)

        query_params: dict[str, str] = {}
        if self.sslmode:
            query_params["sslmode"] = self.sslmode
        if self.schema and self.schema != "public":
            query_params["options"] = f"-c search_path={self.schema}"

        url_obj = URL.create(
            drivername="postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
            query=query_params,
        )
        return url_obj.render_as_string(hide_password=False)

    def get_async_url(self) -> str:
        """Construct asynchronous database URL using psycopg_async."""
        if self.url_override:
            return self._normalize_driver(self.url_override, async_driver=True)

        query_params: dict[str, str] = {}
        if self.sslmode:
            query_params["sslmode"] = self.sslmode
        if self.schema and self.schema != "public":
            query_params["options"] = f"-c search_path={self.schema}"

        url_obj = URL.create(
            drivername="postgresql+psycopg_async",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
            query=query_params,
        )
        return url_obj.render_as_string(hide_password=False)

    def get_test_url(self, async_driver: bool = False) -> str:
        """Construct URL targeting the isolated test database."""
        if self.test_url_override:
            return self._normalize_driver(self.test_url_override, async_driver=async_driver)

        driver = "postgresql+psycopg_async" if async_driver else "postgresql+psycopg"
        url_obj = URL.create(
            drivername=driver,
            username=os.getenv("PSYCHHUB_TEST_DB_USER", self.user),
            password=os.getenv(
                "PSYCHHUB_TEST_DB_PASSWORD",
                os.getenv("PSYCHHUB_TEST_PASSWORD", self.password),
            ),
            host=self.host,
            port=self.port,
            database=self.test_db_name,
            query={"sslmode": self.sslmode} if self.sslmode else {},
        )
        return url_obj.render_as_string(hide_password=False)

    def get_url_for_role(self, role_user: str, role_password: str, async_driver: bool = False) -> str:
        """
        Derive a database connection URL for a specific PostgreSQL role
        (e.g., db_migrator, db_reporting, db_test).
        """
        driver = "postgresql+psycopg_async" if async_driver else "postgresql+psycopg"
        url_obj = URL.create(
            drivername=driver,
            username=role_user,
            password=role_password,
            host=self.host,
            port=self.port,
            database=self.name,
            query={"sslmode": self.sslmode} if self.sslmode else {},
        )
        return url_obj.render_as_string(hide_password=False)


# Module-level cached settings instance
_settings: DatabaseSettings | None = None


def get_settings(reload: bool = False) -> DatabaseSettings:
    """Retrieve or instantiate singleton DatabaseSettings."""
    global _settings
    if _settings is None or reload:
        _settings = DatabaseSettings()
    return _settings
