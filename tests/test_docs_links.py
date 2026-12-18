"""Documentation landing-page and trilingual guide contracts."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = (
    "quickstart",
    "installation",
    "usage",
    "executors",
    "observability",
    "workspace",
    "architecture",
)
FEATURE_DIAGRAMS = (
    "phase-gate",
    "memory-model",
    "executor-architecture",
    "observability",
)
FEATURE_HEADINGS = {
    "en": "## Features",
    "es": "## Características",
    "pt": "## Funcionalidades",
}
README_BY_LOCALE = {
    "en": ROOT / "README.md",
    "es": ROOT / "README.es.md",
    "pt": ROOT / "README.pt.md",
}
DOCS_BY_LOCALE = {
    "en": lambda name: ROOT / "docs" / f"{name}.md",
    "es": lambda name: ROOT / "docs" / "es" / f"{name}.md",
    "pt": lambda name: ROOT / "docs" / "pt" / f"{name}.md",
}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_RE = re.compile(r"(?:href|src)=\"([^\"]+)\"")


def _local_targets(text: str) -> list[str]:
    targets = [*LINK_RE.findall(text), *HTML_RE.findall(text)]
    local: list[str] = []
    for target in targets:
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = target.split("#", 1)[0]
        if target:
            local.append(target)
    return local


def _feature_diagram_path(locale: str, name: str) -> Path:
    folder = ROOT / "docs" / "assets" / "diagrams"
    if locale != "en":
        folder = folder / locale
    return folder / f"{name}.svg"


@pytest.mark.parametrize("guide", GUIDES)
@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_trilingual_guide_exists(locale: str, guide: str) -> None:
    path = DOCS_BY_LOCALE[locale](guide)
    assert path.is_file(), f"missing guide: {path.relative_to(ROOT)}"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# "), f"{path.relative_to(ROOT)} must start with an H1"
    for label in ("English", "Español", "Português"):
        assert label in text, f"{path.relative_to(ROOT)} must include a language switcher"


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_readme_links_to_locale_guides(locale: str) -> None:
    readme = README_BY_LOCALE[locale].read_text(encoding="utf-8")
    for guide in GUIDES:
        expected = f"docs/{guide}.md" if locale == "en" else f"docs/{locale}/{guide}.md"
        assert f"]({expected})" in readme, f"{locale} README must link to {expected}"


@pytest.mark.parametrize("diagram", FEATURE_DIAGRAMS)
@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_trilingual_feature_diagram_exists(locale: str, diagram: str) -> None:
    path = _feature_diagram_path(locale, diagram)
    assert path.is_file(), f"missing feature diagram: {path.relative_to(ROOT)}"
    text = path.read_text(encoding="utf-8")
    root = ET.fromstring(text)
    assert root.tag.rsplit("}", 1)[-1] == "svg"
    assert root.get("role") == "img"
    assert (root.get("viewBox") or "").startswith("0 0 1200 ")
    labelledby = root.get("aria-labelledby", "")
    ids = {el.get("id") for el in root.iter() if el.get("id")}
    for token in labelledby.split():
        assert token in ids, f"{path.name} references missing aria id {token}"
    by_tag = {el.tag.rsplit("}", 1)[-1]: el for el in root.iter()}
    assert by_tag["title"].text and by_tag["desc"].text


GUIDE_DIAGRAMS = {
    "architecture": "memory-model",
    "executors": "executor-architecture",
    "observability": "observability",
}


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_readmes_embed_locale_gate_diagram(locale: str) -> None:
    readme = README_BY_LOCALE[locale].read_text(encoding="utf-8")
    assert FEATURE_HEADINGS[locale] in readme
    expected = (
        "docs/assets/diagrams/phase-gate.svg"
        if locale == "en"
        else f"docs/assets/diagrams/{locale}/phase-gate.svg"
    )
    assert f'src="{expected}"' in readme, f"{locale} README must embed {expected}"
    for diagram in FEATURE_DIAGRAMS:
        if diagram == "phase-gate":
            continue
        assert f"{diagram}.svg" not in readme, (
            f"{locale} README must link to the {diagram} guide instead of embedding it"
        )
    assert "tui.png" not in readme, f"{locale} README must not embed the TUI screenshot"


@pytest.mark.parametrize("guide,diagram", GUIDE_DIAGRAMS.items())
@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_guides_embed_locale_diagram(locale: str, guide: str, diagram: str) -> None:
    text = DOCS_BY_LOCALE[locale](guide).read_text(encoding="utf-8")
    expected = (
        f"assets/diagrams/{diagram}.svg"
        if locale == "en"
        else f"../assets/diagrams/{locale}/{diagram}.svg"
    )
    assert f'src="{expected}"' in text, f"{locale} {guide} guide must embed {expected}"


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_usage_guides_embed_tui_screenshot(locale: str) -> None:
    text = DOCS_BY_LOCALE[locale]("usage").read_text(encoding="utf-8")
    expected = "assets/tui.png" if locale == "en" else "../assets/tui.png"
    assert f'src="{expected}"' in text, f"{locale} usage guide must embed {expected}"


@pytest.mark.parametrize("path", [*README_BY_LOCALE.values(), *(
    DOCS_BY_LOCALE[locale](guide)
    for locale in ("en", "es", "pt")
    for guide in GUIDES
)])
def test_relative_markdown_links_resolve(path: Path) -> None:
    if not path.exists():
        pytest.fail(f"missing file: {path.relative_to(ROOT)}")
    text = path.read_text(encoding="utf-8")
    broken: list[str] = []
    for target in _local_targets(text):
        candidate = (path.parent / target).resolve()
        if not candidate.exists():
            broken.append(target)
    assert not broken, f"broken links in {path.relative_to(ROOT)}: {broken}"
