"""Regenerate the TUI images used by the README.

The screenshot is produced by Textual's own SVG exporter while the app runs in
a headless test harness. Nothing is hand-drawn, so the README image always
matches the layout users get from ``poseidon tui``.

GitHub's SVG sanitizer strips the ``<style>`` block that carries the terminal
colors, so the README embeds ``tui.png``. The PNG is rasterized from the fresh
SVG with headless Chrome or Chromium.

Usage:
    uv run python scripts/capture_tui_screenshot.py
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from poseidon.tui import PoseidonApp

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "assets"
SVG_OUTPUT = ASSETS / "tui.svg"
PNG_OUTPUT = ASSETS / "tui.png"
WIDTH = 1482
HEIGHT = 831


async def export_svg() -> None:
    app = PoseidonApp()
    async with app.run_test(size=(120, 32)) as pilot:
        await pilot.pause()
        svg = app.export_screenshot()
    ASSETS.mkdir(parents=True, exist_ok=True)
    SVG_OUTPUT.write_text(svg, encoding="utf-8")
    print(f"Wrote {SVG_OUTPUT} ({len(svg)} bytes)")


def _find_browser() -> str | None:
    for name in ("google-chrome", "chromium", "chrome", "msedge"):
        executable = shutil.which(name)
        if executable:
            return executable

    candidates = [
        Path(os.environ.get("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path("/usr/bin/google-chrome"),
        Path("/usr/bin/chromium"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def rasterize() -> None:
    browser = _find_browser()
    if browser is None:
        print("Chrome/Chromium not found; keeping the existing tui.png.")
        return

    with tempfile.TemporaryDirectory() as profile:
        result = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--no-first-run",
                f"--user-data-dir={profile}",
                f"--window-size={WIDTH},{HEIGHT}",
                f"--screenshot={PNG_OUTPUT}",
                SVG_OUTPUT.as_uri(),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    if result.returncode != 0 or not PNG_OUTPUT.is_file():
        print(f"Could not rasterize the SVG: {result.stderr.strip()}")
        return
    print(f"Wrote {PNG_OUTPUT} ({PNG_OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    asyncio.run(export_svg())
    rasterize()
