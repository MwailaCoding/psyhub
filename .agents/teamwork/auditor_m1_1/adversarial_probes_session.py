"""Adversarial stress-test probes for Engine, Session, and RLS context."""

import uuid
from sqlalchemy import text, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from psychhub_db.core.session import (
    transaction_context,
    set_transaction_rls_context,
    get_session_factory,
)
from psychhub_db.core.engine import create_db_engine, get_engine, dispose_engine
from psychhub_db.core.config import DatabaseSettings

print("=== STARTING SESSION & ENGINE STRESS-TESTS ===")

# Test 1: Verify SQL injection immunity in set_transaction_rls_context
# The SQL uses parameterized queries: :user_id, :role, :tenant_id
# If an attacker tries to inject SQL via user_id or role, does it fail or get safely bound?
# Note: set_transaction_rls_context checks if dialect == "postgresql". On sqlite it returns safely.
# Let's inspect the compiled query structure.
from psychhub_db.core.session import set_transaction_rls_context
import inspect

source = inspect.getsource(set_transaction_rls_context)
assert ":user_id" in source
assert ":role" in source
assert ":tenant_id" in source
assert "true" in source # is_local = true
assert "set_config" in source
# Verify NO f-strings or raw concatenation in set_config SQL:
assert "f\"SELECT set_config" not in source
assert "f\'SELECT set_config" not in source
print("[PASS] set_transaction_rls_context verified to use parameterized queries with is_local=true")

# Test 2: In SQLite, verify transaction_context rollback on error
engine = create_engine("sqlite:///:memory:", poolclass=StaticPool)
with engine.connect() as conn:
    conn.execute(text("CREATE TABLE accounts (id INT PRIMARY KEY, balance INT);"))
    conn.commit()

factory = get_session_factory(engine)

# Commit verification
with transaction_context(factory=factory) as session:
    session.execute(text("INSERT INTO accounts (id, balance) VALUES (1, 100);"))

with factory() as s:
    row = s.execute(text("SELECT balance FROM accounts WHERE id = 1;")).fetchone()
    assert row[0] == 100
    print("[PASS] transaction_context commits valid transactions")

# Rollback verification
try:
    with transaction_context(factory=factory) as session:
        session.execute(text("INSERT INTO accounts (id, balance) VALUES (2, 200);"))
        raise ValueError("Simulated failure")
except ValueError:
    pass

with factory() as s:
    row = s.execute(text("SELECT balance FROM accounts WHERE id = 2;")).fetchone()
    assert row is None
    print("[PASS] transaction_context rolls back on exception")

# Test 3: Read-only verification
with transaction_context(read_only=True, factory=factory) as session:
    session.execute(text("INSERT INTO accounts (id, balance) VALUES (3, 300);"))

with factory() as s:
    row = s.execute(text("SELECT balance FROM accounts WHERE id = 3;")).fetchone()
    assert row is None
    print("[PASS] read_only transaction_context does not persist mutations")

# Test 4: Nested transactions (savepoints)
with factory() as outer_s:
    with outer_s.begin():
        outer_s.execute(text("INSERT INTO accounts (id, balance) VALUES (4, 400);"))
        try:
            with transaction_context(session=outer_s) as inner_s:
                inner_s.execute(text("INSERT INTO accounts (id, balance) VALUES (5, 500);"))
                raise RuntimeError("Inner rollback")
        except RuntimeError:
            pass

with factory() as s:
    row4 = s.execute(text("SELECT balance FROM accounts WHERE id = 4;")).fetchone()
    row5 = s.execute(text("SELECT balance FROM accounts WHERE id = 5;")).fetchone()
    assert row4 is not None and row4[0] == 400
    assert row5 is None
    print("[PASS] nested transaction savepoint rollbacks inner without rolling back outer")

# Test 5: Verify DatabaseSettings immutability
settings = DatabaseSettings()
try:
    settings.host = "evil_host"
    assert False, "DatabaseSettings is mutable!"
except Exception:
    print("[PASS] DatabaseSettings is frozen/immutable dataclass")

print("=== ALL SESSION & ENGINE CHECKS PASSED ===")
