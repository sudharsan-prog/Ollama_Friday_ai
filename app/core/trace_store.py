"""Minimal privacy-conscious SQLite execution trace store for FRIDAY.

Only routing/execution metadata is retained. User prompts, document excerpts,
URLs, filesystem paths, and tool arguments are deliberately not persisted.
"""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional


class AgentTraceStore:
    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self):
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS agent_traces (
                    trace_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    required_capabilities TEXT NOT NULL,
                    approval_required INTEGER NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    input_length INTEGER NOT NULL,
                    error_type TEXT
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_agent_traces_timestamp ON agent_traces(timestamp)")
            # Keep normal application code from mutating historical rows.
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS agent_traces_no_update
                BEFORE UPDATE ON agent_traces BEGIN
                    SELECT RAISE(ABORT, 'agent traces are append-only');
                END
            """)
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS agent_traces_no_delete
                BEFORE DELETE ON agent_traces BEGIN
                    SELECT RAISE(ABORT, 'agent traces are append-only');
                END
            """)

    def record(self, *, agent: str, tool: str, outcome: str,
               required_capabilities=(), approval_required=False,
               duration_ms=0, input_length=0, error_type: Optional[str] = None) -> str:
        trace_id = uuid.uuid4().hex
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        capabilities = json.dumps(sorted(set(required_capabilities)), ensure_ascii=True)
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO agent_traces
                   (trace_id, timestamp, agent, tool, outcome, required_capabilities,
                    approval_required, duration_ms, input_length, error_type)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (trace_id, timestamp, str(agent)[:80], str(tool)[:80], str(outcome)[:40],
                 capabilities, int(bool(approval_required)), max(0, int(duration_ms)),
                 max(0, int(input_length)), str(error_type)[:120] if error_type else None),
            )
        return trace_id

    def recent(self, limit=20):
        limit = min(max(int(limit), 1), 100)
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT trace_id, timestamp, agent, tool, outcome,
                          required_capabilities, approval_required, duration_ms,
                          input_length, error_type
                   FROM agent_traces ORDER BY timestamp DESC, rowid DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["required_capabilities"] = json.loads(item["required_capabilities"])
            item["approval_required"] = bool(item["approval_required"])
            result.append(item)
        return result

    def count(self):
        with self._connect() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM agent_traces").fetchone()[0])
