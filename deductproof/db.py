"""SQLite storage."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS stores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    platform TEXT,
    window_days INTEGER DEFAULT 30,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id INTEGER NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
    order_id TEXT NOT NULL,
    placed_at TEXT,
    customer TEXT,
    address TEXT,
    claimant_key TEXT,
    subtotal REAL DEFAULT 0,
    commission REAL DEFAULT 0,
    marketing REAL DEFAULT 0,
    fees REAL DEFAULT 0,
    error_charge REAL DEFAULT 0,
    adjustment REAL DEFAULT 0,
    refund REAL DEFAULT 0,
    net_payout REAL DEFAULT 0,
    expected_payout REAL DEFAULT 0,
    variance REAL DEFAULT 0,
    raw TEXT,
    imported_at TEXT,
    UNIQUE(store_id, order_id)
);
CREATE TABLE IF NOT EXISTS deductions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    store_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    amount REAL NOT NULL,
    reason TEXT,
    severity TEXT,
    contestable INTEGER DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS disputes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deduction_id INTEGER NOT NULL REFERENCES deductions(id) ON DELETE CASCADE,
    order_id INTEGER NOT NULL,
    status TEXT DEFAULT 'draft',
    channel TEXT,
    deadline TEXT,
    packet TEXT,
    claim TEXT,
    evidence TEXT DEFAULT '[]',
    recovered_amount REAL DEFAULT 0,
    decided_at TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    actor TEXT,
    action TEXT,
    entity TEXT,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_ded_store ON deductions(store_id);
CREATE INDEX IF NOT EXISTS idx_orders_key ON orders(claimant_key);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    p = Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def j(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def uj(value, default=None):
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default
