"""Generate the trilingual SVG feature diagrams used by the READMEs.

Outputs one diagram per locale under:
    docs/assets/diagrams/<name>.svg
    docs/assets/diagrams/es/<name>.svg
    docs/assets/diagrams/pt/<name>.svg

The SVGs use only presentation attributes (no ``<style>`` blocks) so GitHub's
SVG sanitizer keeps their colors and typography.

Usage:
    python scripts/build_feature_diagrams.py
"""

from __future__ import annotations

import html
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "assets" / "diagrams"
LOCALES = ("en", "es", "pt")
WIDTH = 1200

SANS = (
    "ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, "
    "Helvetica, Arial, sans-serif"
)
SERIF = "Georgia, 'Times New Roman', 'DejaVu Serif', serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

BG_TOP = "#05101C"
BG_BOTTOM = "#0A2137"
CARD = "#0D2539"
CARD_ALT = "#0B1F31"
CARD_DEEP = "#081A2B"
BORDER = "#23445E"
BORDER_STRONG = "#36617F"
GOLD = "#E0B354"
GOLD_SOFT = "#F2D391"
CREAM = "#F2F5F8"
MUTED = "#9FB3C8"
DIM = "#748DA4"
TEAL = "#67C7D4"
GREEN = "#7ED6A0"
RED = "#F08A7E"
CHIP_BG = "#102A3E"
CHIP_BORDER = "#2C4E66"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def n(value: float) -> str:
    rendered = f"{value:.2f}".rstrip("0").rstrip(".")
    return rendered if rendered not in ("", "-0") else "0"


def text_width(
    value: str,
    size: float,
    *,
    weight: int = 500,
    mono: bool = False,
    spacing: float = 0.0,
) -> float:
    """Conservative width estimate used to size pills without a font engine."""
    if mono:
        return len(value) * size * 0.60 + max(len(value) - 1, 0) * spacing
    total = 0.0
    for char in value:
        if char == " ":
            factor = 0.30
        elif char in "ilI.,:;'|!·":
            factor = 0.36
        elif char in "mwMW@":
            factor = 0.86
        elif char.isupper() or char.isdigit():
            factor = 0.68
        else:
            factor = 0.55
        total += factor * size + spacing
    return total - spacing if value else 0.0


def text(
    x: float,
    y: float,
    value: object,
    *,
    size: float = 14,
    fill: str = CREAM,
    weight: int = 400,
    anchor: str = "start",
    family: str = SANS,
    spacing: float | None = None,
    opacity: float | None = None,
) -> str:
    attrs = [
        f'x="{n(x)}"',
        f'y="{n(y)}"',
        f'font-size="{n(size)}"',
        f'fill="{fill}"',
        f'font-weight="{weight}"',
    ]
    if anchor != "start":
        attrs.append(f'text-anchor="{anchor}"')
    if family != SANS:
        attrs.append(f'font-family="{esc(family)}"')
    if spacing is not None:
        attrs.append(f'letter-spacing="{n(spacing)}"')
    if opacity is not None:
        attrs.append(f'opacity="{n(opacity)}"')
    return f"<text {' '.join(attrs)}>{esc(value)}</text>"


def rich_text(
    x: float,
    y: float,
    runs: list[tuple[str, str]],
    *,
    size: float = 14,
    weight: int = 400,
    anchor: str = "start",
    family: str = SANS,
    preserve: bool = False,
) -> str:
    attrs = [
        f'x="{n(x)}"',
        f'y="{n(y)}"',
        f'font-size="{n(size)}"',
        f'font-weight="{weight}"',
    ]
    if anchor != "start":
        attrs.append(f'text-anchor="{anchor}"')
    if family != SANS:
        attrs.append(f'font-family="{esc(family)}"')
    if preserve:
        attrs.append('xml:space="preserve"')
    spans = "".join(f'<tspan fill="{fill}">{esc(value)}</tspan>' for value, fill in runs)
    return f"<text {' '.join(attrs)}>{spans}</text>"


def rect(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: str = CARD,
    stroke: str | None = None,
    sw: float = 1.2,
    rx: float = 16,
    opacity: float | None = None,
) -> str:
    attrs = [
        f'x="{n(x)}"',
        f'y="{n(y)}"',
        f'width="{n(w)}"',
        f'height="{n(h)}"',
        f'rx="{n(rx)}"',
        f'fill="{fill}"',
    ]
    if stroke is not None:
        attrs.extend([f'stroke="{stroke}"', f'stroke-width="{n(sw)}"'])
    if opacity is not None:
        attrs.append(f'opacity="{n(opacity)}"')
    return f"<rect {' '.join(attrs)}/>"


def circle(
    cx: float,
    cy: float,
    r: float,
    *,
    fill: str = "none",
    stroke: str | None = None,
    sw: float = 1.5,
    opacity: float | None = None,
    stroke_opacity: float | None = None,
) -> str:
    attrs = [f'cx="{n(cx)}"', f'cy="{n(cy)}"', f'r="{n(r)}"', f'fill="{fill}"']
    if stroke is not None:
        attrs.extend([f'stroke="{stroke}"', f'stroke-width="{n(sw)}"'])
    if opacity is not None:
        attrs.append(f'opacity="{n(opacity)}"')
    if stroke_opacity is not None:
        attrs.append(f'stroke-opacity="{n(stroke_opacity)}"')
    return f"<circle {' '.join(attrs)}/>"


def card(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: str = CARD,
    stroke: str = BORDER,
    sw: float = 1.3,
    rx: float = 18,
    accent: str | None = None,
    accent_width: float = 4,
) -> list[str]:
    parts = [rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw, rx=rx)]
    if accent is not None:
        parts.append(
            rect(
                x + 1.5,
                y + 16,
                accent_width,
                h - 32,
                fill=accent,
                rx=accent_width / 2,
                opacity=0.9,
            )
        )
    return parts


def chip_metrics(
    label: str,
    *,
    size: float = 10.5,
    mono: bool = True,
    weight: int = 600,
    pad_x: float = 10,
    spacing: float = 0.0,
    min_w: float | None = None,
) -> float:
    width = text_width(label, size, weight=weight, mono=mono, spacing=spacing) + 2 * pad_x
    return max(width, min_w or 0)


def chip(
    x: float,
    y: float,
    label: str,
    *,
    size: float = 10.5,
    mono: bool = True,
    fg: str = GOLD_SOFT,
    bg: str = CHIP_BG,
    border: str = CHIP_BORDER,
    h: float = 24,
    pad_x: float = 10,
    weight: int = 600,
    rx: float = 7,
    spacing: float = 0.0,
    min_w: float | None = None,
    w: float | None = None,
    anchor: str = "start",
) -> str:
    width = w or chip_metrics(
        label,
        size=size,
        mono=mono,
        weight=weight,
        pad_x=pad_x,
        spacing=spacing,
        min_w=min_w,
    )
    if anchor == "end":
        x -= width
    baseline = y + h / 2 + size * 0.34
    return "\n".join(
        [
            rect(x, y, width, h, fill=bg, stroke=border, sw=1, rx=rx),
            text(
                x + width / 2,
                baseline,
                label,
                size=size,
                fill=fg,
                weight=weight,
                anchor="middle",
                family=MONO if mono else SANS,
                spacing=spacing if spacing else None,
            ),
        ]
    )


def arrow(
    points: list[tuple[float, float]],
    *,
    color: str = BORDER_STRONG,
    width: float = 2.0,
    head: float = 8.0,
    dashed: bool = False,
) -> str:
    start, end = points[-2], points[-1]
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    bx, by = end[0] - ux * head, end[1] - uy * head
    tip = f"{n(end[0])},{n(end[1])}"
    left = f"{n(bx + px * head * 0.52)},{n(by + py * head * 0.52)}"
    right = f"{n(bx - px * head * 0.52)},{n(by - py * head * 0.52)}"
    path = "M " + " L ".join(f"{n(x)} {n(y)}" for x, y in points)
    dash = ' stroke-dasharray="5 6"' if dashed else ""
    return "\n".join(
        [
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{n(width)}" '
            f'stroke-linecap="round" stroke-linejoin="round"{dash}/>',
            f'<polygon points="{tip} {left} {right}" fill="{color}"/>',
        ]
    )


