import tempfile
from pathlib import Path

from app.memory import MemoryStore


def test_memory_round_trip():
    with tempfile.TemporaryDirectory() as d:
        store = MemoryStore(Path(d) / "memory.json")
        store.add("User prefers concise answers.")
        assert store.all() == ["User prefers concise answers."]
        assert store.remove("User prefers concise answers.")
        assert store.all() == []
