"""core.browser_check 单测：浏览器二进制判据与当前解释器所装 Playwright 一致。"""

import json
from pathlib import Path

import pytest

from core import browser_check


def test_browser_check_reports_current_playwright_expectation():
    pw = pytest.importorskip("playwright")
    browsers_json = Path(pw.__file__).parent / "driver" / "package" / "browsers.json"
    expected = next(
        b["revision"]
        for b in json.loads(browsers_json.read_text(encoding="utf-8"))["browsers"]
        if b["name"] == "firefox"
    )
    exe = browser_check.firefox_executable()

    assert browser_check.expected_firefox_revision() == expected
    assert f"firefox-{expected}" in str(exe)

    result = browser_check.check_firefox_binary()
    assert result["ok"] == exe.is_file()
    assert result["expected_revision"] == expected
    assert "playwright install firefox" in result["install_hint"]