def plain_line(
    points: list[tuple[float, float]],
    *,
    color: str = BORDER_STRONG,
    width: float = 1.8,
) -> str:
    path = "M " + " L ".join(f"{n(x)} {n(y)}" for x, y in points)
    return (
        f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{n(width)}" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def icon_disc(cx: float, cy: float, kind: str, *, color: str = GOLD, r: float = 16) -> str:
    scale = r / 16
    glyphs = {
        "lock": (
            '<rect x="-7" y="-2" width="14" height="11" rx="2.5"/>'
            '<path d="M-4.5 -2v-3a4.5 4.5 0 0 1 9 0v3"/>'
            f'<circle cx="0" cy="3.5" r="1.4" fill="{color}" stroke="none"/>'
        ),
        "snow": (
            '<path d="M0 -8.5V8.5M-7.4 -4.2L7.4 4.2M7.4 -4.2L-7.4 4.2"/>'
            '<path d="M-2.4 -6.4L0 -4.2L2.4 -6.4M-2.4 6.4L0 4.2L2.4 6.4"/>'
        ),
        "layers": (
            '<path d="M0 -8L8 -4L0 0L-8 -4Z"/>'
            '<path d="M-8 0.5L0 4.5L8 0.5"/>'
            '<path d="M-8 5L0 9L8 5"/>'
        ),
        "bolt": f'<path d="M1 -9L-5 1H0L-1 9L5 -1H0Z" fill="{color}" stroke="none"/>',
        "shield": (
            '<path d="M0 -8L7 -5V0C7 4.5 3.5 7 0 8.5C-3.5 7 -7 4.5 -7 0V-5Z"/>'
            '<path d="M-2.8 0.2L-0.7 2.4L3.2 -2"/>'
        ),
        "file": (
            '<path d="M-5 -8H2L6 -4V8H-5Z"/>'
            '<path d="M2 -8V-4H6"/>'
            '<path d="M-2 1H3M-2 4H3"/>'
        ),
        "trace": (
            '<path d="M-7 5H-3V-4H3V-6H7"/>'
            f'<circle cx="-7" cy="5" r="1.7" fill="{color}" stroke="none"/>'
            f'<circle cx="7" cy="-6" r="1.7" fill="{color}" stroke="none"/>'
        ),
        "bars": '<path d="M-6 6V1M0 6V-5M6 6V-2" stroke-width="2.6"/>',
        "bell": (
            '<path d="M-6 4H6L4.5 1.5V-2A4.5 4.5 0 0 0-4.5 -2V1.5Z"/>'
            '<path d="M-2 6.5a2 2 0 0 0 4 0"/>'
        ),
    }
    return "\n".join(
        [
            circle(cx, cy, r, fill=CHIP_BG, stroke=color, sw=1.3, stroke_opacity=0.55),
            f'<g transform="translate({n(cx)} {n(cy)}) scale({n(scale)})" fill="none" '
            f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
            f'stroke-linejoin="round">{glyphs[kind]}</g>',
        ]
    )


def background(diagram_id: str, height: int) -> list[str]:
    return [
        "<defs>",
        f'<linearGradient id="{diagram_id}-bg" x1="0" y1="0" x2="0" y2="1">',
        f'<stop offset="0%" stop-color="{BG_TOP}"/>',
        f'<stop offset="100%" stop-color="{BG_BOTTOM}"/>',
        "</linearGradient>",
        f'<radialGradient id="{diagram_id}-glow-a" cx="12%" cy="0%" r="72%">',
        '<stop offset="0%" stop-color="#2E6E92" stop-opacity="0.30"/>',
        '<stop offset="100%" stop-color="#2E6E92" stop-opacity="0"/>',
        "</radialGradient>",
        f'<radialGradient id="{diagram_id}-glow-b" cx="100%" cy="100%" r="58%">',
        f'<stop offset="0%" stop-color="{GOLD}" stop-opacity="0.10"/>',
        f'<stop offset="100%" stop-color="{GOLD}" stop-opacity="0"/>',
        "</radialGradient>",
        f'<pattern id="{diagram_id}-grid" width="40" height="40" patternUnits="userSpaceOnUse">',
        '<path d="M40 0H0V40" fill="none" stroke="#9FB3C8" stroke-opacity="0.045" '
        'stroke-width="1"/>',
        "</pattern>",
        f'<clipPath id="{diagram_id}-clip"><rect width="{WIDTH}" height="{height}" rx="26"/>',
        "</clipPath>",
        "</defs>",
        f'<g clip-path="url(#{diagram_id}-clip)">',
        f'<rect width="{WIDTH}" height="{height}" fill="url(#{diagram_id}-bg)"/>',
        f'<rect width="{WIDTH}" height="{height}" fill="url(#{diagram_id}-grid)"/>',
        f'<rect width="{WIDTH}" height="{height}" fill="url(#{diagram_id}-glow-a)"/>',
        f'<rect width="{WIDTH}" height="{height}" fill="url(#{diagram_id}-glow-b)"/>',
        "</g>",
        f'<rect x="0.75" y="0.75" width="{n(WIDTH - 1.5)}" height="{n(height - 1.5)}" '
        'rx="25.25" fill="none" stroke="#1C3A52" stroke-width="1.5"/>',
    ]


def brand_mark(cx: float = 78, cy: float = 52) -> list[str]:
    return [
        circle(cx, cy, 14, fill=CHIP_BG, stroke=GOLD, sw=1.3, stroke_opacity=0.6),
        f'<g transform="translate({n(cx)} {n(cy)}) scale(0.82)" fill="none" stroke="{GOLD}" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M0 -7V8"/>'
        '<path d="M-6 -8V-2C-6 2 -3 4 0 4C3 4 6 2 6 -2V-8"/>'
        '<path d="M0 -10V8"/>'
        "</g>",
    ]


def header(
    kicker: str,
    title_lead: str,
    title_accent: str,
    subtitle: str,
) -> list[str]:
    return [
        *brand_mark(),
        text(102, 57, kicker, size=12, fill=GOLD, weight=700, spacing=2.1, opacity=0.95),
        rich_text(
            64,
            104,
            [(title_lead, CREAM), (title_accent, GOLD)],
            size=37,
            weight=700,
            family=SERIF,
            preserve=True,
        ),
        text(64, 136, subtitle, size=15.3, fill=MUTED),
    ]


def svg_document(
    diagram_id: str,
    height: int,
    title: str,
    desc: str,
    body: list[str],
) -> str:
    title_id = f"{diagram_id}-title"
    desc_id = f"{diagram_id}-desc"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
        f'width="{WIDTH}" height="{height}" role="img" '
        f'aria-labelledby="{title_id} {desc_id}">',
        f'<title id="{title_id}">{esc(title)}</title>',
        f'<desc id="{desc_id}">{esc(desc)}</desc>',
        *background(diagram_id, height),
        *body,
        "</svg>",
        "",
    ]
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# 01 · Phase gate
# ---------------------------------------------------------------------------

