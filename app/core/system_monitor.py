import os
import platform
import shutil
import socket
import subprocess

class SystemMonitor:
    def get(self):
        result = {
            "cpu_percent": None,
            "ram_percent": None,
            "ram_used_gb": None,
            "ram_total_gb": None,
            "disk_percent": None,
            "disk_used_gb": None,
            "disk_total_gb": None,
            "gpu": None,
            "internet": False,
            "platform": platform.platform(),
            "hostname": socket.gethostname(),
        }

        # CPU, RAM and disk monitoring
        try:
            import psutil

            cpu = psutil.cpu_percent(interval=0.1)
            memory = psutil.virtual_memory()

            # Monitor the drive containing this file
            drive = os.path.abspath(os.sep)
            disk = psutil.disk_usage(drive)

            result.update({
                "cpu_percent": round(cpu, 1),
                "ram_percent": round(memory.percent, 1),
                "ram_used_gb": round(memory.used / (1024 ** 3), 2),
                "ram_total_gb": round(memory.total / (1024 ** 3), 2),
                "disk_percent": round(disk.percent, 1),
                "disk_used_gb": round(disk.used / (1024 ** 3), 2),
                "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            })

        except Exception as error:
            print(f"[FRIDAY SYSTEM MONITOR ERROR] {error}")

        # Internet connectivity
        try:
            with socket.create_connection(
                ("1.1.1.1", 53),
                timeout=2
            ):
                result["internet"] = True

        except OSError:
            result["internet"] = False

        # NVIDIA GPU monitoring
        try:
            nvidia_smi = shutil.which("nvidia-smi")

            if nvidia_smi:
                output = subprocess.check_output(
                    [
                        nvidia_smi,
                        "--query-gpu=name,memory.used,memory.total,utilization.gpu",
                        "--format=csv,noheader,nounits"
                    ],
                    text=True,
                    timeout=3
                )

                values = [
                    line.strip()
                    for line in output.splitlines()
                    if line.strip()
                ]

                if values:
                    parts = [
                        part.strip()
                        for part in values[0].split(",")
                    ]

                    if len(parts) == 4:
                        result["gpu"] = {
                            "name": parts[0],
                            "memory_used_mb": float(parts[1]),
                            "memory_total_mb": float(parts[2]),
                            "utilization_percent": float(parts[3])
                        }

        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            IndexError
        ) as error:
            print(f"[FRIDAY GPU MONITOR ERROR] {error}")

        return result


# Run directly to test the monitor
if __name__ == "__main__":
    import json

    monitor = SystemMonitor()
    status = monitor.get()

    print(json.dumps(status, indent=4))