from typing import Any, Dict

from app.core.agent_interface import AgentInterface, AgentResult


class DesktopAgent(AgentInterface):
    name = "desktop_control"
    description = "Approved Windows application and folder control"
    permission_required = True

    def __init__(self, friday, permissions):
        self.friday = friday
        self.permissions = permissions

    def validate_input(self, payload: Dict[str, Any]):
        action = payload.get("action")
        if action not in {
            "open_app",
            "open_folder",
            "open_url",
            "capture_camera",
            "analyze_camera",
            "scrape_jobs",
            "analyze_screen",
            "os_control",
            "query_vault",
        }:
            return "Unsupported desktop action."
        return None

    def execute(self, payload: Dict[str, Any]) -> AgentResult:
        error = self.validate_input(payload)
        if error:
            return AgentResult(False, self.name, "", error=error)

        action = payload["action"]
        action_payload = dict(payload)
        action_payload.pop("action", None)
        permission_error = self.permissions.validate_action(action, action_payload)
        if permission_error:
            return AgentResult(False, self.name, "", error=permission_error)

        if action in {
            "capture_screenshot",
            "capture_camera",
            "analyze_camera",
            "scrape_jobs",
            "analyze_screen",
            "os_control",
            "query_vault",
        }:
            try:
                from app.core.desktop_tools import DesktopAutomation
                from app.core.jarvis_suite import JarvisSuite

                dt = DesktopAutomation()
                suite = JarvisSuite()

                if action == "capture_screenshot":
                    executed = dt.screenshot(action_payload.get("path"))
                elif action == "capture_camera":
                    executed = dt.capture_camera(action_payload.get("path"))
                elif action == "analyze_camera":
                    executed = dt.analyze_camera(action_payload.get("path"))
                elif action == "scrape_jobs":
                    executed = suite.scrape_and_log_jobs(
                        action_payload.get("role", "Data Analyst"),
                        action_payload.get("location", "Coimbatore, Tamil Nadu, India"),
                        action_payload.get("site", "linkedin"),
                    )
                elif action == "analyze_screen":
                    executed = suite.analyze_screen(action_payload.get("prompt", ""))
                elif action == "os_control":
                    executed = suite.system_control(action_payload.get("command", ""))
                elif action == "query_vault":
                    executed = suite.query_vault(action_payload.get("question", ""))

                reply = ""
                if isinstance(executed, dict):
                    if action == "scrape_jobs":
                        jobs = executed.get("jobs", [])
                        logged = executed.get("logged_to_excel", 0)
                        if jobs:
                            lines = [
                                f"Found {len(jobs)} {executed.get('role', 'jobs')} in {executed.get('location', '')} (logged {logged} to Excel):"
                            ]
                            for idx, j in enumerate(jobs[:6], 1):
                                lines.append(f"{idx}. {j.get('title')} — {j.get('company')} ({j.get('url')})")
                            reply = "\n".join(lines)
                        else:
                            reply = f"Searched {executed.get('site', 'LinkedIn')} for {executed.get('role')} in {executed.get('location')}: {executed.get('search_url')}"
                    elif action == "analyze_screen":
                        reply = executed.get("analysis", "Screen analyzed.")
                    elif action == "analyze_camera":
                        reply = executed.get("summary") or executed.get("identified_object") or "Camera analyzed."
                    elif action == "os_control":
                        reply = executed.get("message", "Done.")
                    elif action == "query_vault":
                        reply = executed.get("context") or executed.get("message", "Vault checked.")
                    else:
                        reply = str(executed.get("status") or executed)
                else:
                    reply = str(executed)

                return AgentResult(True, self.name, reply, {"executed": executed, "reply": reply, "spoken": reply})
            except Exception as err:
                return AgentResult(False, self.name, "", error=str(err))

        result = self.permissions.request_action(
            action,
            action_payload,
            payload.get("reason", "Requested through FRIDAY desktop control."),
        )
        if not result.get("success"):
            return AgentResult(False, self.name, "", error=result.get("error"))

        pending = result["pending"]
        return AgentResult(
            True,
            self.name,
            "Approval required before this action is executed.",
            {
                "pending_action_id": pending["id"],
                "requires_approval": True,
                "action": action,
                "payload": action_payload,
            },
        )
