"""
Shared fixtures for smoke tests.
Uses an in-memory SQLite DB so tests are fully isolated from production data.
"""
import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Point to in-memory DB before any app module is imported
os.environ["DATABASE_PATH"] = ":memory:"
os.environ["JWT_SECRET"] = "test-secret"

from app.main import app
from app.database import get_db, SCHEMA


@pytest.fixture(scope="function")
def client():
    """Return a TestClient backed by a fresh in-memory database per test.

    StaticPool ensures every session reuses the same connection, which is
    required for SQLite :memory: — otherwise each new connection sees an
    empty database and the schema is lost.
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Session = sessionmaker(bind=engine)

    # Bootstrap schema
    with engine.connect() as conn:
        for stmt in SCHEMA.strip().split(";"):
            stmt = stmt.strip()
            if stmt:
                conn.execute(text(stmt))
        conn.commit()

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.dependency_overrides.clear()