PHASE_GATE = {
    "en": {
        "kicker": "01 · THE 6-PHASE GATE",
        "title": ("Six phases, ", "one hard gate."),
        "subtitle": "Phase 2 cannot call a model until the spec is audited or approved.",
        "phases": [
            ("0", ["Context"], "Bootstrap", "--phase 0"),
            ("1a", ["Spec"], "Write the spec", "--phase 1a"),
            ("1b", ["Goldfish", "Audit"], "Isolated review", "--phase 1b"),
            ("2", ["Strict TDD"], "Red → green", "--phase 2"),
            ("3", ["ODD Vertical", "Slice"], "One slice", "--phase 3"),
            ("4", ["Drift Control"], "Detect drift", "--phase 4"),
        ],
        "gate_title": "Phase 2 gate",
        "gate_subtitle": ["Before any inference call"],
        "gate_artifact": "specs/<name>.audit.<N>.md",
        "allowed_label": "ALLOWED SPEC STATUS",
        "allowed": ["audited", "approved"],
        "allowed_result": "Phase 2 starts",
        "blocked_label": "BLOCKED",
        "blocked": ["draft", "any other status"],
        "blocked_result": "Phase 2 never starts",
        "footnote": "Verdicts come from audit frontmatter — free text is ignored.",
        "doc_title": "Six phases, one hard gate",
        "doc_desc": (
            "Pipeline of the six Keel Nav phases: 0 Context, 1a Spec, 1b Goldfish Audit, "
            "2 Strict TDD, 3 ODD Vertical Slice and 4 Drift Control. A highlighted gate "
            "blocks Phase 2 until the spec status is audited or approved; verdicts come "
            "from audit frontmatter, never free text."
        ),
    },
    "es": {
        "kicker": "01 · EL GATE DE 6 FASES",
        "title": ("Seis fases, ", "un gate duro."),
        "subtitle": (
            "La Fase 2 no puede llamar a un modelo hasta que la spec esté auditada o aprobada."
        ),
        "phases": [
            ("0", ["Contexto"], "Arranque", "--phase 0"),
            ("1a", ["Spec"], "Escribe la spec", "--phase 1a"),
            ("1b", ["Auditoría", "Goldfish"], "Revisión aislada", "--phase 1b"),
            ("2", ["TDD estricto"], "Rojo → verde", "--phase 2"),
            ("3", ["ODD Vertical", "Slice"], "Un vertical slice", "--phase 3"),
            ("4", ["Control de", "drift"], "Detecta drift", "--phase 4"),
        ],
        "gate_title": "Gate de Fase 2",
        "gate_subtitle": ["Antes de cualquier llamada", "al modelo"],
        "gate_artifact": "specs/<name>.audit.<N>.md",
        "allowed_label": "ESTADO DE SPEC PERMITIDO",
        "allowed": ["audited", "approved"],
        "allowed_result": "Fase 2 inicia",
        "blocked_label": "BLOQUEADO",
        "blocked": ["draft", "cualquier otro estado"],
        "blocked_result": "Fase 2 no inicia",
        "footnote": "Los veredictos salen del frontmatter de auditoría — el texto libre se ignora.",
        "doc_title": "Seis fases, un gate duro",
        "doc_desc": (
            "Pipeline de las seis fases de Keel Nav: 0 Contexto, 1a Spec, 1b Auditoría "
            "Goldfish, 2 TDD estricto, 3 ODD Vertical Slice y 4 Control de drift. Un gate "
            "destacado bloquea la Fase 2 hasta que el estado de la spec sea audited o "
            "approved; los veredictos salen del frontmatter de auditoría, nunca del texto libre."
        ),
    },
    "pt": {
        "kicker": "01 · O GATE DE 6 FASES",
        "title": ("Seis fases, ", "um gate rígido."),
        "subtitle": (
            "A Fase 2 não pode chamar um modelo até que a spec esteja auditada ou aprovada."
        ),
        "phases": [
            ("0", ["Contexto"], "Arranque", "--phase 0"),
            ("1a", ["Spec"], "Escreve a spec", "--phase 1a"),
            ("1b", ["Auditoria", "Goldfish"], "Revisão isolada", "--phase 1b"),
            ("2", ["TDD estrito"], "Vermelho → verde", "--phase 2"),
            ("3", ["ODD Vertical", "Slice"], "Um vertical slice", "--phase 3"),
            ("4", ["Controle de", "drift"], "Detecta drift", "--phase 4"),
        ],
        "gate_title": "Gate da Fase 2",
        "gate_subtitle": ["Antes de qualquer chamada", "ao modelo"],
        "gate_artifact": "specs/<name>.audit.<N>.md",
        "allowed_label": "STATUS DA SPEC PERMITIDO",
        "allowed": ["audited", "approved"],
        "allowed_result": "Fase 2 inicia",
        "blocked_label": "BLOQUEADO",
        "blocked": ["draft", "qualquer outro status"],
        "blocked_result": "Fase 2 não inicia",
        "footnote": "Os vereditos vêm do frontmatter de auditoria — texto livre é ignorado.",
        "doc_title": "Seis fases, um gate rígido",
        "doc_desc": (
            "Pipeline das seis fases do Keel Nav: 0 Contexto, 1a Spec, 1b Auditoria "
            "Goldfish, 2 TDD estrito, 3 ODD Vertical Slice e 4 Controle de drift. Um gate "
            "destacado bloqueia a Fase 2 até que o status da spec seja audited ou approved; "
            "os vereditos vêm do frontmatter de auditoria, nunca de texto livre."
        ),
    },
}


