from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")
DATABASE_FILENAME = os.getenv("DATABASE_PATH", "udsalgstracker.db")
DATABASE_PATH = BASE_DIR.parent / DATABASE_FILENAME


_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    name TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL,
    url TEXT,
    scraped_at TEXT NOT NULL,
    UNIQUE(store, name, url)
)
"""


def get_connection() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DATABASE_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _has_unique_constraint(cursor: sqlite3.Cursor) -> bool:
    """Return True if the existing `products` table already has our UNIQUE constraint."""
    cursor.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='products'"
    )
    row = cursor.fetchone()
    if row is None:
        return False
    normalized = "".join((row["sql"] or "").lower().split())
    return "unique(store,name,url)" in normalized


def _migrate_add_unique(conn: sqlite3.Connection) -> None:
    """Rebuild the products table with a UNIQUE(store, name, url) constraint.

    `INSERT OR IGNORE` during the copy dedupes any rows already present.
    """
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN")
        cursor.execute(
            """
            CREATE TABLE products_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                store TEXT NOT NULL,
                name TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL,
                url TEXT,
                scraped_at TEXT NOT NULL,
                UNIQUE(store, name, url)
            )
            """
        )
        cursor.execute(
            """
            INSERT OR IGNORE INTO products_new
                (id, store, name, amount, currency, url, scraped_at)
            SELECT id, store, name, amount, currency, url, scraped_at
            FROM products
            """
        )
        cursor.execute("DROP TABLE products")
        cursor.execute("ALTER TABLE products_new RENAME TO products")
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def initialize_database() -> None:
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_CREATE_TABLE_SQL)
        conn.commit()

        # One-shot migration for databases created before the UNIQUE constraint existed.
        if not _has_unique_constraint(cursor):
            _migrate_add_unique(conn)
    finally:
        conn.close()


def insert_products(products: Iterable["Product"]) -> None:
    from backend.models import Product  # noqa: F401  (kept for type hint intent)

    conn = get_connection()
    try:
        cursor = conn.cursor()
        rows = [
            (
                product.store,
                product.name,
                product.price.amount,
                product.price.currency,
                str(product.url) if product.url else None,
                product.scraped_at.isoformat()
                if product.scraped_at
                else datetime.utcnow().isoformat(),
            )
            for product in products
        ]
        cursor.executemany(
            """
            INSERT INTO products (store, name, amount, currency, url, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(store, name, url) DO UPDATE SET
                amount = excluded.amount,
                currency = excluded.currency,
                scraped_at = excluded.scraped_at
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()
