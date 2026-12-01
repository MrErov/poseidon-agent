"""Generate the GitHub social preview card for Poseidon Agent.

The card is 1280x640 (GitHub's recommended size) and is built from the project
logo plus the same value proposition used in the README. It is not a mockup of
the product: for real terminal output see ``docs/assets/tui.png``.

Usage:
    python scripts/build_social_preview.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 640
OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "assets" / "social-preview.png"
LOGO = Path(__file__).resolve().parents[1] / "docs" / "assets" / "logo.png"

BG_TOP = (5, 16, 28)
BG_BOTTOM = (8, 30, 48)
GOLD = (224, 179, 84)
WHITE = (242, 245, 248)
MUTED = (154, 172, 190)
CHIP_BG = (16, 42, 62)
CHIP_BORDER = (44, 78, 102)

FONT_CANDIDATES = {
    "bold": ["georgiab.ttf", "DejaVuSerif-Bold.ttf", "timesbd.ttf"],
    "regular": ["segoeui.ttf", "DejaVuSans.ttf", "arial.ttf"],
    "semibold": ["seguisb.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf"],
}
FONT_DIRS = [
    Path("C:/Windows/Fonts"),
    Path("/System/Library/Fonts"),
    Path("/usr/share/fonts/truetype/dejavu"),
]


def load_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for directory in FONT_DIRS:
        for name in FONT_CANDIDATES[kind]:
            path = directory / name
            if path.is_file():
                return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def vertical_gradient(size: tuple[int, int]) -> Image.Image:
    image = Image.new("RGB", size, BG_TOP)
    draw = ImageDraw.Draw(image)
    for y in range(size[1]):
        t = y / max(size[1] - 1, 1)
        color = tuple(round(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM, strict=False))
        draw.line([(0, y), (size[0], y)], fill=color)
    return image


def draw_tracked(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font,
    fill,
    tracking: int,
) -> int:
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill)
        x += draw.textlength(char, font=font) + tracking
    return x


def wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def main() -> None:
    image = vertical_gradient((W, H)).convert("RGBA")
    draw = ImageDraw.Draw(image)

    # Logo, composited over the card so the transparent square disappears.
    logo = Image.open(LOGO).convert("RGBA").resize((360, 360), Image.LANCZOS)
    image.alpha_composite(logo, (70, 140))

    left = 500
    width = W - left - 80

    kicker_font = load_font("semibold", 22)
    draw_tracked(draw, (left, 128), "POSEIDON AGENT", kicker_font, GOLD, 6)

    title_font = load_font("bold", 58)
    draw.text((left, 166), "Auditable AI agents.", font=title_font, fill=WHITE)
    draw.text((left, 232), "Gated by design.", font=title_font, fill=GOLD)

    body_font = load_font("regular", 26)
    body = (
        "Run Claude Code, Codex or OpenCode inside a gated 6-phase workflow: "
        "strict TDD, deterministic gates and drift control."
    )
    y = 330
    for line in wrap(draw, body, body_font, width):
        draw.text((left, y), line, font=body_font, fill=MUTED)
        y += 36

    chip_font = load_font("semibold", 19)
    chips = ["Deterministic gates", "Strict TDD", "Drift control"]
    x = left
    chip_y = y + 18
    for label in chips:
        chip_width = int(draw.textlength(label, font=chip_font)) + 36
        draw.rounded_rectangle(
            (x, chip_y, x + chip_width, chip_y + 42),
            radius=21,
            fill=CHIP_BG,
            outline=CHIP_BORDER,
            width=1,
        )
        draw.text((x + 18, chip_y + 9), label, font=chip_font, fill=WHITE)
        x += chip_width + 12

    footer_font = load_font("regular", 20)
    footer = "MIT  ·  Python 3.10+  ·  Windows / Linux / macOS"
    draw.text((left, 548), footer, font=footer_font, fill=MUTED)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(OUTPUT, format="PNG", optimize=True)
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
