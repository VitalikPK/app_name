"""SQLite-сховище: картки, кешбек-пропозиції, знижки на пальне, покупки."""
import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.environ.get("CASHBACK_DB", "cashback.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY,
    bank TEXT NOT NULL,
    name TEXT NOT NULL,
    base_percent REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS cashbacks (
    id INTEGER PRIMARY KEY,
    card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    percent REAL NOT NULL,
    monthly_cap REAL,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS fuel_discounts (
    id INTEGER PRIMARY KEY,
    network TEXT NOT NULL,
    fuel_type TEXT,
    uah_per_liter REAL,
    percent REAL,
    card_id INTEGER REFERENCES cards(id) ON DELETE CASCADE,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY,
    card_id INTEGER NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    amount REAL NOT NULL,
    cashback REAL NOT NULL,
    date TEXT NOT NULL
);
"""


def connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def tx(conn: sqlite3.Connection):
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def insert(conn: sqlite3.Connection, table: str, data: dict) -> int:
    """Вставка рядка; enum -> value, date -> ISO."""
    data = {k: (v.value if hasattr(v, "value") else v.isoformat() if hasattr(v, "isoformat") else v)
            for k, v in data.items()}
    cols = ", ".join(data)
    marks = ", ".join(f":{k}" for k in data)
    with tx(conn):
        return conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", data).lastrowid


def delete(conn: sqlite3.Connection, table: str, item_id: int) -> bool:
    with tx(conn):
        return conn.execute(f"DELETE FROM {table} WHERE id=?", (item_id,)).rowcount > 0


def card_exists(conn: sqlite3.Connection, card_id: int) -> bool:
    return conn.execute("SELECT 1 FROM cards WHERE id=?", (card_id,)).fetchone() is not None