def _gate_pill(
    x: float,
    y: float,
    label: str,
    *,
    kind: str,
) -> tuple[str, float]:
    """Draw a gate status/result pill and return its SVG plus width."""
    mono = kind in {"allowed", "blocked"}
    size = 13.2 if mono else 13.6
    weight = 600 if mono else 650
    text_w = text_width(label, size, weight=weight, mono=mono)
    width = 36 + text_w + 16
    h = 36
    if kind == "allowed":
        fill, stroke, fg, mark = "#0F2C2B", "#3F7A5E", GREEN, GREEN
    elif kind == "blocked":
        fill, stroke, fg, mark = "#2A181B", "#6B3E42", RED, RED
    elif kind == "allowed_result":
        fill, stroke, fg, mark = CHIP_BG, "#3F7A5E", GREEN, GREEN
    else:
        fill, stroke, fg, mark = CARD_DEEP, BORDER, MUTED, RED
    cy = y + h / 2
    if kind in {"allowed", "allowed_result"}:
        glyph = (
            '<path d="M-3.5 0.2L-1.1 2.6L3.8 -2.4" fill="none" stroke="#052018" '
            'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    else:
        glyph = (
            '<path d="M-3 -3L3 3M3 -3L-3 3" fill="none" stroke="#220B0D" '
            'stroke-width="1.9" stroke-linecap="round"/>'
        )
    svg = "\n".join(
        [
            rect(x, y, width, h, fill=fill, stroke=stroke, sw=1.2, rx=10),
            circle(x + 19, cy, 8.5, fill=mark),
            f'<g transform="translate({n(x + 19)} {n(cy)})">{glyph}</g>',
            text(
                x + 36,
                cy + size * 0.35,
                label,
                size=size,
                fill=fg,
                weight=weight,
                family=MONO if mono else SANS,
            ),
        ]
    )
    return svg, width


def build_phase_gate(locale: str) -> str:
    data = PHASE_GATE[locale]
    height = 660
    parts = [
        *header(
            data["kicker"],
            data["title"][0],
            data["title"][1],
            data["subtitle"],
        )
    ]

    card_w, card_h, gap = 158, 186, 18
    start_x = (WIDTH - (6 * card_w + 5 * gap)) / 2
    top_y = 166
    for index, (phase_id, name_lines, desc, command) in enumerate(data["phases"]):
        x = start_x + index * (card_w + gap)
        is_gate = phase_id == "2"
        parts.extend(
            card(
                x,
                top_y,
                card_w,
                card_h,
                fill=CARD,
                stroke=GOLD if is_gate else BORDER,
                sw=1.9 if is_gate else 1.3,
                rx=16,
            )
        )
        parts.append(
            text(x + 16, top_y + 36, phase_id, size=21, fill=GOLD, weight=700, family=MONO)
        )
        if is_gate:
            parts.append(icon_disc(x + card_w - 25, top_y + 29, "lock", color=GOLD, r=11))
        if len(name_lines) == 1:
            parts.append(
                text(x + 16, top_y + 72, name_lines[0], size=15.5, fill=CREAM, weight=700)
            )
        else:
            parts.append(
                text(x + 16, top_y + 66, name_lines[0], size=15.5, fill=CREAM, weight=700)
            )
            parts.append(
                text(x + 16, top_y + 86, name_lines[1], size=15.5, fill=CREAM, weight=700)
            )
        parts.append(text(x + 16, top_y + 114, desc, size=12.4, fill=MUTED))
        parts.append(
            chip(
                x + 12,
                top_y + card_h - 36,
                command,
                size=10.2,
                fg=GOLD_SOFT,
                bg=CARD_DEEP,
                border=BORDER,
                h=25,
                w=card_w - 24,
                rx=7,
            )
        )
        if index < 5:
            next_x = start_x + (index + 1) * (card_w + gap)
            gate_arrow = phase_id == "1b"
            parts.append(
                arrow(
                    [(x + card_w + 1, top_y + card_h / 2), (next_x - 2, top_y + card_h / 2)],
                    color=GOLD if gate_arrow else BORDER_STRONG,
                    width=2.5 if gate_arrow else 2.0,
                    head=7.5,
                )
            )

    panel_x, panel_y, panel_w, panel_h = start_x, 382, WIDTH - 2 * start_x, 222
    parts.extend(
        card(
            panel_x,
            panel_y,
            panel_w,
            panel_h,
            fill=CARD_ALT,
            stroke=BORDER,
            sw=1.3,
            rx=20,
            accent=GOLD,
            accent_width=4,
        )
    )
    parts.append(icon_disc(140, 470, "lock", color=GOLD, r=27))
    parts.append(text(184, 460, data["gate_title"], size=20.5, fill=CREAM, weight=700))
    for line_index, line in enumerate(data["gate_subtitle"]):
        parts.append(text(184, 486 + line_index * 18, line, size=13.2, fill=MUTED))
    parts.append(chip(184, 528, data["gate_artifact"], size=10.2, fg=GOLD_SOFT, h=27))

    divider_x = 412
    parts.append(
        f'<line x1="{divider_x}" y1="{panel_y + 26}" x2="{divider_x}" '
        f'y2="{panel_y + panel_h - 26}" stroke="{BORDER}" stroke-width="1.2"/>'
    )

    right_x = 438
    parts.append(
        text(
            right_x,
            panel_y + 38,
            data["allowed_label"],
            size=11.2,
            fill=GOLD,
            weight=700,
            spacing=1.3,
        )
    )
    cursor = right_x
    for label in data["allowed"]:
        pill_svg, pill_w = _gate_pill(cursor, panel_y + 52, label, kind="allowed")
        parts.append(pill_svg)
        cursor += pill_w + 10
    arrow_start = cursor + 6
    result_x = arrow_start + 40
    parts.append(
        arrow(
            [(arrow_start, panel_y + 70), (result_x - 6, panel_y + 70)],
            color=GREEN,
            width=1.9,
            head=7.5,
        )
    )
    result_svg, _ = _gate_pill(
        result_x, panel_y + 52, data["allowed_result"], kind="allowed_result"
    )
    parts.append(result_svg)

    parts.append(
        text(
            right_x,
            panel_y + 124,
            data["blocked_label"],
            size=11.2,
            fill=RED,
            weight=700,
            spacing=1.3,
        )
    )
    cursor = right_x
    for label in data["blocked"]:
        pill_svg, pill_w = _gate_pill(cursor, panel_y + 138, label, kind="blocked")
        parts.append(pill_svg)
        cursor += pill_w + 10
    arrow_start = cursor + 6
    result_x = arrow_start + 40
    parts.append(
        arrow(
            [(arrow_start, panel_y + 156), (result_x - 6, panel_y + 156)],
            color=RED,
            width=1.9,
            head=7.5,
        )
    )
    result_svg, _ = _gate_pill(
        result_x, panel_y + 138, data["blocked_result"], kind="blocked_result"
    )
    parts.append(result_svg)
    parts.append(text(right_x, panel_y + 200, data["footnote"], size=12.7, fill=MUTED))

    return svg_document(
        "poseidon-phase-gate",
        height,
        data["doc_title"],
        data["doc_desc"],
        parts,
    )


# ---------------------------------------------------------------------------
# 02 · Memory model
# ---------------------------------------------------------------------------

MEMORY_MODEL = {
    "en": {
        "kicker": "02 · ISOLATED MEMORY",
        "title": ("Three layers, ", "zero context drift."),
        "subtitle": (
            "Cold instructions, a fresh hot memory per call, and context injected "
            "only where it belongs."
        ),
        "cold_label": "COLD MEMORY",
        "cold_title": "Cold Memory",
        "cold_body": [
            "Phase instructions resolved from",
            "your project's templates — never chat history.",
        ],
        "cold_chip": ".meta-skills/",
        "cold_tag": "READ-ONLY",
        "context_label": "CONTEXT · ON DEMAND",
        "context_title": "Context + Graph",
        "context_body": [
            "Injected on demand — and placed before the spec.",
            "Graphify code graph is optional: phases 1a and 1b.",
        ],
        "context_tags": ["--context", "--spec", "Graphify · 1a / 1b"],
        "hot_label": "HOT MEMORY · FRESH EVERY CALL",
        "hot_title": "Hot Memory",
        "hot_body": "A new message list for every call — zero history between phases.",
        "system_role": "system",
        "system_text": "Cold Memory · phase instructions",
        "user_role": "user",
        "user_text": "Context block  →  Spec",
        "user_note": "context first",
        "fresh_note": "Fresh list on every call — no prior history",
        "hot_bullets": [
            "Built from scratch for every single call",
            "Same isolation for the 1b Goldfish audit",
        ],
        "goldfish_prefix": "Goldfish Audit (1b)",
        "goldfish_rest": (
            ": any phase resolved as 02-egm-goldfish-audit runs with zero prior history."
        ),
        "doc_title": "Three layers, zero context drift",
        "doc_desc": (
            "Poseidon memory model diagram: Cold Memory reads phase instructions from "
            ".meta-skills/ templates owned by the project; Context injects --context "
            "before the spec and optionally adds a Graphify code graph only in phases 1a "
            "and 1b; Hot Memory builds a fresh message list for every call with no prior "
            "history, including the isolated 1b Goldfish audit."
        ),
    },
    "es": {
        "kicker": "02 · MEMORIA AISLADA",
        "title": ("Tres capas, ", "cero drift de contexto."),
        "subtitle": (
            "Instrucciones frías, memoria caliente nueva por llamada y contexto "
            "inyectado solo donde corresponde."
        ),
        "cold_label": "MEMORIA FRÍA",
        "cold_title": "Memoria fría",
        "cold_body": [
            "Instrucciones de fase resueltas de las",
            "plantillas de su proyecto, nunca del chat.",
        ],
        "cold_chip": ".meta-skills/",
        "cold_tag": "SOLO LECTURA",
        "context_label": "CONTEXTO · BAJO DEMANDA",
        "context_title": "Contexto + grafo",
        "context_body": [
            "Se inyecta bajo demanda y va antes que la spec.",
            "El grafo de Graphify es opcional: fases 1a y 1b.",
        ],
        "context_tags": ["--context", "--spec", "Graphify · 1a / 1b"],
        "hot_label": "MEMORIA CALIENTE · NUEVA POR LLAMADA",
        "hot_title": "Memoria caliente",
        "hot_body": "Una nueva lista de mensajes por llamada — sin historial entre fases.",
        "system_role": "system",
        "system_text": "Memoria fría · instrucciones de fase",
        "user_role": "user",
        "user_text": "Bloque de contexto  →  Spec",
        "user_note": "contexto primero",
        "fresh_note": "Lista nueva en cada llamada — sin historial previo",
        "hot_bullets": [
            "Se construye desde cero en cada llamada",
            "Mismo aislamiento para la auditoría Goldfish 1b",
        ],
        "goldfish_prefix": "Auditoría Goldfish (1b)",
        "goldfish_rest": (
            ": cualquier fase resuelta como 02-egm-goldfish-audit corre sin historial previo."
        ),
        "doc_title": "Tres capas, cero drift de contexto",
        "doc_desc": (
            "Diagrama del modelo de memoria de Poseidon: la Memoria fría lee instrucciones "
            "de fase de las plantillas .meta-skills/ del proyecto; el Contexto inyecta "
            "--context antes de la spec y añade opcionalmente un grafo de código Graphify "
            "solo en las fases 1a y 1b; la Memoria caliente crea una lista de mensajes nueva "
            "en cada llamada sin historial previo, incluida la auditoría Goldfish 1b aislada."
        ),
    },
    "pt": {
        "kicker": "02 · MEMÓRIA ISOLADA",
        "title": ("Três camadas, ", "zero drift de contexto."),
        "subtitle": (
            "Instruções frias, memória quente nova por chamada e contexto injetado "
            "só onde ele pertence."
        ),
        "cold_label": "MEMÓRIA FRIA",
        "cold_title": "Memória fria",
        "cold_body": [
            "Instruções de fase resolvidas dos",
            "templates do seu projeto — nunca do chat.",
        ],
        "cold_chip": ".meta-skills/",
        "cold_tag": "SOMENTE LEITURA",
        "context_label": "CONTEXTO · SOB DEMANDA",
        "context_title": "Contexto + grafo",
        "context_body": [
            "Injetado sob demanda — e vem antes da spec.",
            "O grafo do Graphify é opcional: fases 1a e 1b.",
        ],
        "context_tags": ["--context", "--spec", "Graphify · 1a / 1b"],
        "hot_label": "MEMÓRIA QUENTE · NOVA POR CHAMADA",
        "hot_title": "Memória quente",
        "hot_body": "Uma nova lista de mensagens por chamada — sem histórico entre fases.",
        "system_role": "system",
        "system_text": "Memória fria · instruções de fase",
        "user_role": "user",
        "user_text": "Bloco de contexto  →  Spec",
        "user_note": "contexto primeiro",
        "fresh_note": "Lista nova a cada chamada — sem histórico anterior",
        "hot_bullets": [
            "Construída do zero a cada chamada",
            "Mesmo isolamento para a auditoria Goldfish 1b",
        ],
        "goldfish_prefix": "Auditoria Goldfish (1b)",
        "goldfish_rest": (
            ": qualquer fase resolvida como 02-egm-goldfish-audit roda sem histórico anterior."
        ),
        "doc_title": "Três camadas, zero drift de contexto",
        "doc_desc": (
            "Diagrama do modelo de memória do Poseidon: a Memória fria lê instruções de fase "
            "dos templates .meta-skills/ do projeto; o Contexto injeta --context antes da "
            "spec e opcionalmente adiciona um grafo de código Graphify só nas fases 1a e 1b; "
            "a Memória quente monta uma nova lista de mensagens a cada chamada, sem histórico "
            "anterior, incluindo a auditoria Goldfish 1b isolada."
        ),
    },
}


def _check_bullet(x: float, y: float, label: str, *, size: float = 13.4) -> list[str]:
    return [
        circle(x, y - 4, 8, fill="none", stroke=GREEN, sw=1.5, stroke_opacity=0.85),
        f'<path d="M{n(x - 3.6)} {n(y - 4.2)}L{n(x - 0.9)} {n(y - 1.5)}'
        f'L{n(x + 3.9)} {n(y - 6.6)}" fill="none" stroke="{GREEN}" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round"/>',
        text(x + 17, y, label, size=size, fill=MUTED),
    ]


def build_memory_model(locale: str) -> str:
    data = MEMORY_MODEL[locale]
    height = 660
    parts = [
        *header(
            data["kicker"],
            data["title"][0],
            data["title"][1],
            data["subtitle"],
        )
    ]

    # Cold Memory card
    cx, cw = 64, 424
    cold_y, cold_h = 164, 190
    parts.extend(
        card(cx, cold_y, cw, cold_h, fill=CARD, stroke=BORDER, rx=18, accent=GOLD)
    )
    parts.append(icon_disc(cx + 42, cold_y + 39, "snow", color=GOLD, r=16))
    parts.append(
        text(
            cx + 68,
            cold_y + 43,
            data["cold_label"],
            size=11.5,
            fill=GOLD,
            weight=700,
            spacing=1.5,
        )
    )
    parts.append(
        text(
            cx + 26,
            cold_y + 86,
            data["cold_title"],
            size=23,
            fill=CREAM,
            weight=700,
            family=SERIF,
        )
    )
    for line_index, line in enumerate(data["cold_body"]):
        parts.append(text(cx + 26, cold_y + 116 + line_index * 18, line, size=13.3, fill=MUTED))
    chip_y = cold_y + cold_h - 40
    parts.append(chip(cx + 26, chip_y, data["cold_chip"], size=10.4, fg=GOLD_SOFT, h=24))
    first_w = chip_metrics(data["cold_chip"], size=10.4)
    parts.append(
        chip(
            cx + 26 + first_w + 8,
            chip_y,
            data["cold_tag"],
            size=9.8,
            mono=False,
            fg=MUTED,
            weight=700,
            spacing=0.7,
            h=24,
            pad_x=9,
        )
    )

    # Context card
    ctx_y, ctx_h = 372, 208
    parts.extend(
        card(cx, ctx_y, cw, ctx_h, fill=CARD, stroke=BORDER, rx=18, accent=TEAL)
    )
    parts.append(icon_disc(cx + 42, ctx_y + 39, "layers", color=TEAL, r=16))
    parts.append(
        text(
            cx + 68,
            ctx_y + 43,
            data["context_label"],
            size=11.5,
            fill=TEAL,
            weight=700,
            spacing=1.5,
        )
    )
    parts.append(
        text(
            cx + 26,
            ctx_y + 86,
            data["context_title"],
            size=23,
            fill=CREAM,
            weight=700,
            family=SERIF,
        )
    )
    for line_index, line in enumerate(data["context_body"]):
        parts.append(text(cx + 26, ctx_y + 116 + line_index * 18, line, size=13.3, fill=MUTED))
    chip_x = cx + 26
    chip_y = ctx_y + ctx_h - 44
    for tag in data["context_tags"]:
        tag_w = chip_metrics(tag, size=10.2)
        parts.append(chip(chip_x, chip_y, tag, size=10.2, h=24, w=tag_w))
        chip_x += tag_w + 8

    # Hot Memory card
    hx, hw = 574, 562
    hy, hh = 164, 416
    parts.extend(
        card(hx, hy, hw, hh, fill=CARD, stroke=GOLD, sw=1.8, rx=18, accent=GOLD)
    )
    parts.append(icon_disc(hx + 40, hy + 39, "bolt", color=GOLD, r=16))
    parts.append(
        text(
            hx + 66,
            hy + 43,
            data["hot_label"],
            size=11.5,
            fill=GOLD,
            weight=700,
            spacing=1.4,
        )
    )
    parts.append(
        text(hx + 24, hy + 88, data["hot_title"], size=26, fill=CREAM, weight=700, family=SERIF)
    )
    parts.append(text(hx + 24, hy + 116, data["hot_body"], size=13.8, fill=MUTED))

    panel_x, panel_y, panel_w, panel_h = hx + 24, hy + 140, hw - 48, 196
    parts.append(
        rect(panel_x, panel_y, panel_w, panel_h, fill=CARD_DEEP, stroke=BORDER, sw=1.1, rx=14)
    )

    bubble_x, bubble_w, bubble_h = panel_x + 18, panel_w - 36, 56
    system_y = panel_y + 16
    parts.append(
        rect(bubble_x, system_y, bubble_w, bubble_h, fill=CHIP_BG, stroke=CHIP_BORDER, rx=12)
    )
    parts.append(
        text(
            bubble_x + 16,
            system_y + 21,
            data["system_role"],
            size=10.3,
            fill=GOLD,
            weight=700,
            family=MONO,
            spacing=0.6,
        )
    )
    parts.append(text(bubble_x + 16, system_y + 41, data["system_text"], size=13.6, fill=CREAM))

    arrow_x = bubble_x + bubble_w / 2
    parts.append(
        arrow(
            [(arrow_x, system_y + bubble_h + 2), (arrow_x, system_y + bubble_h + 18)],
            color=GOLD,
            width=2.0,
            head=7.0,
        )
    )

    user_y = system_y + bubble_h + 20
    parts.append(
        rect(
            bubble_x,
            user_y,
            bubble_w,
            bubble_h,
            fill=CHIP_BG,
            stroke="#2F5A70",
            sw=1.1,
            rx=12,
        )
    )
    parts.append(
        text(
            bubble_x + 16,
            user_y + 21,
            data["user_role"],
            size=10.3,
            fill=TEAL,
            weight=700,
            family=MONO,
            spacing=0.6,
        )
    )
    parts.append(text(bubble_x + 16, user_y + 42, data["user_text"], size=13.6, fill=CREAM))
    parts.append(
        text(
            bubble_x + bubble_w - 16,
            user_y + 42,
            data["user_note"],
            size=11.3,
            fill=TEAL,
            anchor="end",
            weight=600,
        )
    )

    check_y = panel_y + panel_h - 22
    parts.append(
        circle(panel_x + 29, check_y, 8, fill="none", stroke=GREEN, sw=1.5, stroke_opacity=0.85)
    )
    parts.append(
        f'<path d="M{n(panel_x + 25.4)} {n(check_y - 0.2)}L{n(panel_x + 28.1)} '
        f'{n(check_y + 2.5)}L{n(panel_x + 32.9)} {n(check_y - 2.6)}" fill="none" '
        f'stroke="{GREEN}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>'
    )
    parts.append(
        text(panel_x + 46, check_y + 4.5, data["fresh_note"], size=12.8, fill=MUTED)
    )

    for bullet_index, label in enumerate(data["hot_bullets"]):
        parts.extend(_check_bullet(hx + 34, hy + 372 + bullet_index * 24, label, size=13.2))

    # Arrows into Hot Memory
    parts.append(
        arrow(
            [(cx + cw + 4, cold_y + cold_h / 2), (hx - 6, cold_y + cold_h / 2)],
            color=GOLD,
            width=2.3,
            head=9.0,
        )
    )
    parts.append(
        arrow(
            [(cx + cw + 4, ctx_y + ctx_h / 2), (hx - 6, ctx_y + ctx_h / 2)],
            color=TEAL,
            width=2.3,
            head=9.0,
        )
    )

    # Goldfish strip
    strip_y, strip_h = 600, 38
    parts.append(
        rect(64, strip_y, WIDTH - 128, strip_h, fill=CHIP_BG, stroke=CHIP_BORDER, sw=1.1, rx=12)
    )
    parts.append(icon_disc(90, strip_y + strip_h / 2, "shield", color=GOLD, r=11))
    parts.append(
        rich_text(
            112,
            strip_y + 24,
            [(data["goldfish_prefix"], GOLD), (data["goldfish_rest"], MUTED)],
            size=12.9,
            weight=500,
        )
    )

    return svg_document(
        "poseidon-memory-model",
        height,
        data["doc_title"],
        data["doc_desc"],
        parts,
    )


# ---------------------------------------------------------------------------
# 03 · Executor architecture
# ---------------------------------------------------------------------------

EXECUTOR_ARCH = {
    "en": {
        "kicker": "03 · EXECUTORS",
        "title": ("Bring your ", "own executor."),
        "subtitle": (
            "One engine, five interchangeable ways to run each phase — your subscriptions, "
            "100+ API models, or persistent terminals."
        ),
        "cli_title": "CLI / TUI",
        "cli_sub": "poseidon run · poseidon tui",
        "runner_title": "PhaseRunner",
        "runner_sub": "thin orchestrator",
        "runner_chips": ["PromptBuilder", "SpecStateMachine"],
        "engine_title": "ExecutionEngine",
        "engine_sub": "one call path",
        "list_label": "5 INTERCHANGEABLE EXECUTORS",
        "executors": [
            (
                "LiteLLM API",
                "API",
                "--executor api --model <model>",
                "100+ providers · temperature=0.0 · resumable sessions",
            ),
            (
                "Claude Code",
                "CL",
                "--executor claude-code",
                "Prompt via stdin · uses your Claude subscription",
            ),
            (
                "Codex",
                "CX",
                "--executor codex",
                "Prompt via stdin · uses your ChatGPT subscription",
            ),
            (
                "OpenCode",
                "OC",
                "--executor opencode",
                "Prompt via stdin · uses your configured provider",
            ),
            (
                "Herdr runtime",
                "HR",
                "--executor herdr",
                "Persistent terminal · timeouts per phase · artifact ownership · resume",
            ),
        ],
        "strip_lead": "Every executor feeds the same pipeline: ",
        "strip_accent": "artifacts + frontmatter verdicts → SpecStateMachine",
        "doc_title": "Bring your own executor",
        "doc_desc": (
            "Executor architecture diagram: CLI or TUI calls the thin PhaseRunner, which "
            "combines PromptBuilder and SpecStateMachine, then delegates through one "
            "ExecutionEngine to five interchangeable executors: LiteLLM API, Claude Code, "
            "Codex, OpenCode and the persistent Herdr runtime. Every executor feeds the "
            "same pipeline of artifacts and frontmatter verdicts into SpecStateMachine."
        ),
    },
    "es": {
        "kicker": "03 · EJECUTORES",
        "title": ("Traiga su ", "propio ejecutor."),
        "subtitle": (
            "Un motor, cinco formas intercambiables de ejecutar cada fase — sus suscripciones, "
            "100+ modelos API o terminales persistentes."
        ),
        "cli_title": "CLI / TUI",
        "cli_sub": "poseidon run · poseidon tui",
        "runner_title": "PhaseRunner",
        "runner_sub": "orquestador fino",
        "runner_chips": ["PromptBuilder", "SpecStateMachine"],
        "engine_title": "ExecutionEngine",
        "engine_sub": "un solo camino de llamada",
        "list_label": "5 EJECUTORES INTERCAMBIABLES",
        "executors": [
            (
                "LiteLLM API",
                "API",
                "--executor api --model <model>",
                "100+ proveedores · temperature=0.0 · sesiones reanudables",
            ),
            (
                "Claude Code",
                "CL",
                "--executor claude-code",
                "Prompt por stdin · usa su suscripción de Claude",
            ),
            (
                "Codex",
                "CX",
                "--executor codex",
                "Prompt por stdin · usa su suscripción de ChatGPT",
            ),
            (
                "OpenCode",
                "OC",
                "--executor opencode",
                "Prompt por stdin · usa su proveedor configurado",
            ),
            (
                "Herdr runtime",
                "HR",
                "--executor herdr",
                "Terminal persistente · timeouts por fase · posesión de artefacto · resume",
            ),
        ],
        "strip_lead": "Todos los ejecutores alimentan el mismo pipeline: ",
        "strip_accent": "artefactos + veredictos del frontmatter → SpecStateMachine",
        "doc_title": "Traiga su propio ejecutor",
        "doc_desc": (
            "Diagrama de arquitectura de ejecutores: la CLI o TUI llama al PhaseRunner, que "
            "combina PromptBuilder y SpecStateMachine, y delega mediante un solo "
            "ExecutionEngine en cinco ejecutores intercambiables: LiteLLM API, Claude Code, "
            "Codex, OpenCode y el runtime persistente Herdr. Todos alimentan el mismo "
            "pipeline de artefactos y veredictos del frontmatter hacia SpecStateMachine."
        ),
    },
    "pt": {
        "kicker": "03 · EXECUTORES",
        "title": ("Traga seu ", "próprio executor."),
        "subtitle": (
            "Um motor, cinco formas intercambiáveis de executar cada fase — suas assinaturas, "
            "100+ modelos API ou terminais persistentes."
        ),
        "cli_title": "CLI / TUI",
        "cli_sub": "poseidon run · poseidon tui",
        "runner_title": "PhaseRunner",
        "runner_sub": "orquestrador fino",
        "runner_chips": ["PromptBuilder", "SpecStateMachine"],
        "engine_title": "ExecutionEngine",
        "engine_sub": "um único caminho de chamada",
        "list_label": "5 EXECUTORES INTERCAMBIÁVEIS",
        "executors": [
            (
                "LiteLLM API",
                "API",
                "--executor api --model <model>",
                "100+ provedores · temperature=0.0 · sessões retomáveis",
            ),
            (
                "Claude Code",
                "CL",
                "--executor claude-code",
                "Prompt via stdin · usa sua assinatura do Claude",
            ),
            (
                "Codex",
                "CX",
                "--executor codex",
                "Prompt via stdin · usa sua assinatura do ChatGPT",
            ),
            (
                "OpenCode",
                "OC",
                "--executor opencode",
                "Prompt via stdin · usa seu provedor configurado",
            ),
            (
                "Herdr runtime",
                "HR",
                "--executor herdr",
                "Terminal persistente · timeouts por fase · posse de artefato · resume",
            ),
        ],
        "strip_lead": "Todos os executores alimentam o mesmo pipeline: ",
        "strip_accent": "artefatos + vereditos do frontmatter → SpecStateMachine",
        "doc_title": "Traga seu próprio executor",
        "doc_desc": (
            "Diagrama da arquitetura de executores: a CLI ou TUI chama o PhaseRunner, que "
            "combina PromptBuilder e SpecStateMachine, e delega por um único ExecutionEngine "
            "a cinco executores intercambiáveis: LiteLLM API, Claude Code, Codex, OpenCode e "
            "o runtime persistente Herdr. Todos alimentam o mesmo pipeline de artefatos e "
            "vereditos do frontmatter para a SpecStateMachine."
        ),
    },
}


def build_executor_arch(locale: str) -> str:
    data = EXECUTOR_ARCH[locale]
    height = 660
    parts = [
        *header(
            data["kicker"],
            data["title"][0],
            data["title"][1],
            data["subtitle"],
        )
    ]

    # Left flow nodes
    left_x, left_w = 64, 316
    node_specs = [
        (168, 78),
        (280, 108),
        (420, 78),
    ]
    for node_y, node_h in node_specs:
        parts.extend(
            card(left_x, node_y, left_w, node_h, fill=CARD, stroke=BORDER, rx=16, accent=GOLD)
        )

    parts.append(text(88, 202, data["cli_title"], size=18, fill=CREAM, weight=700))
    parts.append(
        text(88, 227, data["cli_sub"], size=11.2, fill=GOLD_SOFT, weight=500, family=MONO)
    )
    parts.append(text(88, 312, data["runner_title"], size=18, fill=CREAM, weight=700))
    parts.append(text(88, 334, data["runner_sub"], size=12.7, fill=MUTED))
    chip_x = 88
    for label in data["runner_chips"]:
        label_w = chip_metrics(label, size=9.5)
        parts.append(chip(chip_x, 350, label, size=9.5, fg=GOLD_SOFT, h=24, w=label_w))
        chip_x += label_w + 8
    parts.append(text(88, 453, data["engine_title"], size=17.5, fill=CREAM, weight=700))
    parts.append(text(88, 478, data["engine_sub"], size=12.7, fill=MUTED))

    flow_x = left_x + left_w / 2
    parts.append(arrow([(flow_x, 250), (flow_x, 276)], width=2.0, head=8.0))
    parts.append(arrow([(flow_x, 392), (flow_x, 416)], width=2.0, head=8.0))

    # Executor list
    list_x, list_w, list_h, list_gap = 544, 592, 68, 9
    list_y = 194
    parts.append(
        text(
            list_x,
            182,
            data["list_label"],
            size=11.2,
            fill=GOLD,
            weight=700,
            spacing=1.7,
        )
    )
    centers: list[float] = []
    for index, (name, monogram, command, desc) in enumerate(data["executors"]):
        y = list_y + index * (list_h + list_gap)
        centers.append(y + list_h / 2)
        parts.append(rect(list_x, y, list_w, list_h, fill=CARD, stroke=BORDER, sw=1.25, rx=14))
        parts.append(
            rect(list_x + 16, y + 17, 34, 34, fill=CHIP_BG, stroke=CHIP_BORDER, sw=1.0, rx=9)
        )
        parts.append(
            text(
                list_x + 33,
                y + 39,
                monogram,
                size=10.2,
                fill=GOLD_SOFT,
                weight=700,
                anchor="middle",
                family=MONO,
                spacing=0.4,
            )
        )
        parts.append(text(list_x + 64, y + 28, name, size=16.8, fill=CREAM, weight=700))
        parts.append(
            text(
                list_x + list_w - 18,
                y + 28,
                command,
                size=11.1,
                fill=GOLD_SOFT,
                weight=500,
                anchor="end",
                family=MONO,
            )
        )
        parts.append(text(list_x + 64, y + 51, desc, size=12.6, fill=MUTED))

    # Trunk + fan-out bus
    engine_center_y = 459
    bus_x = 504
    parts.append(plain_line([(left_x + left_w, engine_center_y), (bus_x, engine_center_y)]))
    parts.append(plain_line([(bus_x, centers[0]), (bus_x, centers[-1])]))
    for center_y in centers:
        parts.append(
            arrow(
                [(bus_x, center_y), (list_x - 5, center_y)],
                color=BORDER_STRONG,
                width=1.9,
                head=7.5,
            )
        )
    parts.append(circle(left_x + left_w, engine_center_y, 3.2, fill=GOLD))

    # Bottom strip
    strip_y, strip_h = 588, 44
    parts.append(
        rect(64, strip_y, WIDTH - 128, strip_h, fill=CHIP_BG, stroke=CHIP_BORDER, sw=1.1, rx=12)
    )
    parts.append(
        rich_text(
            WIDTH / 2,
            strip_y + 27,
            [(data["strip_lead"], MUTED), (data["strip_accent"], GOLD_SOFT)],
            size=12.9,
            weight=500,
            anchor="middle",
        )
    )

    return svg_document(
        "poseidon-executor-architecture",
        height,
        data["doc_title"],
        data["doc_desc"],
        parts,
    )


# ---------------------------------------------------------------------------
# 04 · Observability
# ---------------------------------------------------------------------------

OBSERVABILITY = {
    "en": {
        "kicker": "04 · OBSERVABILITY",
        "title": ("Every run ", "leaves evidence."),
        "subtitle": (
            "Independent opt-ins: a JSONL journal, OTLP traces and metrics, audit-only "
            "policies, and terminal alerts."
        ),
        "journal_label": "CORRELATED RUN EVENTS",
        "journal_path": ".poseidon/logs/poseidon.log.jsonl",
        "policies_label": "POLICIES & DELIVERY",
        "policies": [
            "Policies evaluated once at terminal state.",
            "First match → policy_decision (audit-only).",
            "OTLP export: 5s budget + one retry.",
            "Export failures never change the result.",
        ],
        "sinks": [
            {
                "label": "JSONL LOG",
                "title": "JSONL journal",
                "env": ["POSEIDON_LOG_JSON=1"],
                "body": [
                    ("Correlated run events,", False),
                    (".poseidon/logs/poseidon.log.jsonl", True),
                    ("one line per event.", False),
                ],
                "color": GOLD,
                "icon": "file",
            },
            {
                "label": "OTLP TRACES",
                "title": "OTLP traces",
                "env": ["POSEIDON_OTLP_ENDPOINT"],
                "body": [
                    ("Buffered during the run,", False),
                    ("flushed once at terminal", False),
                    ("state: 5s + one retry.", False),
                ],
                "color": TEAL,
                "icon": "trace",
            },
            {
                "label": "OTLP METRICS",
                "title": "OTLP metrics",
                "env": ["POSEIDON_OTLP_METRICS_ENDPOINT"],
                "body": [
                    ("Phase duration, outcomes,", False),
                    ("LiteLLM tokens and cost.", False),
                    ("Local CLIs: no token metrics.", False),
                ],
                "color": GREEN,
                "icon": "bars",
            },
            {
                "label": "ALERTS",
                "title": "Terminal alerts",
                "env": ["POSEIDON_NOTIFY_DESKTOP=1", "POSEIDON_NOTIFY_WEBHOOK_URL"],
                "body": [
                    ("One desktop or webhook alert", False),
                    ("per started run, on success", False),
                    ("or failure. Best-effort.", False),
                ],
                "color": GOLD_SOFT,
                "icon": "bell",
            },
        ],
        "doc_title": "Every run leaves evidence",
        "doc_desc": (
            "Observability diagram: correlated run events (phase_start, policy_decision, "
            "phase_end) are written to the opt-in JSONL journal at "
            ".poseidon/logs/poseidon.log.jsonl and can be exported independently as OTLP "
            "traces or OTLP metrics, each with a 5-second budget and one retry. Policies are "
            "evaluated once at terminal state and are audit-only. Desktop and webhook alerts "
            "are best-effort."
        ),
    },
    "es": {
        "kicker": "04 · OBSERVABILIDAD",
        "title": ("Cada ejecución ", "deja evidencia."),
        "subtitle": (
            "Opt-ins independientes: diario JSONL, trazas y métricas OTLP, políticas "
            "solo de auditoría y alertas de terminal."
        ),
        "journal_label": "EVENTOS CORRELACIONADOS DEL RUN",
        "journal_path": ".poseidon/logs/poseidon.log.jsonl",
        "policies_label": "POLÍTICAS Y ENTREGA",
        "policies": [
            "Políticas se evalúan una vez al final.",
            "Primer match → policy_decision (solo auditoría).",
            "Export OTLP: presupuesto de 5s + un reintento.",
            "Fallos de export nunca cambian el resultado.",
        ],
        "sinks": [
            {
                "label": "LOG JSONL",
                "title": "Diario JSONL",
                "env": ["POSEIDON_LOG_JSON=1"],
                "body": [
                    ("Eventos correlacionados,", False),
                    (".poseidon/logs/poseidon.log.jsonl", True),
                    ("uno por línea.", False),
                ],
                "color": GOLD,
                "icon": "file",
            },
            {
                "label": "TRAZAS OTLP",
                "title": "Trazas OTLP",
                "env": ["POSEIDON_OTLP_ENDPOINT"],
                "body": [
                    ("Bufferizados durante el run,", False),
                    ("flush al estado terminal:", False),
                    ("5s y un reintento.", False),
                ],
                "color": TEAL,
                "icon": "trace",
            },
            {
                "label": "MÉTRICAS OTLP",
                "title": "Métricas OTLP",
                "env": ["POSEIDON_OTLP_METRICS_ENDPOINT"],
                "body": [
                    ("Duración, contadores de", False),
                    ("outcome y tokens/costo", False),
                    ("LiteLLM. Locales: sin tokens.", False),
                ],
                "color": GREEN,
                "icon": "bars",
            },
            {
                "label": "ALERTAS",
                "title": "Alertas de terminal",
                "env": ["POSEIDON_NOTIFY_DESKTOP=1", "POSEIDON_NOTIFY_WEBHOOK_URL"],
                "body": [
                    ("Una alerta desktop o webhook", False),
                    ("por run iniciado, en éxito", False),
                    ("o fallo. Best-effort.", False),
                ],
                "color": GOLD_SOFT,
                "icon": "bell",
            },
        ],
        "doc_title": "Cada ejecución deja evidencia",
        "doc_desc": (
            "Diagrama de observabilidad: eventos correlacionados del run (phase_start, "
            "policy_decision, phase_end) se escriben en el diario JSONL opt-in en "
            ".poseidon/logs/poseidon.log.jsonl y pueden exportarse de forma independiente "
            "como trazas OTLP o métricas OTLP, con presupuesto de 5 segundos y un reintento. "
            "Las políticas se evalúan una vez al final y son solo de auditoría. Las alertas "
            "desktop y webhook son best-effort."
        ),
    },
    "pt": {
        "kicker": "04 · OBSERVABILIDADE",
        "title": ("Cada execução ", "deixa evidência."),
        "subtitle": (
            "Opt-ins independentes: diário JSONL, traces e métricas OTLP, políticas só de "
            "auditoria e alertas de terminal."
        ),
        "journal_label": "EVENTOS CORRELACIONADOS DA EXECUÇÃO",
        "journal_path": ".poseidon/logs/poseidon.log.jsonl",
        "policies_label": "POLÍTICAS E ENTREGA",
        "policies": [
            "Políticas são avaliadas uma vez no estado terminal.",
            "Primeiro match → policy_decision (só auditoria).",
            "Export OTLP: orçamento de 5s + uma retentativa.",
            "Falhas de export nunca mudam o resultado.",
        ],
        "sinks": [
            {
                "label": "LOG JSONL",
                "title": "Diário JSONL",
                "env": ["POSEIDON_LOG_JSON=1"],
                "body": [
                    ("Eventos correlacionados,", False),
                    (".poseidon/logs/poseidon.log.jsonl", True),
                    ("um por linha.", False),
                ],
                "color": GOLD,
                "icon": "file",
            },
            {
                "label": "TRACES OTLP",
                "title": "Traces OTLP",
                "env": ["POSEIDON_OTLP_ENDPOINT"],
                "body": [
                    ("Bufferizados na execução,", False),
                    ("flush no estado terminal:", False),
                    ("orçamento 5s + 1 retentativa.", False),
                ],
                "color": TEAL,
                "icon": "trace",
            },
            {
                "label": "MÉTRICAS OTLP",
                "title": "Métricas OTLP",
                "env": ["POSEIDON_OTLP_METRICS_ENDPOINT"],
                "body": [
                    ("Duração, contadores de", False),
                    ("outcome e tokens/custo", False),
                    ("LiteLLM. Locais: sem tokens.", False),
                ],
                "color": GREEN,
                "icon": "bars",
            },
            {
                "label": "ALERTAS",
                "title": "Alertas de terminal",
                "env": ["POSEIDON_NOTIFY_DESKTOP=1", "POSEIDON_NOTIFY_WEBHOOK_URL"],
                "body": [
                    ("Um alerta desktop ou webhook", False),
                    ("por execução iniciada, em", False),
                    ("sucesso ou falha. Best-effort.", False),
                ],
                "color": GOLD_SOFT,
                "icon": "bell",
            },
        ],
        "doc_title": "Cada execução deixa evidência",
        "doc_desc": (
            "Diagrama de observabilidade: eventos correlacionados da execução (phase_start, "
            "policy_decision, phase_end) são gravados no diário JSONL opt-in em "
            ".poseidon/logs/poseidon.log.jsonl e podem ser exportados de forma independente "
            "como traces OTLP ou métricas OTLP, com orçamento de 5 segundos e uma "
            "retentativa. Políticas são avaliadas uma vez no estado terminal e são só de "
            "auditoria. Alertas desktop e webhook são best-effort."
        ),
    },
}


def _json_line(
    x: float,
    y: float,
    runs: list[tuple[str, str]],
    *,
    size: float = 10.2,
) -> str:
    spans = "".join(f'<tspan fill="{fill}">{esc(value)}</tspan>' for value, fill in runs)
    return (
        f'<text x="{n(x)}" y="{n(y)}" font-size="{n(size)}" font-family="{esc(MONO)}" '
        f'font-weight="500">{spans}</text>'
    )


def build_observability(locale: str) -> str:
    data = OBSERVABILITY[locale]
    height = 660
    parts = [
        *header(
            data["kicker"],
            data["title"][0],
            data["title"][1],
            data["subtitle"],
        )
    ]

    # Top-left: correlated run events (JSONL excerpt)
    jx, jy, jw, jh = 64, 164, 576, 168
    parts.extend(card(jx, jy, jw, jh, fill=CARD, stroke=BORDER, rx=18))
    parts.append(icon_disc(jx + 36, jy + 35, "trace", color=GOLD, r=15))
    parts.append(
        text(
            jx + 62,
            jy + 39,
            data["journal_label"],
            size=11.2,
            fill=GOLD,
            weight=700,
            spacing=1.45,
        )
    )
    parts.append(
        chip(
            jx + 24,
            jy + 52,
            data["journal_path"],
            size=10.2,
            fg=GOLD_SOFT,
            h=25,
            pad_x=10,
        )
    )
    json_x = jx + 24
    json_y = jy + 104
    brace = DIM
    key = MUTED
    parts.append(
        _json_line(
            json_x,
            json_y,
            [
                ("{", brace),
                ('"event":', key),
                ('"phase_start"', TEAL),
                (",", brace),
                ('"phase":', key),
                ('"1b"', GOLD_SOFT),
                ("}", brace),
            ],
        )
    )
    parts.append(
        _json_line(
            json_x,
            json_y + 23,
            [
                ("{", brace),
                ('"event":', key),
                ('"policy_decision"', TEAL),
                (",", brace),
                ('"rule_id":', key),
                ('"deny-herdr"', GOLD_SOFT),
                ("}", brace),
            ],
        )
    )
    parts.append(
        _json_line(
            json_x,
            json_y + 46,
            [
                ("{", brace),
                ('"event":', key),
                ('"phase_end"', TEAL),
                (",", brace),
                ('"status":', key),
                ('"success"', GREEN),
                ("}", brace),
            ],
        )
    )

    # Top-right: policies and delivery guarantees
    px, py, pw, ph = 666, 164, 470, 168
    parts.extend(card(px, py, pw, ph, fill=CARD_ALT, stroke=BORDER, rx=18, accent=GREEN))
    parts.append(icon_disc(px + 36, py + 35, "shield", color=GREEN, r=15))
    parts.append(
        text(
            px + 62,
            py + 39,
            data["policies_label"],
            size=11.2,
            fill=GOLD,
            weight=700,
            spacing=1.45,
        )
    )
    for index, line in enumerate(data["policies"]):
        line_y = py + 78 + index * 22.5
        parts.append(circle(px + 28, line_y - 4.3, 2.3, fill=GOLD))
        parts.append(text(px + 40, line_y, line, size=12.6, fill=MUTED))

    # Bus from the top cards to the four independent sinks
    sink_xs = [64 + i * 273 for i in range(4)]
    sink_w = 253
    centers_x = [x + sink_w / 2 for x in sink_xs]
    bus_y = 346
    parts.append(plain_line([(600, jy + jh), (600, bus_y)], width=1.8))
    parts.append(plain_line([(centers_x[0], bus_y), (centers_x[-1], bus_y)], width=1.8))
    for center_x in centers_x:
        parts.append(circle(center_x, bus_y, 2.7, fill=BORDER_STRONG))
        parts.append(
            arrow(
                [(center_x, bus_y), (center_x, 378)],
                color=BORDER_STRONG,
                width=1.8,
                head=7.5,
            )
        )

    # Four sink cards
    sink_y, sink_h = 382, 222
    for index, sink in enumerate(data["sinks"]):
        sx = sink_xs[index]
        color = sink["color"]
        parts.append(rect(sx, sink_y, sink_w, sink_h, fill=CARD, stroke=BORDER, sw=1.25, rx=16))
        parts.append(icon_disc(sx + 33, sink_y + 34, sink["icon"], color=color, r=15))
        parts.append(
            text(
                sx + 57,
                sink_y + 38,
                sink["label"],
                size=10.8,
                fill=color,
                weight=700,
                spacing=1.35,
            )
        )
        parts.append(
            text(
                sx + 18,
                sink_y + 76,
                sink["title"],
                size=19.5,
                fill=CREAM,
                weight=700,
                family=SERIF,
            )
        )

        env_x, env_y, env_w, env_h = sx + 18, sink_y + 88, sink_w - 36, 44
        parts.append(
            rect(env_x, env_y, env_w, env_h, fill=CARD_DEEP, stroke=BORDER, sw=1.0, rx=10)
        )
        env_lines = sink["env"]
        env_center = env_y + env_h / 2
        if len(env_lines) == 1:
            size = 10.0
            parts.append(
                text(
                    env_x + 10,
                    env_center + size * 0.34,
                    env_lines[0],
                    size=size,
                    fill=GOLD_SOFT,
                    weight=500,
                    family=MONO,
                )
            )
        else:
            size = 9.1
            for line_index, line in enumerate(env_lines):
                baseline = env_center - 3.5 + line_index * 13.5
                parts.append(
                    text(
                        env_x + 10,
                        baseline,
                        line,
                        size=size,
                        fill=GOLD_SOFT,
                        weight=500,
                        family=MONO,
                    )
                )

        for line_index, (line, is_mono) in enumerate(sink["body"]):
            baseline = sink_y + 154 + line_index * 18.5
            if is_mono:
                parts.append(
                    text(
                        sx + 18,
                        baseline,
                        line,
                        size=9.9,
                        fill=GOLD_SOFT,
                        weight=500,
                        family=MONO,
                    )
                )
            else:
                parts.append(text(sx + 18, baseline, line, size=12.3, fill=MUTED))

    return svg_document(
        "poseidon-observability",
        height,
        data["doc_title"],
        data["doc_desc"],
        parts,
    )


BUILDERS = {
    "phase-gate": build_phase_gate,
    "memory-model": build_memory_model,
    "executor-architecture": build_executor_arch,
    "observability": build_observability,
}


def main() -> None:
    for name, builder in BUILDERS.items():
        for locale in LOCALES:
            folder = OUTPUT if locale == "en" else OUTPUT / locale
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{name}.svg"
            path.write_text(builder(locale), encoding="utf-8")
            print(f"Wrote {path.relative_to(ROOT)} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
