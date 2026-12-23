import json
from pathlib import Path
from typing import List


class MemoryStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._save([])

    def _load(self) -> list:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []

    def _save(self, data: list) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self.path)

    def add(self, instruction: str) -> None:
        instruction = instruction.strip()
        if not instruction:
            return
        data = self._load()
        if instruction not in data:
            data.append(instruction)
            self._save(data)

    def remove(self, instruction: str) -> bool:
        data = self._load()
        matches = [x for x in data if x.lower() != instruction.lower()]
        changed = len(matches) != len(data)
        if changed:
            self._save(matches)
        return changed

    def all(self) -> List[str]:
        return self._load()
