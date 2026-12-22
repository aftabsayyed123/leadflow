"""A small index of leads so the API can list what is waiting for approval.

The full state of every lead lives in the LangGraph checkpointer; this table only holds what a list
screen needs. Both live in one SQLite file on a Docker volume (git-ignored: it holds customer data).
"""
import sqlite3
from datetime import datetime, timezone

SCHEMA = """CREATE TABLE IF NOT EXISTS leads (
    lead_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    tier TEXT,
    score INTEGER,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)"""


class LeadStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(SCHEMA)
        self.conn.commit()

    def save(self, lead_id: str, name: str, email: str, tier: str | None, score: int | None, status: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            """INSERT INTO leads (lead_id, name, email, tier, score, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(lead_id) DO UPDATE SET tier=excluded.tier, score=excluded.score,
                   status=excluded.status, updated_at=excluded.updated_at""",
            (lead_id, name, email, tier, score, status, now, now),
        )
        self.conn.commit()

    def set_status(self, lead_id: str, status: str) -> None:
        self.conn.execute("UPDATE leads SET status = ?, updated_at = ? WHERE lead_id = ?",
                          (status, datetime.now(timezone.utc).isoformat(), lead_id))
        self.conn.commit()

    def get(self, lead_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM leads WHERE lead_id = ?", (lead_id,)).fetchone()
        return dict(row) if row else None

    def recent(self, limit: int = 30) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM leads ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    def by_status(self, status: str, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM leads WHERE status = ? ORDER BY created_at LIMIT ?", (status, limit)).fetchall()
        return [dict(row) for row in rows]
