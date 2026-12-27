"""US-025: read-only provisioning plan for OpenCode repositories."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from poseidon.config_manager import (
    ConfigError,
    ConfigManager,
    ConfigValidationError,
    create_default_config,
    save_config,
)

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
DRIVER_SKILL_RELPATH: tuple[str, str, str] = (
    "skills",
    "poseidon-harness-driver",
    "SKILL.md",
)

__all__ = [
    "CLIENT",
    "DRIVER_SKILL_RELPATH",
    "ProvisionApplyItem",
    "ProvisionApplyResult",
    "ProvisionError",
    "ProvisionItem",
    "ProvisionPlan",
    "SCHEMA_VERSION",
    "SKILL_FILES",
    "apply_plan",
    "apply_to_dict",
    "build_plan",
    "plan_to_dict",
    "preview_apply",
    "read_bundled_driver_skill",
    "render_apply",
    "render_apply_json",
    "render_plan",
    "render_plan_json",
    "resolve_bundled_driver_skill",
    "resolve_bundled_skill",
    "resolve_effective_skill",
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


@dataclass(frozen=True)
class ProvisionApplyItem:
    """One managed target in a provisioning preview or applied result."""

    action: str
    status: str
    path: str
    reason: str
    source_sha256: str | None
    backup_path: str | None


@dataclass(frozen=True, kw_only=True)
class ProvisionApplyResult:
    """Deterministic provisioning preview or successful apply result."""

    schema_version: int = SCHEMA_VERSION
    client: str = CLIENT
    binary: str = "missing"
    mode: str = "preview"
    changed: int = 0
    items: tuple[ProvisionApplyItem, ...] = ()


@dataclass(frozen=True)
class _ApplyOperation:
    """One fully prevalidated write operation."""

    item: ProvisionItem
    target: Path
    data: bytes | None
    previous: bytes | None = None
    backup_path: str | None = None
    backup_target: Path | None = None
    backup_exists: bool = False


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


def resolve_bundled_skill(name: str) -> Path | None:
    """Resolve one canonical bundled skill without following symlinks."""
    if name not in SKILL_FILES:
        return None
    for base in (_package_skills_dir(), _source_checkout_skills_dir()):
        try:
            base_mode = os.lstat(base).st_mode
        except OSError:
            continue
        if stat.S_ISLNK(base_mode) or not stat.S_ISDIR(base_mode):
            continue
        path = base / name
        try:
            mode = os.lstat(path).st_mode
        except OSError:
            continue
        if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
            continue
        return path
    return None


def resolve_effective_skill(
    name: str, root: Path
) -> tuple[Path | None, Literal["local", "bundled", "missing"]]:
    """Resolve one canonical skill: local regular non-symlink first, bundled only on ENOENT."""
    if name not in SKILL_FILES:
        return None, "missing"

    local_dir = root / _SKILLS_DIR
    try:
        dir_mode = os.lstat(local_dir).st_mode
    except FileNotFoundError:
        bundled = resolve_bundled_skill(name)
        return (bundled, "bundled") if bundled is not None else (None, "missing")
    except OSError:
        return None, "missing"

    if stat.S_ISLNK(dir_mode) or not stat.S_ISDIR(dir_mode):
        return None, "missing"

    local_file = local_dir / name
    try:
        file_mode = os.lstat(local_file).st_mode
    except FileNotFoundError:
        bundled = resolve_bundled_skill(name)
        return (bundled, "bundled") if bundled is not None else (None, "missing")
    except OSError:
        return None, "missing"

    if stat.S_ISLNK(file_mode) or not stat.S_ISREG(file_mode):
        return None, "missing"
    return local_file, "local"


def _read_canonical_skill(name: str) -> bytes:
    path = resolve_bundled_skill(name)
    if path is not None:
        try:
            return _read_bytes(path)
        except OSError:
            pass
    raise ProvisionError("canonical skills unavailable")


def resolve_bundled_driver_skill() -> Path | None:
    """Resolve the bundled harness driver skill without following symlinks."""
    resolved_file = Path(__file__).resolve()
    parents = resolved_file.parents
    bases = (parents[0], parents[2]) if len(parents) > 2 else (parents[0],)
    skills_part, driver_part, file_part = DRIVER_SKILL_RELPATH
    for base in bases:
        skills_dir = base / skills_part
        try:
            mode = os.lstat(skills_dir).st_mode
        except OSError:
            continue
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            continue
        driver_dir = skills_dir / driver_part
        try:
            mode = os.lstat(driver_dir).st_mode
        except OSError:
            continue
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            continue
        skill_file = driver_dir / file_part
        try:
            mode = os.lstat(skill_file).st_mode
        except OSError:
            continue
        if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
            continue
        return skill_file
    return None


def read_bundled_driver_skill() -> str:
    """Read the bundled harness driver skill as UTF-8 text."""
    path = resolve_bundled_driver_skill()
    if path is None:
        raise ProvisionError("bundled driver skill unavailable")
    try:
        return _read_bytes(path).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise ProvisionError("bundled driver skill unavailable") from None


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


def _apply_result(
    plan: ProvisionPlan,
    *,
    mode: str,
    changed: int,
    backup_paths: dict[str, str] | None = None,
) -> ProvisionApplyResult:
    backups = backup_paths or {}
    items = tuple(
        ProvisionApplyItem(
            action=item.action,
            status=item.status,
            path=item.path,
            reason=item.reason,
            source_sha256=item.source_sha256,
            backup_path=backups.get(item.path),
        )
        for item in plan.items
    )
    return ProvisionApplyResult(
        binary=plan.binary,
        mode=mode,
        changed=changed,
        items=items,
    )


def preview_apply(plan: ProvisionPlan) -> ProvisionApplyResult:
    """Return the read-only apply preview for an existing plan."""

    changed = sum(item.action in {"create", "update"} for item in plan.items)
    return _apply_result(plan, mode="preview", changed=changed)


def apply_to_dict(result: ProvisionApplyResult) -> dict[str, Any]:
    """Return the exact JSON-serializable apply payload."""

    return {
        "binary": result.binary,
        "changed": result.changed,
        "client": result.client,
        "items": [
            {
                "action": item.action,
                "backup_path": item.backup_path,
                "path": item.path,
                "reason": item.reason,
                "source_sha256": item.source_sha256,
                "status": item.status,
            }
            for item in result.items
        ],
        "mode": result.mode,
        "schema_version": result.schema_version,
    }


def render_apply(result: ProvisionApplyResult) -> str:
    """Render a provisioning preview or applied result as plain text."""

    preview = result.mode == "preview"
    header = (
        "Provision apply preview (read-only) for opencode"
        if preview
        else "Provision apply for opencode"
    )
    lines = [header, f"opencode binary: {result.binary}"]
    for item in result.items:
        line = f"{item.action.upper()} {item.path}: {item.reason}"
        if item.source_sha256 is not None:
            line += f" (sha256={item.source_sha256})"
        if item.backup_path is not None:
            line += f" backup={item.backup_path}"
        lines.append(line)
    lines.append(f"{'planned' if preview else 'applied'}={result.changed}")
    return "\n".join(lines)


def render_apply_json(result: ProvisionApplyResult) -> str:
    """Render an apply result as deterministic JSON plus one newline."""

    return json.dumps(apply_to_dict(result), indent=2, sort_keys=True) + "\n"


def _validate_apply_root(root: Path) -> None:
    try:
        mode = os.lstat(root).st_mode
    except OSError:
        raise ProvisionError("invalid root") from None
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        raise ProvisionError("invalid root")


def _validate_target_parent(root: Path, item: ProvisionItem, target: Path) -> None:
    try:
        mode = os.lstat(target.parent).st_mode
    except FileNotFoundError:
        if item.action == "create" and target.parent == root / _SKILLS_DIR:
            return
        raise ProvisionError(f"stale plan: {item.path}") from None
    except OSError:
        raise ProvisionError(f"stale plan: {item.path}") from None
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        raise ProvisionError(f"stale plan: {item.path}")


def _validate_backup(
    root: Path,
    backup_path: str,
    backup_target: Path,
    previous: bytes,
) -> bool:
    current = root
    for part in Path(backup_path).parts[:-1]:
        current = current / part
        try:
            mode = os.lstat(current).st_mode
        except FileNotFoundError:
            break
        except OSError:
            raise ProvisionError("unsafe backup root") from None
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            raise ProvisionError("unsafe backup root")
    try:
        mode = os.lstat(backup_target).st_mode
    except FileNotFoundError:
        return False
    except OSError:
        raise ProvisionError(f"backup conflict: {backup_path}") from None
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        raise ProvisionError(f"backup conflict: {backup_path}")
    try:
        existing = _read_bytes(backup_target)
    except OSError:
        raise ProvisionError(f"backup conflict: {backup_path}") from None
    if existing != previous:
        raise ProvisionError(f"backup conflict: {backup_path}")
    return True


def _skill_name(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def _prepare_apply(root: Path, plan: ProvisionPlan) -> list[_ApplyOperation]:
    operations: list[_ApplyOperation] = []
    for item in plan.items:
        if item.action == "unchanged":
            continue
        target = root / item.path
        _validate_target_parent(root, item, target)
        if item.action == "create":
            try:
                os.lstat(target)
            except FileNotFoundError:
                pass
            except OSError:
                raise ProvisionError(f"stale plan: {item.path}") from None
            else:
                raise ProvisionError(f"stale plan: {item.path}")
            if item.path == _CONFIG_FILE:
                data = None
            elif item.path == _OPENCODE_JSON:
                data = b"{}\n"
            else:
                data = _read_canonical_skill(_skill_name(item.path))
            operations.append(_ApplyOperation(item=item, target=target, data=data))
            continue

        state, previous = _read_regular(target)
        if (
            state != "regular"
            or previous is None
            or item.source_sha256 is None
            or _digest(previous) != item.source_sha256
        ):
            raise ProvisionError(f"stale plan: {item.path}")
        data = _read_canonical_skill(_skill_name(item.path))
        backup_path = f".poseidon/provision-backups/{item.source_sha256}/{item.path}"
        backup_target = root / backup_path
        backup_exists = _validate_backup(root, backup_path, backup_target, previous)
        operations.append(
            _ApplyOperation(
                item=item,
                target=target,
                data=data,
                previous=previous,
                backup_path=backup_path,
                backup_target=backup_target,
                backup_exists=backup_exists,
            )
        )
    return operations


def _atomic_write(path: Path, data: bytes, *, kind: str, label: str) -> None:
    temp_name: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
        )
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temp_name, path)
        temp_name = None
    except OSError as exc:
        if temp_name is not None:
            try:
                Path(temp_name).unlink()
            except OSError:
                pass
        raise ProvisionError(f"{kind} failed: {label}") from exc


def apply_plan(
    root: Path | str | None = None,
    *,
    which: Callable[[str], str | None] | None = None,
) -> ProvisionApplyResult:
    """Apply a freshly rebuilt provisioning plan after full prevalidation."""

    root_path = Path(root) if root is not None else Path.cwd()
    _validate_apply_root(root_path)
    plan = build_plan(root_path, which=which)
    if any(item.action == "unsupported" for item in plan.items):
        raise ProvisionError("unsupported items present")
    operations = _prepare_apply(root_path, plan)
    for operation in operations:
        if operation.backup_target is not None and not operation.backup_exists:
            if operation.previous is None:
                raise ProvisionError("unexpected failure")
            _atomic_write(
                operation.backup_target,
                operation.previous,
                kind="backup",
                label=operation.item.path,
            )
        if operation.data is None:
            try:
                save_config(create_default_config(), operation.target)
            except OSError as exc:
                raise ProvisionError(f"write failed: {operation.item.path}") from exc
        else:
            _atomic_write(
                operation.target,
                operation.data,
                kind="write",
                label=operation.item.path,
            )
    backup_paths = {
        operation.item.path: operation.backup_path
        for operation in operations
        if operation.backup_path is not None
    }
    return _apply_result(
        plan,
        mode="applied",
        changed=len(operations),
        backup_paths=backup_paths,
    )
