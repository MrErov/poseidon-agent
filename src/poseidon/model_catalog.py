"""OpenCode model catalog validation (US-008).

This module is intentionally read-only and local: it collects model references
from Poseidon configuration and OpenCode agent files, then compares them with
the catalog printed by ``opencode models``. It never writes files, invokes a
model or phase, or renders the catalog command's stderr.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml

CATALOG = "opencode"
CheckStatus = Literal["valid", "invalid", "unreadable"]


class CatalogUnavailable(RuntimeError):
    """The local OpenCode catalog could not be obtained."""


@dataclass(frozen=True)
class ModelReference:
    """One model reference discovered in configuration or an agent file."""

    source: str
    model: str | None


@dataclass(frozen=True)
class CheckEntry:
    """Evaluation of one model reference against the catalog."""

    source: str
    model: str | None
    status: CheckStatus


@dataclass(frozen=True)
class ModelCheckResult:
    """Read-only result of checking every collected reference."""

    entries: tuple[CheckEntry, ...]
    checked: int
    invalid: int
    catalog_size: int
    catalog: str = CATALOG


def fetch_catalog(
    *,
    which: Callable[[str], str | None] = shutil.which,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout: float = 30.0,
) -> tuple[str, ...]:
    """Return the unique model IDs printed by a single ``opencode models`` call."""
    binary = which("opencode")
    if not binary:
        raise CatalogUnavailable("opencode binary not found on PATH")

    try:
        completed = runner(
            [binary, "models"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CatalogUnavailable(f"opencode models timed out after {timeout}s") from exc
    except OSError as exc:
        raise CatalogUnavailable("opencode could not be executed") from exc

    if completed.returncode != 0:
        raise CatalogUnavailable(f"opencode models exited {completed.returncode}")

    models = tuple(
        dict.fromkeys(
            line.strip()
            for line in (completed.stdout or "").splitlines()
            if line.strip()
        )
    )
    if not models:
        raise CatalogUnavailable("opencode models returned no models")
    return models


def collect_references(
    config: Mapping[str, object], agents_dir: Path | None
) -> list[ModelReference]:
    """Collect OpenCode-bound references from config and top-level agent files."""
    references = _collect_config_references(config)
    references.extend(_collect_agent_references(agents_dir))
    return references


def evaluate(
    references: Sequence[ModelReference], catalog: Sequence[str]
) -> ModelCheckResult:
    """Match references against a catalog, stripping one ``#variant`` suffix."""
    catalog_raw = {
        model.strip()
        for model in catalog
        if isinstance(model, str) and model.strip()
    }
    catalog_ids = {_base_id(model) for model in catalog_raw}
    entries = tuple(
        CheckEntry(
            source=reference.source,
            model=reference.model,
            status=_status(reference.model, catalog_ids),
        )
        for reference in references
    )
    invalid = sum(1 for entry in entries if entry.status != "valid")
    return ModelCheckResult(
        entries=entries,
        checked=len(entries),
        invalid=invalid,
        catalog_size=len(catalog_raw),
    )


def _base_id(model: str) -> str:
    """Strip one ``#variant`` suffix, preserving the caller's raw string."""
    return model.split("#", 1)[0].strip()


def _status(model: str | None, catalog_ids: set[str]) -> CheckStatus:
    if model is None:
        return "unreadable"
    return "valid" if _base_id(model) in catalog_ids else "invalid"


def _clean_model(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value
    return None


def _collect_config_references(config: Mapping[str, object]) -> list[ModelReference]:
    roles = config.get("roles")
    if not isinstance(roles, Mapping):
        return []

    global_herdr = config.get("herdr")
    global_model = None
    if isinstance(global_herdr, Mapping):
        global_model = _clean_model(global_herdr.get("agent_model"))

    references: list[ModelReference] = []
    for role_name, settings in roles.items():
        if not isinstance(settings, Mapping):
            continue

        role_model = _clean_model(settings.get("model"))
        executor = settings.get("runtime") or settings.get("executor") or "api"
        if executor == "opencode":
            if role_model is not None:
                references.append(
                    ModelReference(
                        source=f"config.yaml:roles.{role_name}.model",
                        model=role_model,
                    )
                )
            continue
        if executor != "herdr":
            continue

        agent = settings.get("agent")
        if agent is None:
            agent = (
                settings.get("executor")
                if settings.get("runtime") == "herdr"
                else "claude-code"
            )
        if agent != "opencode":
            continue

        if role_model is not None:
            references.append(
                ModelReference(
                    source=f"config.yaml:roles.{role_name}.model",
                    model=role_model,
                )
            )
            continue

        role_herdr = settings.get("herdr")
        role_herdr_model = None
        if isinstance(role_herdr, Mapping):
            role_herdr_model = _clean_model(role_herdr.get("agent_model"))
        if role_herdr_model is not None:
            references.append(
                ModelReference(
                    source=f"config.yaml:roles.{role_name}.herdr.agent_model",
                    model=role_herdr_model,
                )
            )
            continue

        if global_model is not None:
            references.append(
                ModelReference(
                    source="config.yaml:herdr.agent_model",
                    model=global_model,
                )
            )
    return references


def _collect_agent_references(agents_dir: Path | None) -> list[ModelReference]:
    directory = _resolve_agents_dir(agents_dir)
    if not directory.is_dir():
        return []

    references: list[ModelReference] = []
    for path in sorted(directory.glob("*.md")):
        reference = _read_agent_reference(path)
        if reference is not None:
            references.append(reference)
    return references


def _resolve_agents_dir(agents_dir: Path | None) -> Path:
    if agents_dir is not None:
        return Path(agents_dir)
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg) / "opencode" / "agents"
    return Path.home() / ".config" / "opencode" / "agents"


def _read_agent_reference(path: Path) -> ModelReference | None:
    source = _display_agent_path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ModelReference(source=source, model=None)

    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    closing = next(
        (index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"),
        None,
    )
    if closing is None:
        return ModelReference(source=source, model=None)

    try:
        data = yaml.safe_load("\n".join(lines[1:closing]))
    except yaml.YAMLError:
        return ModelReference(source=source, model=None)

    if data is None:
        return None
    if not isinstance(data, Mapping):
        return ModelReference(source=source, model=None)

    model = data.get("model")
    if model is None:
        return None
    if not isinstance(model, str):
        return ModelReference(source=source, model=None)
    if not model.strip():
        return None
    return ModelReference(source=source, model=model)


def _display_agent_path(path: Path) -> str:
    try:
        relative = path.relative_to(Path.home())
    except ValueError:
        return str(path)
    return f"~/{relative.as_posix()}"
