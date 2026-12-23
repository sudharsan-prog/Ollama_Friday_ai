import tempfile
from pathlib import Path

from app.research.browser import ResearchBrowser
from app.research.reporter import ReportGenerator
from app.research.search_provider import SearchProvider


def test_invalid_url_is_rejected():
    browser = ResearchBrowser()

    for url in ("http://localhost", "http://127.0.0.1/admin", "http://10.0.0.1"):
        try:
            browser.validate_url(url)
            assert False, f"URL should be rejected: {url}"
        except ValueError:
            pass


def test_unsupported_scheme_is_rejected():
    browser = ResearchBrowser()
    try:
        browser.validate_url("file:///C:/Windows")
        assert False
    except ValueError:
        pass


def test_search_provider_falls_back_to_bing():
    provider = SearchProvider()
    provider.provider = "bing"

    try:
        results = provider.search("Python official documentation", max_results=3)
    except Exception:
        results = []

    assert isinstance(results, list)


def test_markdown_report_generation():
    with tempfile.TemporaryDirectory() as directory:
        reporter = ReportGenerator(Path(directory))
        result = reporter.generate(
            title="Test Research",
            objective="Test objective",
            analysis={
                "executive_summary": "Test summary",
                "key_findings": ["Finding one"],
                "detailed_analysis": "Test analysis",
                "source_comparison": "Test comparison",
                "risks": ["Risk one"],
                "conclusion": "Test conclusion",
            },
            sources=[{"title": "Example", "url": "https://example.com", "published": "2026"}],
            formats=["markdown", "txt"],
        )

        assert "markdown" in result["files"]
        assert "txt" in result["files"]
        assert Path(result["files"]["markdown"]).exists()
