import tempfile
from pathlib import Path

from app.agent import JarvisAgent
from app.memory import MemoryStore


def test_learn_command():
    with tempfile.TemporaryDirectory() as d:
        store = MemoryStore(Path(d) / "memory.json")
        agent = JarvisAgent(store)
        answer = agent.handle("Jarvis, learn that I like Python")
        assert "நினைவில்" in answer
        assert "I like Python" in store.all()[0]
