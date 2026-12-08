"""Poseidón ICM Workspace Export + Obsidian Mirror (US-004).

Zero-token, zero-network file operations only.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from poseidon.exceptions import PoseidonError
from poseidon.utils import log_event

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MANIFEST_VERSION = 1
EXPORT_MODES = ("none", "icm", "obsidian")

# Destination folder mapping from source globs
GLOB_DESTINATIONS: dict[str, str] = {
    "specs/*.spec.md": "01-specs",
    "specs/*.audit.*.md": "02-audits",
    "specs/*.drift.*.md": "03-drifts",
    "docs/context/*.md": "00-context",
    "templates/*.md": "_templates",
}

# Content globs (exclude support-only templates)
CONTENT_GLOBS = [
    "specs/*.spec.md",
    "specs/*.audit.*.md",
    "specs/*.drift.*.md",
    "docs/context/*.md",
]

# Scaffold-once files (never overwritten)
SCAFFOLD_ONCE = {
    "AGENTS.md",
    "00-context/CONTEXT.md",
    "01-specs/CONTEXT.md",
    "02-audits/CONTEXT.md",
    "03-drifts/CONTEXT.md",
    "_templates/README.md",
    "_tools/README.md",
}

# Always-regenerated files
ALWAYS_REGENERATED = {
    "00-context/index.md",
    "01-specs/index.md",
    "02-audits/index.md",
    "03-drifts/index.md",
}

# Known workspace paths (owned set for unowned detection)
KNOWN_WORKSPACE_PATHS = SCAFFOLD_ONCE | ALWAYS_REGENERATED | {".poseidon-export.json"}

# CONTEXT.md static sentences per folder
CONTEXT_SENTENCES: dict[str, dict[str, str]] = {
    "00-context": {
        "Purpose": "Mirror of docs/context artifacts.",
        "Inputs": "docs/context/*.md.",
        "Outputs": "index.md links every artifact in this folder.",
        "Check": "Run poseidon workspace check.",
    },
    "01-specs": {
        "Purpose": "Mirror of specs artifacts.",
        "Inputs": "specs/*.spec.md.",
        "Outputs": "index.md links every artifact in this folder.",
        "Check": "Run poseidon workspace check.",
    },
    "02-audits": {
        "Purpose": "Mirror of audits artifacts.",
        "Inputs": "specs/*.audit.*.md.",
        "Outputs": "index.md links every artifact in this folder.",
        "Check": "Run poseidon workspace check.",
    },
    "03-drifts": {
        "Purpose": "Mirror of drifts artifacts.",
        "Inputs": "specs/*.drift.*.md.",
        "Outputs": "index.md links every artifact in this folder.",
        "Check": "Run poseidon workspace check.",
    },
}

# AGENTS.md table rows (order matters)
AGENTS_TABLE_ROWS = [
    ("00-context", "[00-context/CONTEXT.md](00-context/CONTEXT.md)"),
    ("01-specs", "[01-specs/CONTEXT.md](01-specs/CONTEXT.md)"),
    ("02-audits", "[02-audits/CONTEXT.md](02-audits/CONTEXT.md)"),
    ("03-drifts", "[03-drifts/CONTEXT.md](03-drifts/CONTEXT.md)"),
    ("_templates", "[_templates/README.md](_templates/README.md)"),
    ("_tools", "[_tools/README.md](_tools/README.md)"),
]


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WorkspaceConfig:
    """Validated workspace configuration."""

    export: str  # none|icm|obsidian
    root: Path | None
    auto: bool

    @staticmethod
    def normalize(raw: dict[str, Any] | None, repo_root: Path | None = None) -> WorkspaceConfig:
        """Normalize raw config dict to WorkspaceConfig with defaults."""
        if not raw:
            return WorkspaceConfig(export="none", root=None, auto=False)

        export = raw.get("export", "none")
        if export not in EXPORT_MODES:
            raise ValueError(f"workspace.export must be one of {EXPORT_MODES}, got: {export}")

        auto = raw.get("auto", False)
        if not isinstance(auto, bool):
            raise ValueError(f"workspace.auto must be boolean, got: {type(auto).__name__}")

        root_raw = raw.get("root")
        if export != "none":
            if not root_raw:
                raise ValueError("workspace.root is required when export != none")
            root = Path(root_raw).expanduser()
            if not root.is_absolute():
                raise ValueError(
                    f"workspace.root must be absolute or ~-prefixed, got: {root_raw}"
                )
            # Check root overlap with repo_root if provided
            if repo_root is not None:
                root_resolved = root.resolve()
                repo_resolved = repo_root.resolve()
                if _roots_overlap(root_resolved, repo_resolved):
                    raise ValueError(
                        f"workspace.root overlaps repo_root: "
                        f"{root_resolved} vs {repo_resolved}"
                    )
        else:
            root = None

        if auto and export == "none":
            raise ValueError("workspace.auto: true requires export != none")

        # Check for unknown keys
        known = {"export", "root", "auto"}
        unknown = set(raw.keys()) - known
        if unknown:
            raise ValueError(f"workspace unknown keys: {sorted(unknown)}")

        return WorkspaceConfig(export=export, root=root, auto=auto)


@dataclass
class ExportStats:
    """Statistics from an export run."""

    copied: int = 0
    skipped_scaffold: int = 0
    regenerated_index: int = 0
    stale_dropped: int = 0
    scaffold_skips: list[str] = field(default_factory=list)
    stale_skipped: list[str] = field(default_factory=list)
    unmapped_links: list[str] = field(default_factory=list)
    omitted_links: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def _repo_root() -> Path:
    """Return the repository root (project root)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent.resolve()
    return Path.cwd().resolve()


