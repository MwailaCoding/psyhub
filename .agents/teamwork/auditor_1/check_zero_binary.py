import inspect
from pathlib import Path
import sys

# Add database/src to path
sys.path.insert(0, r"c:\Users\Ledisha\Desktop\PsychHub\database\src")

try:
    import psychhub_db.models
    from psychhub_db.core.base import Base
    import sqlalchemy.types as types
    
    print("=== INSPECTING PSYCHHUB_DB FOR BINARY / BYTEA COLUMNS ===")
    binary_cols = []
    total_tables = 0
    total_cols = 0
    
    for table_name, table in Base.metadata.tables.items():
        total_tables += 1
        for col in table.columns:
            total_cols += 1
            if isinstance(col.type, (types.LargeBinary, types.BINARY, types.VARBINARY)):
                binary_cols.append((table_name, col.name, str(col.type)))
                
    print(f"Total tables inspected: {total_tables}")
    print(f"Total columns inspected: {total_cols}")
    print(f"Binary / LargeBinary columns found: {len(binary_cols)}")
    for tname, cname, ctype in binary_cols:
        print(f"  {tname}.{cname}: {ctype}")
    if len(binary_cols) == 0:
        print("VERIFIED: Zero binary/BYTEA columns in psychhub_db! Pure relational metadata only.")
except Exception as e:
    print(f"Error inspecting psychhub_db: {e}")
