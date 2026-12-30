"""Playwright 浏览器二进制检测（供 start.bat 与 /api/doctor 共用）。

判据来自当前解释器所装 playwright 的 browsers.json，避免解释器版本分裂时
误判浏览器是否就绪。只做本地路径检查，不启动浏览器、不触发网络请求。
"""

import json
import os
import sys
from pathlib import Path
from typing import Dict


def _browsers_json() -> Path:
    import playwright

    return Path(playwright.__file__).parent / "driver" / "package" / "browsers.json"


def expected_firefox_revision() -> str:
    """返回当前解释器期望的 Playwright Firefox revision。"""
    data = json.loads(_browsers_json().read_text(encoding="utf-8"))
    for item in data.get("browsers", []):
        if item.get("name") == "firefox":
            return str(item["revision"])
    raise ValueError("browsers.json 中未找到 firefox 条目")


def firefox_executable() -> Path:
    """返回当前解释器期望的 Firefox 可执行文件绝对路径。"""
    rev = expected_firefox_revision()
    env_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_path == "0":
        root = _browsers_json().parent / "browsers"
    elif env_path:
        root = Path(env_path)
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ms-playwright"
    else:
        root = Path.home() / ".cache" / "ms-playwright"
    return root / f"firefox-{rev}" / "firefox" / ("firefox.exe" if sys.platform == "win32" else "firefox")


def check_firefox_binary() -> Dict[str, object]:
    """检查 Playwright 管理的 Firefox 是否已安装。"""
    try:
        rev = expected_firefox_revision()
        exe = firefox_executable()
    except Exception as exc:
        return {
            "ok": False,
            "detail": f"无法读取 Playwright 浏览器清单: {exc}",
            "expected_revision": "",
            "install_hint": "python -m playwright install firefox",
        }

    exists = exe.is_file()
    return {
        "ok": exists,
        "detail": f"已安装 (firefox-{rev})" if exists else f"缺失 (期望 firefox-{rev}: {exe})",
        "expected_revision": rev,
        "install_hint": "python -m playwright install firefox",
    }
