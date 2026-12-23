from pathlib import Path
import ast

root = Path(__file__).resolve().parent
errors = []

for path in root.rglob("*.py"):
    if ".venv" in path.parts:
        continue
    try:
        ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        errors.append(f"{path}: {e}")

if errors:
    print("\n".join(errors))
    raise SystemExit(1)

print("Python syntax validation passed.")
