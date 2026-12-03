"""PsychHub Database Engineering System root package."""

import os
import sys

# Windows DLL directory hook for PostgreSQL libpq.dll resolution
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

__version__ = "0.1.0"
