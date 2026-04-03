import os
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

# Resolve paths relative to the backend directory
_BACKEND_DIR = Path(__file__).resolve().parents[1]
_DEFAULT_DB = str(_BACKEND_DIR / "data" / "cfforecast.db")
DATABASE_PATH = os.getenv("DATABASE_PATH", _DEFAULT_DB)

Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    f"sqlite:///{DATABASE_PATH}",
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(bind=engine)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS uploads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS gl_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER NOT NULL REFERENCES uploads(id),
    entry_no TEXT,
    date TEXT NOT NULL,
    territory_key INTEGER,
    account_key INTEGER NOT NULL,
    details TEXT,
    amount REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS chart_of_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER NOT NULL REFERENCES uploads(id),
    account_key INTEGER NOT NULL,
    report TEXT NOT NULL,
    class TEXT,
    sub_class TEXT,
    sub_class2 TEXT,
    account TEXT,
    sub_account TEXT
);

CREATE TABLE IF NOT EXISTS account_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER NOT NULL REFERENCES uploads(id),
    account_key INTEGER NOT NULL,
    report TEXT NOT NULL,
    line_item TEXT NOT NULL,
    class TEXT,
    sub_class TEXT,
    is_customized INTEGER DEFAULT 0,
    UNIQUE(upload_id, account_key)
);

CREATE TABLE IF NOT EXISTS selected_quarters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER NOT NULL REFERENCES uploads(id),
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    UNIQUE(upload_id, year, quarter)
);

CREATE TABLE IF NOT EXISTS quarterly_statements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER NOT NULL REFERENCES uploads(id),
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    report TEXT NOT NULL,
    line_item TEXT NOT NULL,
    amount REAL NOT NULL,
    UNIQUE(upload_id, year, quarter, report, line_item)
);

CREATE TABLE IF NOT EXISTS forecast_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER NOT NULL REFERENCES uploads(id),
    report TEXT NOT NULL,
    line_item TEXT NOT NULL,
    method TEXT NOT NULL,
    params TEXT,
    UNIQUE(upload_id, report, line_item)
);

CREATE TABLE IF NOT EXISTS forecast_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    upload_id INTEGER NOT NULL REFERENCES uploads(id),
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    report TEXT NOT NULL,
    line_item TEXT NOT NULL,
    amount REAL NOT NULL,
    method TEXT NOT NULL,
    UNIQUE(upload_id, year, quarter, report, line_item)
);

CREATE INDEX IF NOT EXISTS idx_gl_upload ON gl_entries(upload_id);
CREATE INDEX IF NOT EXISTS idx_gl_account ON gl_entries(upload_id, account_key);
CREATE INDEX IF NOT EXISTS idx_qs_upload ON quarterly_statements(upload_id, report);
"""


def create_tables():
    with engine.connect() as conn:
        for statement in SCHEMA.strip().split(";"):
            statement = statement.strip()
            if statement:
                conn.execute(text(statement))
        conn.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
