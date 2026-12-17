"""US-025: read-only provisioning plan for OpenCode repositories."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poseidon.config_manager import ConfigError, ConfigManager, ConfigValidationError

SCHEMA_VERSION = 1
CLIENT = "opencode"
SKILL_FILES = (
    "00-context-bootstrap.md",
    "01-sdd-spec-writer.md",
    "02-egm-goldfish-audit.md",
    "03-tdd-cycle.md",
    "04-odd-vertical-slice.md",
    "05-drift-control.md",
)
_CONFIG_FILE = "config.yaml"
_OPENCODE_JSON = "opencode.json"
_OPENCODE_JSONC = "opencode.jsonc"
_SKILLS_DIR = ".meta-skills"

__all__ = [
    "CLIENT",
    "ProvisionError",
    "ProvisionItem",
    "ProvisionPlan",
    "SCHEMA_VERSION",
    "SKILL_FILES",
    "build_plan",
    "plan_to_dict",
    "render_plan",
    "render_plan_json",
]


class ProvisionError(Exception):
    """Raised when the canonical provisioning inputs are unavailable."""


@dataclass(frozen=True)
class ProvisionItem:
    """One managed target in a provisioning plan."""

    action: str
    status: str
    path: str
    reason: str
    source_sha256: str | None


@dataclass(frozen=True, kw_only=True)
class ProvisionPlan:
    """Deterministic read-only provisioning plan."""

    schema_version: int = SCHEMA_VERSION
    client: str = CLIENT
    binary: str = "missing"
    items: tuple[ProvisionItem, ...] = ()


def _item(
    action: str,
    status: str,
    path: str,
    reason: str,
    source_sha256: str | None,
) -> ProvisionItem:
    return ProvisionItem(
        action=action,
        status=status,
        path=path,
        reason=reason,
        source_sha256=source_sha256,
    )


def _read_bytes(path: Path) -> bytes:
    """Read one regular target; kept separate so tests can inject failures."""

    return path.read_bytes()


def _package_skills_dir() -> Path:
    return Path(__file__).resolve().parent / _SKILLS_DIR


def _source_checkout_skills_dir() -> Path:
    return Path(__file__).resolve().parents[2] / _SKILLS_DIR


def _read_canonical_skill(name: str) -> bytes:
    for base in (_package_skills_dir(), _source_checkout_skills_dir()):
        path = base / name
        try:
            mode = os.lstat(path).st_mode
        except OSError:
            continue
        if not stat.S_ISREG(mode):
            continue
        try:
            return _read_bytes(path)
        except OSError:
            continue
    raise ProvisionError("canonical skills unavailable")


def _exists_no_follow(path: Path) -> bool:
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def _read_regular(path: Path) -> tuple[str, bytes | None]:
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return "missing", None
    except OSError:
        return "unsupported", None
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        return "conflict", None
    try:
        return "regular", _read_bytes(path)
    except OSError:
        return "unsupported", None


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _config_item(root: Path) -> ProvisionItem:
    state, data = _read_regular(root / _CONFIG_FILE)
    if state == "missing":
        return _item("create", "missing", _CONFIG_FILE, "missing", None)
    if state == "conflict":
        return _item(
            "unsupported",
            "conflict",
            _CONFIG_FILE,
            "conflict: not a regular file",
            None,
        )
    if state == "unsupported" or data is None:
        return _item(
            "unsupported",
            "unsupported",
            _CONFIG_FILE,
            "unsupported: could not read file",
            None,
        )
    digest = _digest(data)
    try:
        ConfigManager(root / _CONFIG_FILE).load()
    except (ConfigError, ConfigValidationError):
        return _item(
            "unsupported",
            "malformed",
            _CONFIG_FILE,
            "malformed: invalid config.yaml",
            digest,
        )
    return _item("unchanged", "valid", _CONFIG_FILE, "valid", digest)


def _strip_jsonc(text: str) -> str:
    """Strip // and /* */ comments plus trailing commas outside JSON strings."""

    without_comments: list[str] = []
    index = 0
    length = len(text)
    in_string = False
    while index < length:
        char = text[index]
        if in_string:
            without_comments.append(char)
            if char == "\\" and index + 1 < length:
                without_comments.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            without_comments.append(char)
            index += 1
            continue
        if char == "/" and index + 1 < length:
            next_char = text[index + 1]
            if next_char == "/":
                index += 2
                while index < length and text[index] not in "\r\n":
                    index += 1
                continue
            if next_char == "*":
                index += 2
                while index + 1 < length and not (
                    text[index] == "*" and text[index + 1] == "/"
                ):
                    index += 1
                if index + 1 >= length:
                    raise ValueError("unterminated block comment")
                index += 2
                continue
        without_comments.append(char)
        index += 1
    if in_string:
        raise ValueError("unterminated string")
    return _strip_trailing_commas("".join(without_comments))


def _strip_trailing_commas(text: str) -> str:
    result: list[str] = []
    index = 0
    length = len(text)
    in_string = False
    while index < length:
        char = text[index]
        if in_string:
            result.append(char)
            if char == "\\" and index + 1 < length:
                result.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            result.append(char)
            index += 1
            continue
        if char == ",":
            probe = index + 1
            while probe < length and text[probe] in " \t\r\n":
                probe += 1
            if probe < length and text[probe] in "}]":
                index += 1
                continue
        result.append(char)
        index += 1
    return "".join(result)


