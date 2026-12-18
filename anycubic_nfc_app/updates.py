"""
App version and check for a newer release on GitHub.
The version file is written by the build (AnycubicNFCApp.spec) from the GitHub Actions run number.
"""
import json
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

VERSION_FILE = Path(__file__).with_name("version.json")


def current() -> dict[str, Any]:
    try:
        data = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
        return {"version": str(data.get("version", "dev")), "repo": data.get("repo") or None,
                "build": int(data.get("build", 0) or 0)}
    except Exception:
        return {"version": "dev", "repo": None, "build": 0}


def check() -> Optional[dict[str, Any]]:
    """
    Ask GitHub for the latest release. Returns info about a newer version or None.
    """
    info = current()
    if not info["repo"] or not info["build"]:
        return None  # Development version: nothing to compare
    req = urllib.request.Request(f"https://api.github.com/repos/{info['repo']}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "AnycubicNFCApp"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        release = json.loads(resp.read().decode("utf-8"))
    m = re.search(r"(\d+)$", release.get("tag_name", ""))
    latest = int(m.group(1)) if m else 0
    if latest > info["build"]:
        return {"version": release.get("name") or release.get("tag_name"), "url": release.get("html_url")}
    return None


def start_checker(on_update: Callable[[dict[str, Any]], None]) -> None:
    """
    Check shortly after start and then twice a day
    """
    def loop():
        time.sleep(5)
        while True:
            try:
                result = check()
                if result:
                    on_update(result)
            except Exception as e:
                print(f"[Info] Update check failed: {e}")
            time.sleep(12 * 3600)
    threading.Thread(target=loop, name="update-check", daemon=True).start()
