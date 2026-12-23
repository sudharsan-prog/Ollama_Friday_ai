"""Permission manager for FRIDAY desktop and external actions."""

import json
import os
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional


class PermissionManager:
    """Manage approved actions and pending user permissions."""

    _LOCK = threading.RLock()

    ALLOWED_APPS = {
        "chrome",
        "edge",
        "notepad",
        "calculator",
        "explorer",
        "code",
        "vscode",
        "word",
        "excel",
        "powerpoint",
        "terminal",
        "settings",
        "camera",
        "camara",
        "window camera",
        "window camara",
        "windows camera",
        "windows camara",
    }

    ALLOWED_FOLDERS = {
        "downloads",
        "documents",
        "desktop",
        "pictures",
        "videos",
    }

    ALLOWED_ACTIONS = {
        "capture_screenshot",
        "capture_camera",
        "analyze_camera", "scrape_jobs", "analyze_screen", "os_control", "query_vault", "live_weather", "window_control",
        "open_app",
        "open_folder",
        "browser_search",
        "open_url",
        "modify_source",
        "delete_file",
        "install_package",
        "run_script",
        "send_external",
        "create_folder",
        "create_file",
        "read_file",
        "search_directory",
        
        
        "get_system_info",
        "run_project",
    }

    def __init__(self, log_path: Optional[Path] = None):
        base = Path(__file__).resolve().parents[2]
        self.log_path = (
            Path(log_path)
            if log_path is not None
            else base / "data" / "execution_history.json"
        )
        self.pending_path = self.log_path.parent / "pending_actions.json"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self, path: Path) -> list:
        with self._LOCK:
            for attempt in range(5):
                try:
                    if not path.exists():
                        return []
                    raw = path.read_text(encoding="utf-8")
                    if not raw.strip():
                        return []
                    value = json.loads(raw)
                    return value if isinstance(value, list) else []
                except PermissionError:
                    time.sleep(0.03 * (attempt + 1))
                except (OSError, json.JSONDecodeError) as error:
                    print(f"[FRIDAY PERMISSION READ ERROR] {error}")
                    return []
            return []

    def _write(self, path: Path, value: list) -> None:
        with self._LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    suffix=".tmp",
                    prefix=path.stem + "_",
                    dir=str(path.parent),
                    delete=False,
                ) as temporary:
                    temporary_path = Path(temporary.name)
                    json.dump(value, temporary, ensure_ascii=False, indent=2)
                    temporary.flush()
                    os.fsync(temporary.fileno())

                last_error = None
                for attempt in range(8):
                    try:
                        os.replace(str(temporary_path), str(path))
                        last_error = None
                        break
                    except PermissionError as err:
                        last_error = err
                        time.sleep(0.04 * (attempt + 1))

                if last_error is not None:
                    path.write_text(
                        json.dumps(value, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
            except OSError as error:
                print(f"[FRIDAY PERMISSION WRITE ERROR] {error}")
                raise
            finally:
                if temporary_path is not None and temporary_path.exists():
                    try:
                        temporary_path.unlink()
                    except OSError:
                        pass

    def validate_action(self, action: str, payload: Dict) -> Optional[str]:
        action = str(action).strip().lower()
        if not isinstance(payload, dict):
            return "Invalid action payload."
        if action not in self.ALLOWED_ACTIONS:
            return "Unknown or invalid action."

        if action in {"capture_screenshot", "capture_camera", "analyze_camera", "scrape_jobs", "analyze_screen", "os_control", "query_vault", "live_weather", "window_control"}:
            return {"allowed": True, "requires_approval": False, "risk": "low"}
            return None

        if action == "open_app":
            app_name = str(payload.get("app", "")).strip().lower()
            if app_name not in self.ALLOWED_APPS:
                return "Application is not allowlisted."

        if action == "open_folder":
            folder = str(payload.get("folder", "")).strip().lower()
            if folder not in self.ALLOWED_FOLDERS:
                return "Folder is not allowlisted."

        if action in {"open_url", "browser_search"}:
            target = str(payload.get("query") or payload.get("url") or "").strip()
            if not target:
                return "Missing browser target."

        if action in {
            "create_folder",
            "create_file",
            "read_file",
            "search_directory",
            
        
        }:
            target = str(
                payload.get("path")
                or payload.get("folder")
                or payload.get("directory")
                or ""
            ).strip()
            if not target:
                return "Missing approved target path."

        if action in {
            "run_project",
            "run_script",
            "modify_source",
            "delete_file",
            "install_package",
        }:
            return "Unregistered or unsupported consequential action."

        return None

    def request_action(self, action: str, payload: Dict, reason: str = "") -> Dict:
        with self._LOCK:
            validation_error = self.validate_action(action, payload)
            if validation_error:
                return {"success": False, "error": validation_error}

            pending = self._read(self.pending_path)
            record = {
                "id": str(uuid.uuid4()),
                "action": action,
                "payload": payload,
                "reason": reason,
                "status": "pending",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
            pending.append(record)
            pending = pending[-100:]
            self._write(self.pending_path, pending)
            self._log("pending", record)
            return {"success": True, "pending": record}

    def list_pending(self) -> list:
        return [
            item
            for item in self._read(self.pending_path)
            if item.get("status") == "pending"
        ]

    def get_action(self, action_id: str) -> Optional[Dict]:
        for item in self._read(self.pending_path):
            if item.get("id") == action_id:
                return item
        return None

    def approve(self, action_id: str) -> Dict:
        with self._LOCK:
            pending = self._read(self.pending_path)
            for item in pending:
                if item.get("id") == action_id and item.get("status") == "pending":
                    item["status"] = "approved"
                    item["resolved_at"] = datetime.now().isoformat(timespec="seconds")
                    self._write(self.pending_path, pending)
                    self._log("approved", item)
                    return {"success": True, "action": item}
            return {"success": False, "error": "Pending action not found."}

    def reject(self, action_id: str) -> Dict:
        with self._LOCK:
            pending = self._read(self.pending_path)
            for item in pending:
                if item.get("id") == action_id and item.get("status") == "pending":
                    item["status"] = "rejected"
                    item["resolved_at"] = datetime.now().isoformat(timespec="seconds")
                    remaining = [
                        candidate
                        for candidate in pending
                        if candidate.get("id") != action_id
                    ]
                    self._write(self.pending_path, remaining)
                    self._log("rejected", item)
                    return {"success": True, "action": item}
            return {"success": False, "error": "Pending action not found."}

    def cancel(self, action_id: str) -> Dict:
        return self.reject(action_id)

    def history(self, limit: int = 50) -> list:
        return self._read(self.log_path)[-limit:][::-1]

    def _log(self, status: str, record: Dict) -> None:
        with self._LOCK:
            history = self._read(self.log_path)
            history.append({
                "id": record["id"],
                "action": record["action"],
                "payload": record["payload"],
                "status": status,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
            })
            self._write(self.log_path, history[-500:])
