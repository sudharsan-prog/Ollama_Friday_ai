import ast
import html
import operator
import os
import re
import subprocess
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime

from app.system_control import SystemController


class SafeCalculator:
    """Safe mathematical calculator."""

    OPERATORS = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
        ast.Mod: operator.mod,
        ast.USub: operator.neg,
        ast.UAdd: operator.pos,
    }

    def calculate(self, expression: str):

        expression = expression.strip()

        if len(expression) > 100:
            raise ValueError("Expression is too long.")

        tree = ast.parse(
            expression,
            mode="eval"
        )

        return self._evaluate(tree.body)

    def _evaluate(self, node):

        if isinstance(node, ast.Constant):

            if isinstance(node.value, (int, float)):

                if abs(node.value) > 10**12:
                    raise ValueError(
                        "Number is too large."
                    )

                return node.value

            raise ValueError(
                "Only numbers are allowed."
            )

        if isinstance(node, ast.BinOp):

            operation = self.OPERATORS.get(
                type(node.op)
            )

            if operation is None:
                raise ValueError(
                    "Operator is not allowed."
                )

            left = self._evaluate(node.left)
            right = self._evaluate(node.right)

            return operation(left, right)

        if isinstance(node, ast.UnaryOp):

            operation = self.OPERATORS.get(
                type(node.op)
            )

            if operation is None:
                raise ValueError(
                    "Operator is not allowed."
                )

            return operation(
                self._evaluate(node.operand)
            )

        raise ValueError(
            "Invalid mathematical expression."
        )


class TimeTool:

    def get_time(self):

        return datetime.now().strftime(
            "%I:%M:%S %p"
        )

    def get_date(self):

        return datetime.now().strftime(
            "%d %B %Y"
        )


class BrowserTool:
    """Open the default browser and return concise search results."""

    def search(self, query: str, open_browser: bool = True, max_results: int = 5):
        query = query.strip()
        if not query:
            raise ValueError("Search query is empty.")
        if len(query) > 300:
            raise ValueError("Search query is too long.")

        search_url = "https://www.bing.com/search?q=" + urllib.parse.quote_plus(query)
        rss_url = "https://www.bing.com/search?format=rss&q=" + urllib.parse.quote_plus(query)
        results = []

        try:
            import xml.etree.ElementTree as ET

            request = urllib.request.Request(
                rss_url,
                headers={"User-Agent": "Mozilla/5.0 JARVIS/1.0"},
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                root = ET.fromstring(response.read())

            for item in root.findall("./channel/item"):
                title = (item.findtext("title") or "").strip()
                snippet = (item.findtext("description") or "").strip()
                link = (item.findtext("link") or "").strip()
                snippet = html.unescape(re.sub(r"<[^>]+>", "", snippet)).strip()
                if title:
                    results.append({"title": title, "snippet": snippet, "url": link})
                if len(results) >= max_results:
                    break
        except Exception:
            results = []

        if open_browser:
            self.open_url(search_url)

        return results

    def open_url(self, url: str):
        url = url.strip()
        if not re.match(r"^https?://", url, flags=re.IGNORECASE):
            raise ValueError("Only http:// or https:// URLs are allowed.")

        chrome_paths = (
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        )
        for chrome_path in chrome_paths:
            if os.path.isfile(chrome_path):
                subprocess.Popen([chrome_path, url], shell=False)
                return

        webbrowser.open(url)


class ToolRegistry:
    """
    Central registry for JARVIS tools.

    Only tools registered here can be executed.
    """

    def __init__(self):

        self.calculator = SafeCalculator()
        self.time = TimeTool()
        self.browser = BrowserTool()
        self.system_controller = SystemController()

        self.tools = {
            "calculator": self.calculator,
            "time": self.time,
            "browser": self.browser,
            "system_controller": self.system_controller,
        }

    def list_tools(self):

        return list(
            self.tools.keys()
        )

    def calculate(self, expression):

        return self.calculator.calculate(
            expression
        )

    def current_time(self):

        return self.time.get_time()

    def current_date(self):

        return self.time.get_date()

    def browser_search(self, query: str):
        return self.browser.search(query)

    def open_url(self, url: str):
        return self.browser.open_url(url)

    def open_chrome(self, url: str):
        url = url.strip()
        if not re.match(r"^https?://", url, flags=re.IGNORECASE):
            raise ValueError("Only http:// or https:// URLs are allowed.")

        chrome_paths = (
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        )
        for chrome_path in chrome_paths:
            if os.path.isfile(chrome_path):
                subprocess.Popen([chrome_path, url], shell=False)
                return

        webbrowser.open(url)

    def open_app(self, name: str, argument: str = ""):
        return self.system_controller.open_app(name, argument)

    def open_folder(self, path: str):
        return self.system_controller.open_folder(path)