def _normalize_posix(path: Path) -> str:
    """Normalize path to POSIX separators for sorting and manifest keys."""
    return path.as_posix()


def _sha256_file(path: Path) -> str:
    """Return lowercase hex SHA-256 of file contents."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _percent_encode_path(path: str) -> str:
    """Percent-encode every UTF-8 byte outside RFC 3986 unreserved + /."""
    return urllib.parse.quote(path, safe="-._~")


def _roots_overlap(root: Path, repo: Path) -> bool:
    """Check if root overlaps repo in any of three ways: equal, ancestor, descendant."""
    try:
        root.relative_to(repo)
        return True
    except ValueError:
        pass
    try:
        repo.relative_to(root)
        return True
    except ValueError:
        pass
    return False


def _ensure_inside_root(path: Path, root: Path) -> Path:
    """Resolve path and ensure it's inside root; raise PoseidonError if not."""
    try:
        resolved = path.resolve()
        root_resolved = root.resolve()
        resolved.relative_to(root_resolved)
        return resolved
    except (ValueError, OSError) as e:
        raise PoseidonError(f"path safety: {path} resolves outside root {root}: {e}") from e


def _atomic_write(path: Path, content: str, root: Path | None = None) -> None:
    """Write content atomically via temp file + os.replace.

    When ``root`` is provided, the destination must resolve inside it.
    """
    if root is not None:
        path = _ensure_inside_root(path, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(content, encoding="utf-8", newline="\n")
        os.replace(temp, path)
    except OSError as e:
        if temp.exists():
            temp.unlink(missing_ok=True)
        raise PoseidonError(f"atomic write failed for {path}: {e}") from e


def _read_manifest(root: Path) -> dict[str, Any] | None:
    """Read and validate .poseidon-export.json manifest."""
    manifest_path = root / ".poseidon-export.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PoseidonError(f"manifest: invalid schema - not valid JSON: {e}") from e

    if not isinstance(data, dict):
        raise PoseidonError("manifest: invalid schema - not a JSON object")

    if set(data.keys()) != {"version", "export", "files"}:
        raise PoseidonError(
            "manifest: invalid schema - expected exactly version, export, files"
        )

    version = data.get("version")
    if type(version) is not int or version != MANIFEST_VERSION:
        raise PoseidonError(
            f"manifest: unsupported version {version} (expected {MANIFEST_VERSION}); "
            "delete the manifest to regenerate"
        )

    export = data.get("export")
    if export not in ("icm", "obsidian"):
        raise PoseidonError(
            "manifest: invalid schema - export must be icm|obsidian, "
            f"got: {export}"
        )

    files = data.get("files")
    if not isinstance(files, dict):
        raise PoseidonError("manifest: invalid schema - files must be an object")

    for k, v in files.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise PoseidonError(
                "manifest: invalid schema - files must map strings to strings"
            )

    return data


# ---------------------------------------------------------------------------
# Scaffold generation
# ---------------------------------------------------------------------------

def _generate_agents_md(root: Path, repo_root: Path) -> str:
    """Generate AGENTS.md content."""
    lines = [
        "> Generated mirror — edit canonical repo artifacts, not this folder.",
        "",
        "| Folder | Entry |",
        "|---|---|",
    ]
    for folder, entry in AGENTS_TABLE_ROWS:
        lines.append(f"| {folder} | {entry} |")
    lines.append("")
    lines.append("Read AGENTS.md → CONTEXT.md → index.md → artifact (≤3 edges).")
    return "\n".join(lines) + "\n"


def _generate_context_md(folder: str) -> str:
    """Generate CONTEXT.md content for a numbered folder."""
    s = CONTEXT_SENTENCES[folder]
    lines = [
        f"# {folder} Context",
        "",
        "## Purpose",
        s["Purpose"],
        "",
        "## Inputs",
        s["Inputs"],
        "",
        "## Outputs",
        s["Outputs"],
        "",
        "## Check",
        s["Check"],
        "",
        "[index](index.md) · [AGENTS](../AGENTS.md)",
    ]
    return "\n".join(lines) + "\n"


def _generate_index_md(folder: str, artifacts: list[Path]) -> str:
    """Generate index.md content for a numbered folder."""
    lines = [f"# {folder} index", ""]
    sorted_artifacts = sorted(artifacts, key=lambda p: p.name)
    for artifact in sorted_artifacts:
        encoded = _percent_encode_path(artifact.name)
        lines.append(f"- [{artifact.name}]({encoded})")
    return "\n".join(lines) + "\n"


def _generate_templates_readme() -> str:
    return "# Templates\n\nCopied templates from the canonical `templates/` directory live here.\n"


def _generate_tools_readme() -> str:
    return (
        "# Tools\n\n"
        "This folder contains scaffold-only documentation for "
        "`init`, `export`, and `check` commands.\n"
    )


# ---------------------------------------------------------------------------
# Link rewriting (AC-4, AC-5)
# ---------------------------------------------------------------------------

_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")


def _rewrite_links_icm(
    content: str,
    source_rel: Path,
    dest_map: dict[str, Path],
    repo_root: Path,
    mode: str,
) -> tuple[str, list[str], list[str]]:
    """Rewrite Markdown links for ICM mode. Returns (new_content, unmapped, omitted)."""
    unmapped = []
    omitted = []
    source_posix = _normalize_posix(source_rel)

    lines = content.splitlines(keepends=True)

    # Never rewrite links inside YAML frontmatter; only the drift audit_path
    # value is rewritten, by _rewrite_audit_path, before this function runs.
    frontmatter_end = None
    if lines and lines[0].strip() == "---":
        frontmatter_end = len(lines) - 1
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                frontmatter_end = index
                break

    current_line = 0

    def replace(match: re.Match) -> str:
        label = match.group(1)
        target = match.group(2)

        if match.start() > 0 and match.string[match.start() - 1] == "!":
            return match.group(0)
        if target.startswith(("http://", "https://", "#", "mailto:")):
            return match.group(0)

        decoded = urllib.parse.unquote(target)
        source_abs = repo_root / source_rel
        target_path = (source_abs.parent / decoded).resolve()

        try:
            target_rel = target_path.relative_to(repo_root)
        except ValueError:
            target_rel = target_path
        target_posix = _normalize_posix(target_rel)
        if target_posix in dest_map:
            dest_target = dest_map[target_posix]
            dest_source = dest_map.get(_normalize_posix(source_rel))
            if dest_source is not None:
                rel = posixpath.relpath(
                    _normalize_posix(dest_target),
                    posixpath.dirname(_normalize_posix(dest_source)),
                )
                if rel.startswith("./"):
                    rel = rel[2:]
                encoded = _percent_encode_path(rel)
                return f"[{label}]({encoded})"

        if not label:
            omitted.append(f"{source_posix}:{current_line} -> {target}")
            return match.group(0)
        unmapped.append(f"{source_posix}:{current_line} -> {target}")
        return label

    out: list[str] = []
    in_fence = False
    for index, line in enumerate(lines):
        current_line = index + 1
        if frontmatter_end is not None and index <= frontmatter_end:
            out.append(line)
            continue

        fence_count = line.count("```") + line.count("~~~")
        if in_fence:
            if fence_count % 2 == 1:
                in_fence = False
            out.append(line)
            continue
        if fence_count:
            if fence_count % 2 == 1:
                in_fence = True
            out.append(line)
            continue

        parts = re.split(r"(`[^`]*`)", line)
        for part_index in range(0, len(parts), 2):
            parts[part_index] = _LINK_RE.sub(replace, parts[part_index])
        out.append("".join(parts))

    return "".join(out), unmapped, omitted



# ---------------------------------------------------------------------------
# Bounded context token extraction (AC-4)
# ---------------------------------------------------------------------------

_CONTEXT_TOKEN_RE = re.compile(
    r"(?:`([^`]+)`|\(([^)]+)\)|(docs/context/[A-Za-z0-9._-]+))"
)


def _extract_context_tokens_with_lines(body: str) -> list[tuple[int, str]]:
    """Extract (1-based line, valid docs/context/ token) in first-occurrence order."""
    tokens: list[tuple[int, str]] = []
    seen = set()
    for line_num, line in enumerate(body.splitlines(), 1):
        stripped = line.strip()
        if not stripped.startswith("**Bounded context:**"):
            continue
        content = stripped[len("**Bounded context:**"):].strip()
        for match in _CONTEXT_TOKEN_RE.finditer(content):
            token = match.group(1) or match.group(2) or match.group(3)
            if not token:
                continue
            if not token.startswith("docs/context/"):
                continue
            rest = token[len("docs/context/"):]
            if "/" in rest or not rest:
                continue
            if not rest.endswith(".md"):
                rest += ".md"
            normalized = f"docs/context/{rest}"
            if normalized not in seen:
                seen.add(normalized)
                tokens.append((line_num, normalized))
    return tokens


def _extract_context_tokens(body: str) -> list[str]:
    """Extract valid docs/context/ tokens from **Bounded context:** lines."""
    return [token for _line, token in _extract_context_tokens_with_lines(body)]


# ---------------------------------------------------------------------------
# Relations generation (AC-4, AC-5)
# ---------------------------------------------------------------------------

def _generate_relations_icm(
    source_name: str,
    source_content: str,
    source_rel: Path,
    dest_map: dict[str, Path],
    all_specs: dict[str, Path],
    all_audits: dict[str, Path],
    all_drifts: dict[str, Path],
    audit_path: str | None = None,
) -> tuple[str, list[str], list[str]]:
    """Generate ## Relations section for ICM mode."""
    relations = []
    omitted = []
    source_posix = _normalize_posix(source_rel)

    if source_name.endswith(".spec.md"):
        tokens = _extract_context_tokens_with_lines(source_content)
        for line_num, token in tokens:
            target_name = token[len("docs/context/"):]
            context_dest = dest_map.get(f"docs/context/{target_name}")
            if context_dest:
                rel = posixpath.relpath(
                    _normalize_posix(context_dest),
                    posixpath.dirname(_normalize_posix(dest_map[_normalize_posix(source_rel)])),
                )
                if rel.startswith("./"):
                    rel = rel[2:]
                relations.append(f"- [{target_name}]({_percent_encode_path(rel)})")
            else:
                omitted.append(f"{source_posix}:{line_num} -> {target_name}")

    elif source_name.endswith(".audit.md") or ".audit." in source_name:
        stem = source_name.split(".audit.", 1)[0]
        spec_name = f"{stem}.spec.md"
        if spec_name in all_specs:
            spec_dest = dest_map.get(f"specs/{spec_name}")
            if spec_dest:
                rel = posixpath.relpath(
                    _normalize_posix(spec_dest),
                    posixpath.dirname(_normalize_posix(dest_map[_normalize_posix(source_rel)])),
                )
                if rel.startswith("./"):
                    rel = rel[2:]
                relations.append(f"- [{spec_name}]({_percent_encode_path(rel)})")
            else:
                omitted.append(f"{source_posix}:1 -> {spec_name}")

    elif source_name.endswith(".drift.md") or ".drift." in source_name:
        stem = source_name.split(".drift.", 1)[0]
        spec_name = f"{stem}.spec.md"
        if spec_name in all_specs:
            spec_dest = dest_map.get(f"specs/{spec_name}")
            if spec_dest:
                rel = posixpath.relpath(
                    _normalize_posix(spec_dest),
                    posixpath.dirname(_normalize_posix(dest_map[_normalize_posix(source_rel)])),
                )
                if rel.startswith("./"):
                    rel = rel[2:]
                relations.append(f"- [{spec_name}]({_percent_encode_path(rel)})")
            else:
                omitted.append(f"{source_posix}:1 -> {spec_name}")

        if audit_path:
            audit_name = Path(audit_path).name
            if audit_name in all_audits:
                audit_dest = dest_map.get(f"specs/{audit_name}")
                if audit_dest:
                    rel = posixpath.relpath(
                        _normalize_posix(audit_dest),
                        posixpath.dirname(_normalize_posix(dest_map[_normalize_posix(source_rel)])),
                    )
                    if rel.startswith("./"):
                        rel = rel[2:]
                    relations.append(f"- [{audit_name}]({_percent_encode_path(rel)})")
                else:
                    omitted.append(f"{source_posix}:1 -> {audit_path}")
            else:
                omitted.append(f"{source_posix}:1 -> {audit_path}")

    if not relations:
        return "", omitted, []

    section = "## Relations\n\n" + "\n".join(relations) + "\n"
    return section, omitted, []


def _generate_relations_obsidian(
    source_name: str,
    source_content: str,
    source_rel: Path,
    dest_map: dict[str, Path],
    all_specs: dict[str, Path],
    all_audits: dict[str, Path],
    all_drifts: dict[str, Path],
    audit_path: str | None = None,
) -> tuple[str, list[str], list[str]]:
    """Generate ## Relations section for Obsidian mode with path-qualified wikilinks."""
    relations = []
    omitted = []
    source_posix = _normalize_posix(source_rel)

    def add_wikilink(
        folder: str, name: str, alias: str | None = None, line_num: int = 1
    ) -> bool:
        if "#" in name:
            omitted.append(f"{source_posix}:{line_num} -> {name}")
            return False
        display = alias or name
        if any(c in display for c in "|[]"):
            display = None
        wikilink = f"[[{folder}/{name}]]" if display is None else f"[[{folder}/{name}|{display}]]"
        relations.append(f"- {wikilink}")
        return True

    if source_name.endswith(".spec.md"):
        tokens = _extract_context_tokens_with_lines(source_content)
        for line_num, token in tokens:
            target_name = token[len("docs/context/"):]
            context_dest = dest_map.get(f"docs/context/{target_name}")
            if context_dest:
                add_wikilink(
                    "00-context",
                    target_name.removesuffix(".md"),
                    target_name.removesuffix(".md"),
                    line_num,
                )
            else:
                omitted.append(f"{source_posix}:{line_num} -> {target_name}")

    elif source_name.endswith(".audit.md") or ".audit." in source_name:
        stem = source_name.split(".audit.", 1)[0]
        spec_name = f"{stem}.spec.md"
        if spec_name in all_specs:
            add_wikilink(
                "01-specs",
                spec_name.removesuffix(".md"),
                spec_name.removesuffix(".md"),
            )
        else:
            omitted.append(f"{source_posix}:1 -> {spec_name}")

    elif source_name.endswith(".drift.md") or ".drift." in source_name:
        stem = source_name.split(".drift.", 1)[0]
        spec_name = f"{stem}.spec.md"
        if spec_name in all_specs:
            add_wikilink(
                "01-specs",
                spec_name.removesuffix(".md"),
                spec_name.removesuffix(".md"),
            )
        else:
            omitted.append(f"{source_posix}:1 -> {spec_name}")

        if audit_path:
            audit_name = Path(audit_path).name
            if audit_name in all_audits:
                add_wikilink(
                    "02-audits",
                    audit_name.removesuffix(".md"),
                    audit_name.removesuffix(".md"),
                )
            else:
                omitted.append(f"{source_posix}:1 -> {audit_path}")

    if not relations:
        return "", omitted, []

    section = "## Relations\n\n" + "\n".join(relations) + "\n"
    return section, omitted, []


_RELATIONS_HEADING_RE = re.compile(r"(?m)^## Relations\s*$")


def _apply_relations_section(content: str, section: str) -> str:
    """Append or replace the single ## Relations section."""
    matches = list(_RELATIONS_HEADING_RE.finditer(content))
    if len(matches) > 1:
        raise PoseidonError("multiple ## Relations headings")

    if matches:
        start = matches[0].start()
        rest = content[matches[0].end():]
        next_heading = re.search(r"(?m)^## ", rest)
        end = matches[0].end() + next_heading.start() if next_heading else len(content)
        replacement = section or "## Relations\n"
        tail = content[end:]
        if not tail:
            return content[:start] + replacement
        return content[:start] + replacement + "\n" + tail

    if not section:
        return content
    return content.rstrip("\n") + "\n\n" + section


def _rewrite_audit_path(
    content: str,
    source_rel: Path,
    dest_map: dict[str, Path],
) -> tuple[str, str | None, list[str]]:
    """Rewrite drift frontmatter audit_path. Returns (content, mapped_value, unmapped)."""
    source_posix = _normalize_posix(source_rel)
    lines = content.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return content, None, []

    for index in range(1, len(lines)):
        line = lines[index]
        if line.strip() == "---":
            break
        match = re.match(r"^(\s*audit_path:\s*)(.*?)(\s*)$", line.rstrip("\r\n"))
        if not match:
            continue
        raw_value = match.group(2).strip().strip('"').strip("'")
        key = _normalize_posix(Path(raw_value))
        if key not in dest_map:
            return content, raw_value, [f"{source_posix}:{index + 1} -> {raw_value}"]

        source_dest = dest_map.get(_normalize_posix(source_rel))
        if source_dest is None:
            return content, raw_value, [f"{source_posix}:{index + 1} -> {raw_value}"]

        rel = posixpath.relpath(
            _normalize_posix(dest_map[key]),
            posixpath.dirname(_normalize_posix(source_dest)),
        )
        if rel.startswith("./"):
            rel = rel[2:]
        ending = line[len(line.rstrip("\r\n")):]
        value_raw = match.group(2)
        quote = (
            '"'
            if value_raw.startswith('"') and value_raw.endswith('"')
            else "'"
            if value_raw.startswith("'") and value_raw.endswith("'")
            else ""
        )
        lines[index] = (
            f"{match.group(1)}{quote}{rel}{quote}{match.group(3)}{ending}"
        )
        return "".join(lines), raw_value, []

    return content, None, []


def _iter_links(content: str) -> list[tuple[int, str, str]]:
    """Yield (line_number, label, target) for inline Markdown links outside code/images."""
    links: list[tuple[int, str, str]] = []
    in_fence = False
    for line_num, line in enumerate(content.splitlines(), 1):
        fence_count = line.count("```") + line.count("~~~")
        if in_fence:
            if fence_count % 2 == 1:
                in_fence = False
            continue
        if fence_count:
            if fence_count % 2 == 1:
                in_fence = True
            continue

        cleaned = re.sub(r"`[^`]*`", "", line)
        for match in _LINK_RE.finditer(cleaned):
            if match.start() > 0 and cleaned[match.start() - 1] == "!":
                continue
            links.append((line_num, match.group(1), match.group(2)))
    return links


def _iter_wikilinks(content: str) -> list[tuple[int, str]]:
    """Yield (line_number, target) for wikilinks outside code."""
    wikilink_re = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")
    found: list[tuple[int, str]] = []
    in_fence = False
    for line_num, line in enumerate(content.splitlines(), 1):
        fence_count = line.count("```") + line.count("~~~")
        if in_fence:
            if fence_count % 2 == 1:
                in_fence = False
            continue
        if fence_count:
            if fence_count % 2 == 1:
                in_fence = True
            continue

        cleaned = re.sub(r"`[^`]*`", "", line)
        for match in wikilink_re.finditer(cleaned):
            found.append((line_num, match.group(1)))
    return found


class WorkspaceManager:
    """Manage ICM/Obsidian workspace export."""

    def __init__(self, config: WorkspaceConfig, repo_root: Path | None = None):
        self.config = config
        self.repo_root = repo_root or _repo_root()
        self.root = config.root
        if self.root:
            self.root = self.root.resolve()
            if _roots_overlap(self.root, self.repo_root):
                raise PoseidonError(
                    f"workspace.root overlaps repo_root: {self.root} vs {self.repo_root}"
                )

    def init(self) -> ExportStats:
        """Create workspace scaffold."""
        if self.config.export == "none":
            return ExportStats()

        if not self.root:
            raise PoseidonError("workspace.root not configured")

        if self.root.exists() and not self.root.is_dir():
            raise PoseidonError("root: not a directory")

        self.root.mkdir(parents=True, exist_ok=True)
        self._check_scaffold_state()

        stats = ExportStats()
        self._write_scaffold_once(
            "AGENTS.md", _generate_agents_md(self.root, self.repo_root), stats
        )

        for folder in ("00-context", "01-specs", "02-audits", "03-drifts"):
            folder_path = self.root / folder
            folder_path.mkdir(parents=True, exist_ok=True)

            self._write_scaffold_once(
                f"{folder}/CONTEXT.md", _generate_context_md(folder), stats
            )

            index_path = folder_path / "index.md"
            _atomic_write(index_path, _generate_index_md(folder, []), root=self.root)
            stats.regenerated_index += 1

        templates_dir = self.root / "_templates"
        templates_dir.mkdir(parents=True, exist_ok=True)
        self._write_scaffold_once(
            "_templates/README.md", _generate_templates_readme(), stats
        )

        tools_dir = self.root / "_tools"
        tools_dir.mkdir(parents=True, exist_ok=True)
        self._write_scaffold_once(
            "_tools/README.md", _generate_tools_readme(), stats
        )

        return stats

    def _check_scaffold_state(self) -> None:
        """Reject scaffold paths already occupied by the wrong kind of entry."""
        for folder in (
            "00-context",
            "01-specs",
            "02-audits",
            "03-drifts",
            "_templates",
            "_tools",
        ):
            path = self.root / folder
            if path.exists() and not path.is_dir():
                raise PoseidonError(
                    f"collision: {folder} (file exists where directory expected)"
                )
        for rel in KNOWN_WORKSPACE_PATHS:
            path = self.root / rel
            if path.exists() and not path.is_file():
                raise PoseidonError(f"collision: {rel} (not a regular file)")

    def _write_scaffold_once(
        self, rel: str, content: str, stats: ExportStats
    ) -> None:
        """Write a scaffold file only when absent; report differing survivors."""
        path = self.root / rel
        if path.exists():
            stats.skipped_scaffold += 1
            try:
                same = (
                    path.is_file()
                    and path.read_text(encoding="utf-8") == content
                )
            except (OSError, UnicodeDecodeError):
                same = False
            if not same:
                stats.scaffold_skips.append(f"{rel} (content differs)")
            return
        _atomic_write(path, content, root=self.root)

    def export(self, force: bool = False) -> ExportStats:
        """Export canonical artifacts to workspace."""
        if self.config.export == "none":
            return ExportStats()

        if not self.root:
            raise PoseidonError("workspace.root not configured")

        if self.root.exists() and not self.root.is_dir():
            raise PoseidonError("root: not a directory")

        dest_map: dict[str, Path] = {}
        all_specs: dict[str, Path] = {}
        all_audits: dict[str, Path] = {}
        all_drifts: dict[str, Path] = {}
        all_context: dict[str, Path] = {}
        all_templates: dict[str, Path] = {}

        repo = self.repo_root
        for glob, dest_folder in GLOB_DESTINATIONS.items():
            sources = sorted(
                (src for src in repo.glob(glob) if src.is_file()),
                key=lambda p: _normalize_posix(p.relative_to(repo)),
            )
            for src in sources:
                src_posix = _normalize_posix(src.relative_to(repo))
                dest = self.root / dest_folder / src.name
                dest_map[src_posix] = dest
                if glob == "specs/*.spec.md":
                    all_specs[src.name] = dest
                elif glob == "specs/*.audit.*.md":
                    all_audits[src.name] = dest
                elif glob == "specs/*.drift.*.md":
                    all_drifts[src.name] = dest
                elif glob == "docs/context/*.md":
                    all_context[src.name] = dest
                elif glob == "templates/*.md":
                    all_templates[src.name] = dest

        # Validate everything before writing anything (AC-3/AC-4). Ownership
        # is checked first so an unowned symlink is reported as ``unowned``
        # (the spec's force rules depend on that classification); collision
        # only applies to owned destinations, such as a manifest file that was
        # replaced by a symlink after a previous export.
        self._check_scaffold_state()
        prev_manifest = _read_manifest(self.root)
        prev_files = prev_manifest.get("files", {}) if prev_manifest else {}
        self._check_unowned(dest_map, prev_files, force)
        self._check_collisions(dest_map)
        self._check_relations_headings(dest_map)

        init_stats = self.init()
        stats = ExportStats(
            skipped_scaffold=init_stats.skipped_scaffold,
            scaffold_skips=list(init_stats.scaffold_skips),
        )
        new_files: dict[str, str] = {}

        for src_posix, dest in dest_map.items():
            src = repo / src_posix
            rel_dest = _normalize_posix(dest.relative_to(self.root))

            if rel_dest in ALWAYS_REGENERATED:
                continue

            self._copy_content_file(
                src,
                dest,
                new_files,
                stats,
                dest_map,
                all_specs,
                all_audits,
                all_drifts,
            )

        self._regenerate_indexes(dest_map, new_files, stats)
        self._add_scaffold_hashes(new_files)
        self._handle_stale(prev_files, new_files, stats)
        self._write_manifest(new_files)

        return stats

    def _check_collisions(self, dest_map: dict[str, Path]) -> None:
        seen: dict[Path, str] = {}
        for src_posix, dest in dest_map.items():
            if dest in seen:
                raise PoseidonError(
                    f"collision: {_normalize_posix(dest.relative_to(self.root))} "
                    f"(from {seen[dest]} and {src_posix})"
                )
            if dest.is_symlink():
                raise PoseidonError(
                    f"collision: {_normalize_posix(dest.relative_to(self.root))} "
                    "(symlink destination)"
                )
            seen[dest] = src_posix

        for scaffold in KNOWN_WORKSPACE_PATHS:
            scaffold_path = self.root / scaffold
            if scaffold_path in seen:
                raise PoseidonError(
                    f"collision: {scaffold} (from {seen[scaffold_path]})"
                )

    def _check_relations_headings(self, dest_map: dict[str, Path]) -> None:
        for src_posix in dest_map:
            src = self.repo_root / src_posix
            try:
                content = src.read_text(encoding="utf-8")
            except OSError:
                continue
            if len(_RELATIONS_HEADING_RE.findall(content)) > 1:
                raise PoseidonError(
                    f"multiple ## Relations headings in {src_posix}"
                )


    def _check_unowned(
        self, dest_map: dict[str, Path], prev_files: dict[str, str], force: bool
    ) -> None:
        owned = set(prev_files.keys()) | KNOWN_WORKSPACE_PATHS
        unowned = []

        for dest in dest_map.values():
            rel = _normalize_posix(dest.relative_to(self.root))
            if rel in owned:
                continue
            if not (dest.exists() or dest.is_symlink()):
                continue
            try:
                resolved = dest.resolve()
                root_resolved = self.root.resolve()
                resolved.relative_to(root_resolved)
                if dest.is_symlink() or not dest.is_file():
                    unowned.append(f"{rel} (not a regular file)")
                else:
                    unowned.append(rel)
            except ValueError:
                unowned.append(f"{rel} (outside root)")

        if unowned and not force:
            raise PoseidonError("\n".join(f"unowned: {u}" for u in unowned))

        if force:
            for u in unowned:
                if "(not a regular file)" in u or "(outside root)" in u:
                    raise PoseidonError(f"unowned: {u} (cannot force overwrite)")

    def _copy_content_file(
        self,
        src: Path,
        dest: Path,
        new_files: dict[str, str],
        stats: ExportStats,
        dest_map: dict[str, Path],
        all_specs: dict[str, Path],
        all_audits: dict[str, Path],
        all_drifts: dict[str, Path],
    ) -> None:
        rel = _normalize_posix(dest.relative_to(self.root))
        source_rel = src.relative_to(self.repo_root)
        content = src.read_text(encoding="utf-8")

        content, audit_path, unmapped_audit = _rewrite_audit_path(
            content, source_rel, dest_map
        )
        stats.unmapped_links.extend(unmapped_audit)

        if self.config.export in ("icm", "obsidian"):
            content, unmapped, omitted = _rewrite_links_icm(
                content, source_rel, dest_map, self.repo_root, self.config.export
            )
            stats.unmapped_links.extend(unmapped)
            stats.omitted_links.extend(omitted)

        generator = (
            _generate_relations_obsidian
            if self.config.export == "obsidian"
            else _generate_relations_icm
        )
        section, omitted, _ = generator(
            src.name,
            content,
            source_rel,
            dest_map,
            all_specs,
            all_audits,
            all_drifts,
            audit_path,
        )
        stats.omitted_links.extend(omitted)
        content = _apply_relations_section(content, section)

        _atomic_write(dest, content, root=self.root)
        new_files[rel] = _sha256_file(dest)
        stats.copied += 1

    def _regenerate_indexes(
        self,
        dest_map: dict[str, Path],
        new_files: dict[str, str],
        stats: ExportStats,
    ) -> None:
        folder_artifacts: dict[str, list[Path]] = {
            f: [] for f in ("00-context", "01-specs", "02-audits", "03-drifts")
        }
        for _src_posix, dest in dest_map.items():
            rel = _normalize_posix(dest.relative_to(self.root))
            for folder in folder_artifacts:
                if (
                    rel.startswith(f"{folder}/")
                    and rel not in SCAFFOLD_ONCE
                    and rel not in ALWAYS_REGENERATED
                ):
                    folder_artifacts[folder].append(dest)

        for folder, artifacts in folder_artifacts.items():
            index_path = self.root / folder / "index.md"
            content = _generate_index_md(folder, artifacts)
            _atomic_write(index_path, content, root=self.root)
            rel = _normalize_posix(index_path.relative_to(self.root))
            new_files[rel] = _sha256_file(index_path)
            stats.regenerated_index += 1

    def _add_scaffold_hashes(self, new_files: dict[str, str]) -> None:
        for rel in KNOWN_WORKSPACE_PATHS:
            if rel == ".poseidon-export.json":
                continue
            path = self.root / rel
            if path.is_file() and not path.is_symlink():
                new_files[rel] = _sha256_file(path)

    def _handle_stale(
        self,
        prev_files: dict[str, str],
        new_files: dict[str, str],
        stats: ExportStats,
    ) -> None:
        stale = set(prev_files.keys()) - set(new_files.keys())
        for rel in stale:
            path = self.root / rel
            if not path.exists():
                stats.stale_dropped += 1
                stats.stale_skipped.append(f"{rel} (missing)")
                continue
            if not path.is_file() or path.is_symlink():
                stats.stale_skipped.append(f"{rel} (not a regular file)")
                continue
            try:
                resolved = path.resolve()
                root_resolved = self.root.resolve()
                resolved.relative_to(root_resolved)
            except ValueError:
                stats.stale_skipped.append(f"{rel} (outside root)")
                continue

            current_hash = _sha256_file(path)
            if current_hash != prev_files[rel]:
                stats.stale_skipped.append(f"{rel} (modified)")
            else:
                path.unlink()
                stats.stale_dropped += 1
                stats.stale_skipped.append(f"{rel} (deleted)")

    def _write_manifest(self, files: dict[str, str]) -> None:
        manifest = {
            "version": MANIFEST_VERSION,
            "export": self.config.export,
            "files": dict(sorted(files.items())),
        }
        manifest_path = self.root / ".poseidon-export.json"
        _atomic_write(
            manifest_path,
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            root=self.root,
        )

    def check(self) -> list[str]:
        """Validate workspace links and structure. Returns list of errors (empty = success)."""
        if not self.root:
            return ["root: missing"]
        if not self.root.exists():
            return ["root: missing"]
        if not self.root.is_dir():
            return ["root: not a directory"]

        errors = []

        manifest = _read_manifest(self.root)
        if not manifest:
            # No manifest yet (e.g., after init but before export) - default to icm mode
            export_mode = "icm"
        else:
            export_mode = manifest.get("export", "icm")

        file_map: dict[str, Path] = {}
        artifact_files: set[Path] = set()

        for folder, patterns in (
            ("00-context", ("*.md",)),
            ("01-specs", ("*.spec.md",)),
            ("02-audits", ("*.audit.*.md",)),
            ("03-drifts", ("*.drift.*.md",)),
        ):
            folder_path = self.root / folder
            if not folder_path.is_dir():
                continue
            for pattern in patterns:
                for f in folder_path.glob(pattern):
                    if f.name in ("CONTEXT.md", "index.md"):
                        continue
                    artifact_files.add(f)

        for f in self.root.rglob("*"):
            if not f.is_file() or f.is_symlink():
                continue
            file_map[_normalize_posix(f.relative_to(self.root))] = f

        support_files = {
            self.root / "AGENTS.md",
            self.root / "_templates" / "README.md",
            self.root / "_tools" / "README.md",
        }
        # Support READMEs are traversed from AGENTS.md but are not artifacts.
        self._bfs_walk(artifact_files, support_files, errors)
        self._validate_links(file_map, export_mode, errors)

        return errors

    def _bfs_walk(
        self,
        artifact_files: set[Path],
        support_files: set[Path],
        errors: list[str],
    ) -> None:
        from collections import deque

        visited = set()
        queue = deque()

        agents = self.root / "AGENTS.md"
        if not agents.is_file():
            errors.append("orphan: AGENTS.md missing")
            return

        visited.add(agents)
        queue.append((agents, 0))

        depth_map: dict[Path, int] = {agents: 0}
        traversable = {"AGENTS.md", "CONTEXT.md", "index.md"}

        while queue:
            current, depth = queue.popleft()
            if depth > 3:
                continue

            if current.name not in traversable:
                continue

            try:
                content = current.read_text(encoding="utf-8")
            except OSError as e:
                errors.append(
                    f"io: {_normalize_posix(current.relative_to(self.root))} ({e})"
                )
                continue

            for _line_num, _label, target in _iter_links(content):
                if target.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                decoded = urllib.parse.unquote(target)
                target_path = (current.parent / decoded).resolve()

                try:
                    target_path.relative_to(self.root)
                except ValueError:
                    continue

                if target_path in visited:
                    continue

                visited.add(target_path)
                new_depth = depth + 1
                depth_map[target_path] = new_depth
                queue.append((target_path, new_depth))

        for artifact in artifact_files:
            if artifact not in depth_map:
                errors.append(
                    f"orphan: {_normalize_posix(artifact.relative_to(self.root))}"
                )
            elif depth_map[artifact] > 3:
                errors.append(
                    f"depth: {_normalize_posix(artifact.relative_to(self.root))}"
                )

    def _validate_links(
        self, file_map: dict[str, Path], export_mode: str, errors: list[str]
    ) -> None:
        for rel_name, path in file_map.items():
            if path.suffix != ".md":
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except OSError as e:
                errors.append(f"io: {rel_name} ({e})")
                continue

            for line_num, _label, target in _iter_links(content):
                if target.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                decoded = urllib.parse.unquote(target)
                target_path = (path.parent / decoded).resolve()

                try:
                    target_path.relative_to(self.root)
                except ValueError:
                    errors.append(f"broken: {rel_name}:{line_num} -> {target}")
                    continue

                if not target_path.is_file():
                    errors.append(f"broken: {rel_name}:{line_num} -> {target}")

            if path.suffix == ".md":
                self._validate_audit_path(path, rel_name, errors)

            if export_mode == "obsidian":
                for line_num, target in _iter_wikilinks(content):
                    self._validate_wikilink(
                        target, line_num, rel_name, file_map, errors
                    )

    def _validate_audit_path(
        self, path: Path, rel_name: str, errors: list[str]
    ) -> None:
        if ".drift." not in path.name:
            return
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as e:
            errors.append(f"io: {rel_name} ({e})")
            return

        in_frontmatter = False
        for line_num, line in enumerate(content.splitlines(), 1):
            stripped = line.strip()
            if line_num == 1 and stripped == "---":
                in_frontmatter = True
                continue
            if in_frontmatter and stripped == "---":
                break
            if not in_frontmatter:
                continue
            match = re.match(r"^\s*audit_path:\s*(.+?)\s*$", line)
            if not match:
                continue
            target = match.group(1).strip().strip('"').strip("'")
            target_path = (path.parent / urllib.parse.unquote(target)).resolve()
            try:
                target_path.relative_to(self.root)
            except ValueError:
                errors.append(f"broken: {rel_name}:{line_num} -> {target}")
                continue
            if not target_path.is_file():
                errors.append(f"broken: {rel_name}:{line_num} -> {target}")

    def _validate_wikilink(
        self,
        target: str,
        line_num: int,
        source_rel: str,
        file_map: dict[str, Path],
        errors: list[str],
    ) -> None:
        if "/" in target:
            folder, name = target.split("/", 1)
            if not name.endswith(".md"):
                name += ".md"
            key = f"{folder}/{name}"
            if key not in file_map:
                errors.append(f"broken: {source_rel}:{line_num} -> {target}")
            return

        if not target.endswith(".md"):
            target += ".md"
        matches = {p for p in file_map.values() if p.name == target}
        if len(matches) != 1:
            errors.append(
                f"broken: {source_rel}:{line_num} -> {target} "
                f"(ambiguous: {len(matches)} matches)"
            )


# ---------------------------------------------------------------------------
# Auto-export hook
# ---------------------------------------------------------------------------

def auto_export_if_enabled(config: WorkspaceConfig, phase: str) -> None:
    """Run auto-export if enabled; failure is logged but doesn't affect phase."""
    if not config.auto or config.export == "none":
        return

    try:
        manager = WorkspaceManager(config)
        manager.export()
    except Exception as e:
        try:
            log_event(
                "error",
                error="workspace export failed",
                error_type="workspace_export",
                phase=phase,
            )
        except Exception:
            pass
        try:
            print(f"workspace auto-export failed: {e}", file=sys.stderr)
        except Exception:
            pass