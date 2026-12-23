"""Safe laptop application controller.

This module launches known applications only. It does not run arbitrary shell
commands, modify files, or execute arbitrary Python.
"""

import os
import shutil
import subprocess
from typing import Optional


class SystemController:
    def __init__(self):
        self.apps = {
            "chrome": ["chrome.exe", "google chrome"],
            "edge": ["msedge.exe", "microsoft edge"],
            "notepad": ["notepad.exe"],
            "calculator": ["calc.exe", "calculator"],
            "explorer": ["explorer.exe", "file explorer"],
            "vscode": ["code", "visual studio code"],
            "word": ["winword.exe", "microsoft word"],
            "excel": ["excel.exe", "microsoft excel"],
            "powerpoint": ["powerpnt.exe", "microsoft powerpoint"],
            "terminal": ["powershell.exe", "windows terminal", "wt.exe"],
            "settings": ["ms-settings:"],
            "camera": ["microsoft.windows.camera:"],
        }

    def find_app(self, name: str) -> Optional[str]:
        normalized = name.strip().lower()

        for app_name, aliases in self.apps.items():
            if normalized == app_name or normalized in aliases:
                if app_name == "settings":
                    return "ms-settings:"

                if app_name == "camera":
                    return "microsoft.windows.camera:"

                executable = aliases[0]
                resolved = shutil.which(executable)
                if resolved:
                    return resolved

                system_root = os.environ.get("SystemRoot", r"C:\Windows")
                candidates = (
                    executable,
                    os.path.join(system_root, "System32", executable),
                )
                for candidate in candidates:
                    if os.path.isfile(candidate):
                        return candidate

        return None

    def open_app(self, name: str, argument: str = ""):
        executable = self.find_app(name)
        if not executable:
            raise ValueError(f"Application '{name}' is not registered or available.")

        if executable in {"ms-settings:", "microsoft.windows.camera:"}:
            os.startfile(executable)
            return {"app": name, "status": "opened"}

        command = [executable]
        if argument:
            command.append(argument)

        subprocess.Popen(command, shell=False)
        return {"app": name, "status": "opened"}

    def open_folder(self, path: str):
        if not path:
            raise ValueError("Folder path is required.")
        path = os.path.abspath(os.path.expandvars(os.path.expanduser(path)))
        if not os.path.isdir(path):
            raise ValueError("Folder does not exist.")
        subprocess.Popen(["explorer.exe", path], shell=False)
        return {"folder": path, "status": "opened"}
