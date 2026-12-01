"""Regenerate ``docs/assets/tui.svg`` from the real Textual application.

The screenshot is produced by Textual's own SVG exporter while the app runs in
a headless test harness. Nothing is hand-drawn, so the README image always
matches the layout users get from ``poseidon tui``.

Usage:
    uv run python scripts/capture_tui_screenshot.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from poseidon.tui import PoseidonApp

OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "assets" / "tui.svg"


async def capture() -> None:
    app = PoseidonApp()
    async with app.run_test(size=(120, 32)) as pilot:
        await pilot.pause()
        svg = app.export_screenshot()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(svg, encoding="utf-8")
    print(f"Wrote {OUTPUT} ({len(svg)} bytes)")


if __name__ == "__main__":
    asyncio.run(capture())
