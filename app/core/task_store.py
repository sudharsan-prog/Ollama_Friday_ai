import json
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path


class TaskStore:
    """Persistent SQLite task queue and history. Restart recovery never replays actions."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._initialize()
        self.recover_interrupted()

    def _connect(self):
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    safe_message TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    error_type TEXT
                )
            """)

    def create(self, agent_id, tool, message=""):
        task_id = str(uuid.uuid4())
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO tasks(task_id, agent_id, tool, status, progress, safe_message, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
                (task_id, agent_id[:100], tool[:100], "queued", 0, str(message or "")[:500], now, now),
            )
        return task_id

    def update(self, task_id, status=None, progress=None, message=None, error_type=None):
        now = datetime.now().isoformat(timespec="seconds")
        fields = []
        values = []
        if status is not None:
            fields.append("status=?")
            values.append(status)
        if progress is not None:
            fields.append("progress=?")
            values.append(max(0, min(100, int(progress))))
        if message is not None:
            fields.append("safe_message=?")
            values.append(str(message)[:500])
        if error_type is not None:
            fields.append("error_type=?")
            values.append(str(error_type)[:100])
        if status in {"completed", "failed", "cancelled", "rejected"}:
            fields.append("completed_at=?")
            values.append(now)
        fields.append("updated_at=?")
        values.append(now)
        values.append(task_id)
        with self._lock, self._connect() as connection:
            connection.execute("UPDATE tasks SET " + ", ".join(fields) + " WHERE task_id=?", values)

    def cancel(self, task_id):
        task = self.get(task_id)
        if not task:
            return False
        if task["status"] in {"completed", "failed", "cancelled", "rejected"}:
            return False
        self.update(task_id, status="cancelled", progress=task["progress"], message="Task cancelled by user.")
        return True

    def recover_interrupted(self):
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as connection:
            connection.execute(
                "UPDATE tasks SET status='interrupted', safe_message='Interrupted during application restart; action was not replayed.', updated_at=?, completed_at=? WHERE status IN ('queued','running','waiting_approval','starting')",
                (now, now),
            )

    def get(self, task_id):
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            return dict(row) if row else None

    def list(self, limit=100):
        with self._lock, self._connect() as connection:
            rows = connection.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 500)),)).fetchall()
            return [dict(row) for row in rows]
