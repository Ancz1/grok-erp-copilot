"""SQLite persistence layer for captured and optimized catalog records."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import ProductRecord


class CatalogStore:
    """Thread-safe lightweight SQLite store for local ERP workbench items."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                sku TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def upsert(self, record: ProductRecord) -> ProductRecord:
        payload = json.dumps(record.to_dict(), ensure_ascii=False)
        self._conn.execute(
            """
            INSERT INTO products (sku, payload, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(sku) DO UPDATE SET
                payload = excluded.payload,
                updated_at = excluded.updated_at
            """,
            (record.sku, payload, record.captured_at),
        )
        self._conn.commit()
        return record

    def get(self, sku: str) -> ProductRecord | None:
        row = self._conn.execute(
            "SELECT payload FROM products WHERE sku = ?", (sku,)
        ).fetchone()
        if not row:
            return None
        return ProductRecord.from_dict(json.loads(row["payload"]))

    def list_all(self, limit: int = 100) -> list[ProductRecord]:
        rows = self._conn.execute(
            "SELECT payload FROM products ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [ProductRecord.from_dict(json.loads(r["payload"])) for r in rows]

    def close(self) -> None:
        self._conn.close()
