import os
import shutil
import subprocess
from pathlib import Path


class DesktopAutomation:
    """
    Restricted Windows desktop automation for FRIDAY.

    Supports:
    - Opening approved applications
    - Opening Windows Camera
    - Opening approved folders
    - Creating files and folders
    - Reading files
    - Searching directories
    - Capturing screenshots

    Arbitrary shell commands are not accepted.
    """

    APPLICATIONS = {
        "chrome": "chrome.exe",
        "edge": "msedge.exe",
        "notepad": "notepad.exe",
        "calculator": "calc.exe",
        "explorer": "explorer.exe",
        "code": "code",
        "vscode": "code",
        "word": "winword.exe",
        "excel": "excel.exe",
        "powerpoint": "powerpnt.exe",
        "terminal": "powershell.exe",
        "settings": "ms-settings:",
        "camera": "microsoft.windows.camera:",
        "camara": "microsoft.windows.camera:",
        "window camera": "microsoft.windows.camera:",
        "window camara": "microsoft.windows.camera:",
        "windows camera": "microsoft.windows.camera:",
        "windows camara": "microsoft.windows.camera:",
    }

    def __init__(self, approved_roots=None):
        profile = Path(os.path.expandvars("%USERPROFILE%"))

        defaults = [
            profile / "Documents",
            profile / "Downloads",
            profile / "Desktop",
            Path(os.getcwd()).resolve(),
        ]

        self.approved_roots = [
            Path(p).resolve()
            for p in (approved_roots or defaults)
            if p
        ]

    # ==========================================================
    # APPROVED PATH VALIDATION
    # ==========================================================

    def _approved_path(self, raw_path, allow_create=False):
        path = Path(
            os.path.expandvars(
                os.path.expanduser(str(raw_path))
            )
        ).resolve()

        if not any(
            path == root or root in path.parents
            for root in self.approved_roots
        ):
            raise PermissionError(
                "Path is outside approved folders."
            )

        if not allow_create and not path.exists():
            raise FileNotFoundError(
                "Target does not exist."
            )

        return path

    # ==========================================================
    # APPLICATION LAUNCHING
    # ==========================================================

    def open_application(self, name):
        key = str(name).strip().lower()

        if key not in self.APPLICATIONS:
            raise PermissionError(
                "Application is not allowlisted."
            )

        # Windows Camera and Settings use URI protocols.
        if key in {"camera", "camara", "window camera", "window camara", "windows camera", "windows camara", "settings"}:

            if os.name != "nt":
                raise RuntimeError(
                    "This application requires Windows."
                )

            subprocess.Popen(
                [
                    "explorer.exe",
                    self.APPLICATIONS[key]
                ],
                shell=False
            )

            return {
                "application": key,
                "status": "launch_requested"
            }

        executable = shutil.which(
            self.APPLICATIONS[key]
        )

        if executable:
            subprocess.Popen(
                [executable],
                shell=False
            )

        elif (
            key == "calculator"
            and os.path.isfile(
                r"C:\Windows\System32\calc.exe"
            )
        ):
            subprocess.Popen(
                [r"C:\Windows\System32\calc.exe"],
                shell=False
            )

        else:
            raise FileNotFoundError(
                f"Application executable is unavailable: {key}"
            )

        return {
            "application": key,
            "status": "launch_requested"
        }

    # ==========================================================
    # OPEN FOLDER
    # ==========================================================

    def open_folder(self, raw_path):
        path = self._approved_path(raw_path)

        if not path.is_dir():
            raise ValueError(
                "Target is not a folder."
            )

        subprocess.Popen(
            ["explorer.exe", str(path)],
            shell=False
        )

        return {
            "path": str(path),
            "status": "opened"
        }

    # ==========================================================
    # CREATE FOLDER
    # ==========================================================

    def create_folder(self, raw_path):
        path = self._approved_path(
            raw_path,
            allow_create=True
        )

        path.mkdir(
            parents=True,
            exist_ok=False
        )

        return {
            "path": str(path),
            "status": "created"
        }

    # ==========================================================
    # CREATE FILE
    # ==========================================================

    def create_file(self, raw_path, content=""):
        path = self._approved_path(
            raw_path,
            allow_create=True
        )

        if path.exists():
            raise FileExistsError(
                "File already exists."
            )

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        path.write_text(
            str(content),
            encoding="utf-8"
        )

        return {
            "path": str(path),
            "status": "created"
        }

    # ==========================================================
    # READ FILE
    # ==========================================================

    def read_file(self, raw_path, max_bytes=1000000):
        path = self._approved_path(raw_path)

        if not path.is_file():
            raise ValueError(
                "Target is not a file."
            )

        if path.stat().st_size > max_bytes:
            raise ValueError(
                "File is too large for this operation."
            )

        return {
            "path": str(path),
            "text": path.read_text(
                encoding="utf-8",
                errors="replace"
            )[:100000]
        }

    # ==========================================================
    # SEARCH DIRECTORY
    # ==========================================================

    def search_directory(
        self,
        raw_path,
        pattern,
        limit=100
    ):
        path = self._approved_path(raw_path)

        if not path.is_dir():
            raise ValueError(
                "Target is not a directory."
            )

        matches = []
        needle = str(pattern).lower().strip()

        for root, dirs, files in os.walk(path):

            dirs[:] = [
                d for d in dirs
                if d not in {
                    ".git",
                    "node_modules",
                    ".venv",
                    "__pycache__"
                }
            ]

            for name in files:

                if not needle or needle in name.lower():

                    matches.append(
                        str(Path(root) / name)
                    )

                    if len(matches) >= limit:
                        return {
                            "path": str(path),
                            "matches": matches
                        }

        return {
            "path": str(path),
            "matches": matches
        }

    # ==========================================================
    # SCREENSHOT CAPTURE
    # ==========================================================

    def screenshot(self, output_directory=None):

        try:
            import pyautogui

        except Exception as error:
            raise RuntimeError(
                "Screenshot support requires pyautogui."
            ) from error

        directory = self._approved_path(
            output_directory
            or (Path(os.getcwd()) / "data" / "screenshots"),
            allow_create=True
        )

        directory.mkdir(
            parents=True,
            exist_ok=True
        )

        from datetime import datetime

        output = directory / (
            "screen-"
            + datetime.now().strftime("%Y%m%d-%H%M%S")
            + ".png"
        )

        pyautogui.screenshot(
            str(output)
        )

        return {
            "path": str(output),
            "status": "captured"
        }

    def capture_camera(self, output_directory=None):
        try:
            import cv2
        except Exception as error:
            raise RuntimeError("Camera capture requires opencv-python.") from error

        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/IM", "WindowsCamera.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        directory = self._approved_path(
            output_directory or (Path(os.getcwd()) / "data" / "captures"),
            allow_create=True,
        )
        directory.mkdir(parents=True, exist_ok=True)

        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            raise RuntimeError("Could not access webcam.")

        try:
            for _ in range(8):
                cap.read()
            ok, frame = cap.read()
            if not ok or frame is None:
                raise RuntimeError("Failed to capture frame from webcam.")
            from datetime import datetime
            output = directory / ("capture-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".jpg")
            cv2.imwrite(str(output), frame)
            if os.name == "nt":
                os.startfile(str(output))
            return {"path": str(output), "status": "captured"}
        finally:
            cap.release()


    def analyze_camera(self, output_directory=None):
        try:
            import cv2
        except Exception as error:
            raise RuntimeError("Camera analysis requires opencv-python.") from error

        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/IM", "WindowsCamera.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        directory = self._approved_path(
            output_directory or (Path(os.getcwd()) / "data" / "captures"),
            allow_create=True,
        )
        directory.mkdir(parents=True, exist_ok=True)

        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            raise RuntimeError("Could not access webcam.")

        try:
            for _ in range(10):
                cap.read()
            ok, frame = cap.read()
            if not ok or frame is None:
                raise RuntimeError("Failed to capture frame from webcam.")

            from datetime import datetime
            ts = datetime.now().strftime("%Y%m%d-%H%M%S")
            raw_output = directory / f"raw-{ts}.jpg"
            cv2.imwrite(str(raw_output), frame)

            # 1. Run YOLO-World open-vocabulary detection if available, else YOLOv8n
            detections = []
            counts = {}
            annotated = frame.copy()
            try:
                from ultralytics import YOLO
                model_path = Path(os.getcwd()) / "data" / "models" / "yolov8n.pt"
                model_path.parent.mkdir(parents=True, exist_ok=True)
                model = YOLO(str(model_path))
                results = model(frame, verbose=False)[0]
                for box in results.boxes:
                    cls_id = int(box.cls[0])
                    label = results.names[cls_id]
                    conf = round(float(box.conf[0]), 2)
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    counts[label] = counts.get(label, 0) + 1
                    detections.append({"object": label, "confidence": conf, "bbox": [x1, y1, x2, y2]})
                annotated = results.plot()
            except Exception:
                pass

            # 2. Run local Ollama Vision (moondream / qwen2.5vl / llava) to identify the specific object being held or shown
            vision_description = ""
            try:
                import ollama
                installed = [m.get("model", "") for m in ollama.list().get("models", [])]
                vision_model = next(
                    (m for m in installed if any(k in m.lower() for k in ("qwen2.5vl", "qwen3-vl", "llava", "moondream", "qwen3-vl", "minicpm-v"))),
                    None,
                )
                if vision_model:
                    resp = ollama.chat(
                        model=vision_model,
                        messages=[{
                            "role": "user",
                            "content": "Identify the specific object being held up or shown in front of the camera (for example: wireless earbuds charging case, smartphone, bottle, keys, mouse, etc.). State the object name clearly in 1-2 short sentences.",
                            "images": [str(raw_output)],
                        }],
                    )
                    vision_description = str(resp.get("message", {}).get("content", "")).strip()
            except Exception as v_err:
                vision_description = f"Vision model unavailable: {v_err}"

            if vision_description:
                cv2.rectangle(annotated, (0, 0), (annotated.shape[1], 42), (15, 23, 42), -1)
                cv2.putText(
                    annotated,
                    vision_description[:90],
                    (10, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 180),
                    2,
                )

            output = directory / f"detected-{ts}.jpg"
            cv2.imwrite(str(output), annotated)
            if os.name == "nt":
                os.startfile(str(output))

            yolo_summary = ", ".join(f"{cnt} {name}" for name, cnt in counts.items()) if counts else "None"
            summary = vision_description or yolo_summary
            return {
                "path": str(output),
                "status": "analyzed",
                "identified_object": vision_description,
                "summary": summary,
                "yolo_detections": yolo_summary,
                "detections": detections,
            }
        finally:
            cap.release()
