"""Safe Playwright browser for public research pages."""

import ipaddress
import socket
import urllib.parse
from pathlib import Path
from typing import Dict, List

from bs4 import BeautifulSoup


class ResearchBrowser:
    def __init__(self, screenshot_dir: Path = None):
        base = Path(__file__).resolve().parents[2]
        self.screenshot_dir = screenshot_dir or (base / "data" / "research" / "screenshots")
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def validate_url(url: str) -> str:
        url = str(url or "").strip()
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("Only public HTTP/HTTPS URLs are allowed.")
        hostname = (parsed.hostname or "").lower()
        if not hostname:
            raise ValueError("Invalid URL hostname.")
        if hostname in {"localhost", "127.0.0.1", "::1"} or hostname.endswith(".localhost"):
            raise ValueError("Localhost URLs are not allowed.")

        try:
            addresses = socket.getaddrinfo(hostname, None)
        except socket.gaierror as error:
            raise ValueError(f"URL hostname could not be resolved: {error}")

        for address in addresses:
            ip = ipaddress.ip_address(address[4][0].split("%", 1)[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                raise ValueError("Private, reserved, or internal network URLs are not allowed.")
        return url

    def extract(self, url: str, screenshot: bool = False) -> Dict:
        url = self.validate_url(url)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError("Playwright is not installed.")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(user_agent="Mozilla/5.0 FridayResearch/1.0")

            def guard_request(route):
                try:
                    self.validate_url(route.request.url)
                    route.continue_()
                except Exception:
                    route.abort("blockedbyclient")

            context.route("**/*", guard_request)
            page = context.new_page()
            try:
                response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
                final_url = self.validate_url(page.url)
                page.wait_for_timeout(1500)
                title = page.title() or ""
                html = page.content()
                soup = BeautifulSoup(html, "html.parser")

                for tag in soup(["script", "style", "noscript", "svg"]):
                    tag.decompose()
                text = " ".join(soup.stripped_strings)
                text = " ".join(text.split())

                lower_text = text.lower()
                captcha = any(marker in lower_text for marker in ("captcha", "verify you are human", "unusual traffic", "access denied"))

                published = ""
                meta = soup.find("meta", attrs={"property": "article:published_time"}) or soup.find("meta", attrs={"name": "date"})
                if meta:
                    published = str(meta.get("content", "")).strip()

                screenshot_path = ""
                if screenshot:
                    safe_name = "page-" + str(abs(hash(url))) + ".png"
                    screenshot_path = str(self.screenshot_dir / safe_name)
                    page.screenshot(path=screenshot_path, full_page=True)

                status = response.status if response else None
                extracted_items = self.extract_links_and_prices(html, final_url)
                return {
                    "url": final_url,
                    "items": extracted_items,
                    "title": title,
                    "status": status,
                    "text": text[:12000],
                    "published": published,
                    "captcha_detected": captcha,
                    "screenshot": screenshot_path,
                    "success": True,
                }
            finally:
                context.close()
                browser.close()

    def extract_multiple(self, urls: List[str], screenshot: bool = False, max_pages: int = 5) -> List[Dict]:
        extracted = []
        for url in urls[:max_pages]:
            try:
                extracted.append(self.extract(url, screenshot=screenshot))
            except Exception as error:
                extracted.append({"url": url, "success": False, "error": str(error), "text": "", "title": "", "screenshot": ""})
        return extracted


    @staticmethod
    def extract_links_and_prices(html: str, base_url: str) -> List[Dict]:
        soup = BeautifulSoup(html, "html.parser")
        items = []
        seen = set()
        for a in soup.find_all("a", href=True):
            href = urllib.parse.urljoin(base_url, a["href"].strip())
            if not href.startswith(("http://", "https://")) or href in seen:
                continue
            title = " ".join(a.get_text(" ", strip=True).split())
            if len(title) < 8 or len(title) > 160:
                continue
            parent_text = " ".join(a.parent.get_text(" ", strip=True).split()) if a.parent else title
            grandparent_text = " ".join(a.parent.parent.get_text(" ", strip=True).split()) if (a.parent and a.parent.parent) else parent_text
            price_match = __import__("re").search(r"(?:?|Rs\.?|\$|?|?)\s?[0-9][0-9,]*(?:\.[0-9]{1,2})?", grandparent_text)
            price_str = price_match.group(0) if price_match else ""
            price_val = None
            if price_str:
                digits = __import__("re").sub(r"[^0-9.]", "", price_str)
                try:
                    price_val = float(digits)
                except ValueError:
                    price_val = None
            if any(k in href.lower() for k in ("/dp/", "/gp/", "/p/", "itm", "product", "amazon.in", "flipkart.com")) or price_str:
                seen.add(href)
                items.append({
                    "title": title,
                    "url": href,
                    "price": price_str,
                    "price_value": price_val,
                })
        items.sort(key=lambda x: (x["price_value"] is None, x["price_value"] or 0.0))
        return items[:25]