def _valid_opencode_config(name: str, data: bytes) -> bool:
    try:
        text = data.decode("utf-8")
        if name == _OPENCODE_JSONC:
            text = _strip_jsonc(text)
        parsed = json.loads(text)
    except (UnicodeDecodeError, ValueError):
        return False
    return isinstance(parsed, dict)


def _opencode_items(root: Path) -> list[ProvisionItem]:
    names = (_OPENCODE_JSON, _OPENCODE_JSONC)
    paths = (root / _OPENCODE_JSON, root / _OPENCODE_JSONC)
    existing = tuple(_exists_no_follow(path) for path in paths)
    if all(existing):
        return [
            _item(
                "unsupported",
                "conflict",
                name,
                "conflict: both opencode.json and opencode.jsonc exist",
                None,
            )
            for name in names
        ]
    if not any(existing):
        return [_item("create", "missing", _OPENCODE_JSON, "missing", None)]
    index = 0 if existing[0] else 1
    name = names[index]
    state, data = _read_regular(paths[index])
    if state == "conflict":
        return [
            _item(
                "unsupported",
                "conflict",
                name,
                "conflict: not a regular file",
                None,
            )
        ]
    if state == "unsupported" or data is None:
        return [
            _item(
                "unsupported",
                "unsupported",
                name,
                "unsupported: could not read file",
                None,
            )
        ]
    digest = _digest(data)
    if _valid_opencode_config(name, data):
        return [_item("unchanged", "valid", name, "valid", digest)]
    return [
        _item(
            "unsupported",
            "malformed",
            name,
            "malformed: invalid opencode config",
            digest,
        )
    ]


def _skills_items(
    root: Path, canonical: dict[str, bytes]
) -> list[ProvisionItem]:
    skills_dir = root / _SKILLS_DIR
    try:
        mode = os.lstat(skills_dir).st_mode
    except FileNotFoundError:
        return [
            _item("create", "missing", f"{_SKILLS_DIR}/{name}", "missing", None)
            for name in SKILL_FILES
        ]
    except OSError:
        return [
            _item(
                "unsupported",
                "unsupported",
                _SKILLS_DIR,
                "unsupported: could not read file",
                None,
            )
        ]
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        return [
            _item(
                "unsupported",
                "conflict",
                _SKILLS_DIR,
                "conflict: not a directory",
                None,
            )
        ]

    items: list[ProvisionItem] = []
    for name in SKILL_FILES:
        relative = f"{_SKILLS_DIR}/{name}"
        state, data = _read_regular(skills_dir / name)
        if state == "missing":
            items.append(_item("create", "missing", relative, "missing", None))
        elif state == "conflict":
            items.append(
                _item(
                    "unsupported",
                    "conflict",
                    relative,
                    "conflict: not a regular file",
                    None,
                )
            )
        elif state == "unsupported" or data is None:
            items.append(
                _item(
                    "unsupported",
                    "unsupported",
                    relative,
                    "unsupported: could not read file",
                    None,
                )
            )
        else:
            digest = _digest(data)
            if data == canonical[name]:
                items.append(_item("unchanged", "valid", relative, "up to date", digest))
            else:
                items.append(
                    _item(
                        "update",
                        "valid",
                        relative,
                        "outdated: differs from bundled skill",
                        digest,
                    )
                )
    return items


def build_plan(
    root: Path | str | None = None,
    *,
    which: Callable[[str], str | None] | None = None,
) -> ProvisionPlan:
    """Build the read-only provisioning plan for ``root`` (default cwd)."""

    root_path = Path(root) if root is not None else Path.cwd()
    which_fn = shutil.which if which is None else which
    canonical = {name: _read_canonical_skill(name) for name in SKILL_FILES}
    items: list[ProvisionItem] = [_config_item(root_path)]
    items.extend(_opencode_items(root_path))
    items.extend(_skills_items(root_path, canonical))
    binary = "present" if which_fn("opencode") else "missing"
    return ProvisionPlan(binary=binary, items=tuple(items))


def plan_to_dict(plan: ProvisionPlan) -> dict[str, Any]:
    """Return the exact JSON-serializable payload for ``plan``."""

    return {
        "binary": plan.binary,
        "client": plan.client,
        "items": [
            {
                "action": item.action,
                "path": item.path,
                "reason": item.reason,
                "source_sha256": item.source_sha256,
                "status": item.status,
            }
            for item in plan.items
        ],
        "schema_version": plan.schema_version,
    }


def render_plan(plan: ProvisionPlan) -> str:
    """Render the human-readable plan without ANSI or trailing newline."""

    lines = [
        "Provision plan (read-only) for opencode",
        f"opencode binary: {plan.binary}",
    ]
    for item in plan.items:
        line = f"{item.action.upper()} {item.path}: {item.reason}"
        if item.source_sha256 is not None:
            line += f" (sha256={item.source_sha256})"
        lines.append(line)
    return "\n".join(lines)


def render_plan_json(plan: ProvisionPlan) -> str:
    """Render the plan as deterministic JSON plus one trailing newline."""

    return json.dumps(plan_to_dict(plan), indent=2, sort_keys=True) + "\n"
