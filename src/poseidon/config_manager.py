"""Role and executor resolution for Poseidón's optional config.yaml."""

from __future__ import annotations

import math
import os
import stat
import tempfile
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml

from poseidon.exceptions import ConfigError, ConfigValidationError
from poseidon.failures import DEFAULT_FATAL_MARKERS
from poseidon.model_router import (
    DEFAULT_MODEL_ROUTING,
    PHASE_ALIASES,
    ModelRouting,
)
from poseidon.scope_gate import is_valid_scope_pattern
from poseidon.utils import get_working_dir

GLOBAL_CONFIG_ENV_VAR: str = "POSEIDON_GLOBAL_CONFIG"


def get_global_config_path() -> Path:
    """Return the user-global config.yaml path (env override or ~/.poseidon/config.yaml)."""
    override = os.environ.get(GLOBAL_CONFIG_ENV_VAR, "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".poseidon" / "config.yaml"


def resolve_effective_config(
    working_dir: Path | None = None,
) -> tuple[Path, Literal["local", "global", "missing"]]:
    """Resolve effective config.yaml path with whole-file fallback to global config."""
    base_dir = working_dir if working_dir is not None else get_working_dir()
    local_path = base_dir / "config.yaml"
    try:
        os.lstat(local_path)
    except FileNotFoundError:
        pass
    except OSError:
        return local_path, "local"
    else:
        return local_path, "local"

    global_path = get_global_config_path()
    try:
        os.lstat(global_path)
    except FileNotFoundError:
        return local_path, "missing"
    except OSError:
        return global_path, "global"
    else:
        return global_path, "global"


@dataclass(frozen=True)
class ExecutionConfig:
    """Execution settings resolved from CLI, role, phase, and defaults."""

    role: str | None
    executor: str
    model: str | None
    agent: str | None
    herdr: dict[str, Any]
    timeout_seconds: float | None = None
    auto_approve: bool = False


class ConfigManager:
    """Resolve agent roles without imposing a configuration on other projects."""

    DEFAULT_ROLE = "tester"
    _VALID_EXECUTORS = {"api", "antigravity", "claude-code", "codex", "opencode", "herdr"}
    _VALID_RUNTIMES = {"api", "herdr"}
    _VALID_MODES = {"persistent", "headless"}
    _VALID_LAUNCHES = {"interactive", "headless_in_terminal"}
    _TOP_LEVEL_KEYS = {
        "version",
        "default_role",
        "roles",
        "phase_roles",
        "herdr",
        "model_routing",
        "workspace",
        "policies",
        "policy_mode",
        "scope_gate",
        "scope_gate_ignore",
        "evidence_mode",
        "cli_timeout_seconds",
    }
    _ROLE_KEYS = {
        "executor",
        "model",
        "runtime",
        "agent",
        "name_prefix",
        "herdr",
        "timeout_seconds",
        "auto_approve",
    }
    _HERDR_DEFAULTS = {
        "executable": "hc",
        "wait_timeout_seconds": 900.0,
        "read_lines": 1000,
        "keep": True,
        "outlive_parent": True,
        "name_prefix": "poseidon",
        "connection_timeout_seconds": 30.0,
        "mode": "persistent",
        "launch": "headless_in_terminal",
        "agent_model": "",
        "agent_args": [],
        "auto_approve": True,
        "total_timeout_seconds": 3600.0,
        "progress_interval_seconds": 30.0,
        "phase_timeouts": {},
        "error_markers": list(DEFAULT_FATAL_MARKERS),
    }
    _HERDR_TYPES = {
        "executable": str,
        "wait_timeout_seconds": (int, float),
        "read_lines": int,
        "keep": bool,
        "outlive_parent": bool,
        "name_prefix": str,
        "connection_timeout_seconds": (int, float),
        "mode": str,
        "launch": str,
        "agent_model": str,
        "agent_args": list,
        "auto_approve": bool,
        "total_timeout_seconds": (int, float),
        "progress_interval_seconds": (int, float),
        "phase_timeouts": dict,
        "error_markers": list,
    }

    def __init__(self, config_path: str | Path | None = None) -> None:
        if config_path is not None:
            self.config_path = Path(config_path)
            self.config_source: Literal["local", "global", "missing"] = "local"
        else:
            self.config_path, self.config_source = resolve_effective_config()

    @property
    def default_role(self) -> str:
        """Return the configured default role, falling back to ``tester``."""
        data = self._load_and_validate()
        value = data.get("default_role")
        return value or self.DEFAULT_ROLE

    def get_model_routing(self) -> ModelRouting:
        """Return the model routing configuration."""
        data = self._load_and_validate()
        mr = data.get("model_routing", {}) or {}
        return ModelRouting(
            planner=mr.get("planner") or DEFAULT_MODEL_ROUTING.planner,
            coder=mr.get("coder") or DEFAULT_MODEL_ROUTING.coder,
            reviewer=mr.get("reviewer") or DEFAULT_MODEL_ROUTING.reviewer,
            default=mr.get("default") or DEFAULT_MODEL_ROUTING.default,
        )

    def load(self) -> dict[str, Any]:
        """Return validated configuration data, or an empty mapping if absent."""
        return self._load_and_validate()

    def resolve(
        self,
        phase: str,
        role: str | None = None,
        cli_executor: str | None = None,
        cli_model: str | None = None,
    ) -> ExecutionConfig:
        """Resolve execution using CLI > role > phase role > default precedence."""
        data = self._load_and_validate()
        roles = data.get("roles", {}) or {}
        phase_roles = {
            str(key).lower(): value for key, value in (data.get("phase_roles", {}) or {}).items()
        }
        normalized_phase = phase.strip().lower()
        phase_id = PHASE_ALIASES.get(normalized_phase, normalized_phase)
        selected_role = role or phase_roles.get(phase_id)
        if selected_role is None:
            default_role = data.get("default_role") or self.DEFAULT_ROLE
            if default_role in roles:
                selected_role = default_role
        base_herdr = self._HERDR_DEFAULTS | dict(data.get("herdr", {}) or {})
        self._validate_herdr_settings(base_herdr)
        cli_timeout_raw = data.get("cli_timeout_seconds")
        cli_timeout = (
            self._validate_timeout_seconds(cli_timeout_raw, "'cli_timeout_seconds'")
            if cli_timeout_raw is not None
            else None
        )

        if selected_role is None:
            executor = cli_executor or "api"
            self._validate_executor(executor)
            if executor == "herdr" and cli_model:
                base_herdr["agent_model"] = cli_model
            return ExecutionConfig(
                role=None,
                executor=executor,
                model=cli_model,
                agent="claude-code" if executor == "herdr" else None,
                herdr=base_herdr,
                timeout_seconds=cli_timeout,
            )

        if selected_role not in roles:
            raise ConfigError(f"Role '{selected_role}' is not defined in {self.config_path}.")

        role_settings = roles[selected_role] or {}
        self._validate_role_settings(role_settings, selected_role)

        runtime = role_settings.get("runtime")
        if runtime is not None:
            self._validate_runtime(runtime)

        executor = cli_executor or runtime or role_settings.get("executor") or "api"
        self._validate_executor(executor)

        model = cli_model if cli_model is not None else role_settings.get("model")

        agent = role_settings.get("agent")
        if executor == "herdr" and agent is None:
            agent = (
                role_settings.get("executor") if runtime == "herdr" else "claude-code"
            )

        herdr = self._HERDR_DEFAULTS | dict(data.get("herdr", {}) or {})
        herdr.update(role_settings.get("herdr", {}) or {})
        if executor == "herdr":
            herdr["agent_model"] = (
                cli_model
                or role_settings.get("agent_model")
                or role_settings.get("model")
                or herdr.get("agent_model", "")
            )
        if role_settings.get("name_prefix"):
            herdr["name_prefix"] = role_settings["name_prefix"]

        # Validate and coerce herdr settings
        self._validate_herdr_settings(herdr)

        role_timeout_raw = role_settings.get("timeout_seconds")
        timeout_seconds = (
            self._validate_timeout_seconds(
                role_timeout_raw, f"Role '{selected_role}': 'timeout_seconds'"
            )
            if role_timeout_raw is not None
            else cli_timeout
        )

        return ExecutionConfig(
            role=selected_role,
            executor=executor,
            model=model,
            agent=agent,
            herdr=herdr,
            timeout_seconds=timeout_seconds,
            auto_approve=bool(role_settings.get("auto_approve", False)),
        )

    @staticmethod
    def _validate_timeout_seconds(value: Any, label: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigValidationError(
                f"{label} must be a positive finite number, got {type(value).__name__}"
            )
        numeric = float(value)
        if not math.isfinite(numeric) or numeric <= 0:
            raise ConfigValidationError(
                f"{label} must be a positive finite number, got {value!r}"
            )
        return numeric

    def _validate_executor(self, executor: str) -> None:
        if executor not in self._VALID_EXECUTORS:
            options = ", ".join(sorted(self._VALID_EXECUTORS))
            raise ConfigValidationError(
                f"Invalid executor '{executor}'. Options: {options}"
            )

    def _validate_runtime(self, runtime: str) -> None:
        if runtime not in self._VALID_RUNTIMES:
            options = ", ".join(sorted(self._VALID_RUNTIMES))
            raise ConfigValidationError(
                f"Invalid runtime '{runtime}'. Options: {options}"
            )

    def _validate_role_settings(self, settings: dict[str, Any], role_name: str) -> None:
        if not isinstance(settings, dict):
            raise ConfigValidationError(f"Role '{role_name}' must be a mapping.")

        unknown_keys = set(settings) - self._ROLE_KEYS
        if unknown_keys:
            raise ConfigValidationError(
                f"Role '{role_name}' has unknown keys: {sorted(unknown_keys)}"
            )

        executor = settings.get("executor")
        if executor is not None and not isinstance(executor, str):
            raise ConfigValidationError(
                f"Role '{role_name}': 'executor' must be a string, got {type(executor).__name__}"
            )

        model = settings.get("model")
        if model is not None and not isinstance(model, str):
            raise ConfigValidationError(
                f"Role '{role_name}': 'model' must be a string, got {type(model).__name__}"
            )

        agent = settings.get("agent")
        if agent is not None and not isinstance(agent, str):
            raise ConfigValidationError(
                f"Role '{role_name}': 'agent' must be a string, got {type(agent).__name__}"
            )

        auto_approve = settings.get("auto_approve")
        if auto_approve is not None and not isinstance(auto_approve, bool):
            raise ConfigValidationError(
                f"Role '{role_name}': 'auto_approve' must be a bool, "
                f"got {type(auto_approve).__name__}"
            )

        runtime = settings.get("runtime")
        if runtime is not None and not isinstance(runtime, str):
            raise ConfigValidationError(
                f"Role '{role_name}': 'runtime' must be a string, got {type(runtime).__name__}"
            )

        name_prefix = settings.get("name_prefix")
        if name_prefix is not None and not isinstance(name_prefix, str):
            raise ConfigValidationError(
                "Role '{role_name}': 'name_prefix' must be a string, "
                f"got {type(name_prefix).__name__}"
            )

        herdr = settings.get("herdr")
        if herdr is not None and not isinstance(herdr, dict):
            raise ConfigValidationError(
                f"Role '{role_name}': 'herdr' must be a mapping, got {type(herdr).__name__}"
            )

        timeout_seconds = settings.get("timeout_seconds")
        if timeout_seconds is not None:
            self._validate_timeout_seconds(
                timeout_seconds, f"Role '{role_name}': 'timeout_seconds'"
            )

    def _validate_herdr_settings(self, herdr: dict[str, Any]) -> None:
        unknown_keys = set(herdr) - set(self._HERDR_TYPES)
        if unknown_keys:
            raise ConfigValidationError(
                f"Unknown Herdr settings: {sorted(unknown_keys)}"
            )

        mode = herdr.get("mode")
        if mode is not None and mode not in self._VALID_MODES:
            options = ", ".join(sorted(self._VALID_MODES))
            raise ConfigValidationError(
                f"Herdr mode must be one of: {options}; got {mode!r}"
            )

        launch = herdr.get("launch")
        if launch is not None and launch not in self._VALID_LAUNCHES:
            options = ", ".join(sorted(self._VALID_LAUNCHES))
            raise ConfigValidationError(
                f"Herdr launch must be one of: {options}; got {launch!r}"
            )

        agent_args = herdr.get("agent_args")
        if agent_args is not None and any(
            not isinstance(arg, str) for arg in agent_args
        ):
            raise ConfigValidationError(
                "Herdr 'agent_args' must contain only strings"
            )

        phase_timeouts = herdr.get("phase_timeouts")
        if phase_timeouts is not None:
            if not isinstance(phase_timeouts, dict):
                raise ConfigValidationError(
                    "Herdr 'phase_timeouts' must be a mapping"
                )
            for phase, timeout in phase_timeouts.items():
                if not isinstance(phase, str):
                    raise ConfigValidationError(
                        "Herdr 'phase_timeouts' keys must be strings"
                    )
                if not isinstance(timeout, (int, float)) or timeout <= 0:
                    raise ConfigValidationError(
                        f"Herdr phase '{phase}' timeout must be greater than zero"
                    )

        error_markers = herdr.get("error_markers")
        if error_markers is not None and any(
            not isinstance(marker, str) or not marker.strip()
            for marker in error_markers
        ):
            raise ConfigValidationError(
                "Herdr 'error_markers' must contain only non-empty strings"
            )

        for key, expected_type in self._HERDR_TYPES.items():
            value = herdr.get(key)
            if value is None:
                continue
            if isinstance(expected_type, tuple):
                if not isinstance(value, expected_type):
                    type_names = [t.__name__ for t in expected_type]
                    raise ConfigValidationError(
                        f"Herdr setting '{key}' must be one of {type_names}, "
                        f"got {type(value).__name__}: {value!r}"
                    )
            elif not isinstance(value, expected_type):
                raise ConfigValidationError(
                    f"Herdr setting '{key}' must be {expected_type.__name__}, "
                    f"got {type(value).__name__}: {value!r}"
                )

        # Validate numeric ranges
        wait_timeout = herdr.get("wait_timeout_seconds")
        if wait_timeout is not None and wait_timeout <= 0:
            raise ConfigValidationError("Herdr 'wait_timeout_seconds' must be greater than zero")

        conn_timeout = herdr.get("connection_timeout_seconds")
        if conn_timeout is not None and conn_timeout <= 0:
            raise ConfigValidationError(
                "Herdr 'connection_timeout_seconds' must be greater than zero"
            )

        read_lines = herdr.get("read_lines")
        if read_lines is not None and read_lines < 0:
            raise ConfigValidationError("Herdr 'read_lines' cannot be negative")

    def _load_and_validate(self) -> dict[str, Any]:
        if self.config_source == "global":
            try:
                parent_st = os.lstat(self.config_path.parent)
            except OSError as exc:
                raise ConfigError(
                    f"Could not inspect {self.config_path.parent}: {exc}"
                ) from exc
            if stat.S_ISLNK(parent_st.st_mode) or not stat.S_ISDIR(parent_st.st_mode):
                raise ConfigError(
                    f"{self.config_path.parent} must be a regular directory."
                )

        try:
            st = os.lstat(self.config_path)
        except FileNotFoundError:
            return {}
        except OSError as exc:
            raise ConfigError(f"Could not inspect {self.config_path}: {exc}") from exc

        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            raise ConfigError(f"{self.config_path} must be a regular file.")

        try:
            data = yaml.safe_load(self.config_path.read_text(encoding="utf-8")) or {}
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ConfigError(f"Could not read {self.config_path}: {exc}") from exc

        if not isinstance(data, dict):
            raise ConfigError(f"{self.config_path} must contain a YAML mapping.")

        unknown_keys = set(data) - self._TOP_LEVEL_KEYS
        if unknown_keys:
            raise ConfigValidationError(
                f"Unknown top-level configuration keys: {sorted(unknown_keys)}"
            )

        default_role = data.get("default_role")
        if default_role is not None and not isinstance(default_role, str):
            raise ConfigValidationError("'default_role' must be a string")

        cli_timeout = data.get("cli_timeout_seconds")
        if cli_timeout is not None:
            self._validate_timeout_seconds(cli_timeout, "'cli_timeout_seconds'")

        roles = data.get("roles", {})
        if not isinstance(roles, dict):
            raise ConfigError("The 'roles' section must be a mapping.")

        if default_role is not None and default_role not in roles:
            raise ConfigValidationError(
                f"'default_role' references undefined role '{default_role}'"
            )

        for role_name, role_settings in roles.items():
            if not isinstance(role_settings, dict):
                raise ConfigError(f"Role '{role_name}' must be a mapping.")
            if "executor" in role_settings and not isinstance(role_settings["executor"], str):
                raise ConfigValidationError(
                    f"Role '{role_name}': 'executor' must be a string"
                )
            if "runtime" in role_settings and not isinstance(role_settings["runtime"], str):
                raise ConfigValidationError(
                    f"Role '{role_name}': 'runtime' must be a string"
                )
            if "model" in role_settings:
                model_val = role_settings["model"]
                if model_val is not None and not isinstance(model_val, str):
                    raise ConfigValidationError(
                        f"Role '{role_name}': 'model' must be a string or null"
                    )
            if "agent" in role_settings and not isinstance(role_settings["agent"], str):
                raise ConfigValidationError(
                    f"Role '{role_name}': 'agent' must be a string"
                )
            if "name_prefix" in role_settings and not isinstance(
                role_settings["name_prefix"], str
            ):
                raise ConfigValidationError(
                    f"Role '{role_name}': 'name_prefix' must be a string"
                )
            if "herdr" in role_settings and not isinstance(role_settings["herdr"], dict):
                raise ConfigValidationError(
                    f"Role '{role_name}': 'herdr' must be a mapping"
                )
            if (
                "timeout_seconds" in role_settings
                and role_settings["timeout_seconds"] is not None
            ):
                self._validate_timeout_seconds(
                    role_settings["timeout_seconds"],
                    f"Role '{role_name}': 'timeout_seconds'",
                )

        phase_roles = data.get("phase_roles", {})
        if not isinstance(phase_roles, dict):
            raise ConfigError("The 'phase_roles' section must be a mapping.")
        for phase_name, role_name in phase_roles.items():
            if not isinstance(role_name, str):
                raise ConfigValidationError(
                    f"Phase '{phase_name}': role reference must be a string"
                )

        herdr = data.get("herdr", {})
        if not isinstance(herdr, dict):
            raise ConfigError("The 'herdr' section must be a mapping.")

        model_routing = data.get("model_routing", {})
        if model_routing:
            if not isinstance(model_routing, dict):
                raise ConfigError("The 'model_routing' section must be a mapping.")
            required_keys = {"planner", "coder", "reviewer", "default"}
            missing = required_keys - set(model_routing)
            if missing:
                raise ConfigValidationError(
                    f"'model_routing' missing required keys: {sorted(missing)}"
                )
            for key, value in model_routing.items():
                if not isinstance(value, str):
                    raise ConfigValidationError(
                        f"'model_routing.{key}' must be a string"
                    )

        # US-004: workspace validation
        workspace = data.get("workspace")
        if workspace is not None:
            if not isinstance(workspace, dict):
                raise ConfigValidationError("The 'workspace' section must be a mapping.")
            export = workspace.get("export", "none")
            if export not in ("none", "icm", "obsidian"):
                raise ConfigValidationError(
                    f"workspace.export must be one of: none, icm, obsidian; got: {export}"
                )
            auto = workspace.get("auto")
            if auto is not None and not isinstance(auto, bool):
                raise ConfigValidationError("workspace.auto must be a boolean")
            root = workspace.get("root")
            if root is not None and not isinstance(root, str):
                raise ConfigValidationError("workspace.root must be a string")
            if export != "none" and not root:
                raise ConfigValidationError("workspace.root is required when export != none")
            if auto and export == "none":
                raise ConfigValidationError("workspace.auto: true requires export != none")
            if root:
                if not (Path(root).is_absolute() or root.startswith("~")):
                    raise ConfigValidationError(
                        "workspace.root must be absolute or ~-prefixed, "
                        f"got: {root}"
                    )
                try:
                    resolved_root = Path(root).expanduser().resolve()
                    repo_root = get_working_dir().resolve()
                except OSError:
                    resolved_root = None
                if resolved_root is not None:
                    inside_repo = resolved_root.is_relative_to(repo_root)
                    contains_repo = repo_root.is_relative_to(resolved_root)
                    if inside_repo or contains_repo:
                        raise ConfigValidationError(
                            f"workspace.root overlaps repo_root: "
                            f"{resolved_root} vs {repo_root}"
                        )
            unknown_ws = set(workspace.keys()) - {"export", "root", "auto"}
            if unknown_ws:
                raise ConfigValidationError(
                    f"workspace unknown keys: {sorted(unknown_ws)}"
                )

        if "scope_gate" in data:
            scope_gate = data["scope_gate"]
            if not isinstance(scope_gate, str) or scope_gate not in (
                "off",
                "observe",
                "enforce",
            ):
                raise ConfigValidationError(
                    "'scope_gate' must be 'off', 'observe' or 'enforce', "
                    f"got: {scope_gate!r}"
                )
        if "scope_gate_ignore" in data:
            scope_gate_ignore = data["scope_gate_ignore"]
            if not isinstance(scope_gate_ignore, list):
                raise ConfigValidationError(
                    "'scope_gate_ignore' must be a list of relative POSIX glob "
                    f"patterns, got: {scope_gate_ignore!r}"
                )
            for pattern in scope_gate_ignore:
                if not is_valid_scope_pattern(pattern):
                    raise ConfigValidationError(
                        "'scope_gate_ignore' must contain only relative POSIX "
                        "glob patterns without empty, '.' or '..' segments; "
                        f"invalid: {pattern!r}"
                    )

        if "evidence_mode" in data:
            evidence_mode = data["evidence_mode"]
            if not isinstance(evidence_mode, str) or evidence_mode not in (
                "off",
                "warn",
                "enforce",
            ):
                raise ConfigValidationError(
                    "'evidence_mode' must be 'off', 'warn' or 'enforce', "
                    f"got: {evidence_mode!r}"
                )

        if "policy_mode" in data and data["policy_mode"] not in ("observe", "enforce"):
            raise ConfigValidationError(
                "'policy_mode' must be 'observe' or 'enforce', "
                f"got: {data['policy_mode']!r}"
            )
        self._validate_policies(data)

        return data

    @staticmethod
    def _validate_policies(data: dict[str, Any]) -> None:
        """US-003: structural validation for the optional policies list."""
        if "policies" not in data:
            return
        policies = data["policies"]
        if policies is None:
            raise ConfigValidationError("'policies' must be a list of rules, got null")
        if not isinstance(policies, list):
            raise ConfigValidationError(f"'policies' must be a list, got {type(policies).__name__}")
        seen_ids: set[str] = set()
        for index, rule in enumerate(policies):
            if not isinstance(rule, dict):
                raise ConfigValidationError(f"policies[{index}]: must be a mapping")
            unknown_keys = set(rule) - {"id", "when", "action", "stage"}
            if unknown_keys:
                raise ConfigValidationError(
                    f"policies[{index}]: unknown keys: {sorted(unknown_keys)}"
                )
            if "stage" in rule and rule["stage"] not in ("preflight", "terminal"):
                raise ConfigValidationError(
                    f"policies[{index}].stage: must be 'preflight' or 'terminal'"
                )
            for key in ("id", "when"):
                value = rule.get(key)
                if not isinstance(value, str) or not value.strip():
                    raise ConfigValidationError(
                        f"policies[{index}].{key}: must be a non-empty string"
                    )
            action = rule.get("action")
            if action not in ("allow", "deny"):
                raise ConfigValidationError(
                    f"policies[{index}].action: must be 'allow' or 'deny'"
                )
            rule_id = rule["id"]
            if rule_id in seen_ids:
                raise ConfigValidationError(f"policies[{index}]: duplicate id '{rule_id}'")
            seen_ids.add(rule_id)


_DEFAULT_PHASE_ROLES = {
    0: "architect",
    "1a": "architect",
    "1b": "tester",
    2: "tester",
    3: "tester",
    4: "architect",
}

MINIMAL_EXECUTORS: tuple[str, ...] = (
    "claude-code",
    "codex",
    "opencode",
    "antigravity",
    "api",
)


def create_minimal_config(
    executor: str, *, strict: bool = False
) -> dict[str, Any]:
    """Build a minimal valid config mapping without Herdr or optional blocks."""
    normalized = executor.strip().lower()
    if normalized not in MINIMAL_EXECUTORS:
        allowed = ", ".join(MINIMAL_EXECUTORS)
        raise ConfigValidationError(
            f"Unsupported executor '{executor}' for --minimal. Valid: {allowed}"
        )
    config: dict[str, Any] = {
        "version": 2,
        "default_role": ConfigManager.DEFAULT_ROLE,
        "roles": {
            "architect": {"executor": normalized},
            "tester": {"executor": normalized},
        },
        "phase_roles": dict(_DEFAULT_PHASE_ROLES),
    }
    if strict:
        config["scope_gate"] = "enforce"
        config["evidence_mode"] = "enforce"
    return config


def create_default_config(
    existing: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a complete, valid config mapping seeded from ``existing`` values."""
    source = dict(existing or {})
    routing = source.get("model_routing") or {}

    roles = source.get("roles")
    if not roles:
        # Leave role models unset so ModelRouter selects the model per phase.
        roles = {
            "architect": {"executor": "api"},
            "tester": {"executor": "api"},
        }

    default_role = source.get("default_role") or ConfigManager.DEFAULT_ROLE
    if default_role not in roles:
        default_role = next(iter(roles), ConfigManager.DEFAULT_ROLE)

    herdr = deepcopy(ConfigManager._HERDR_DEFAULTS)
    herdr.update(source.get("herdr") or {})

    return {
        "version": source.get("version", 2),
        "default_role": default_role,
        "roles": roles,
        "phase_roles": source.get("phase_roles") or dict(_DEFAULT_PHASE_ROLES),
        "herdr": herdr,
        "model_routing": {
            "planner": routing.get("planner") or DEFAULT_MODEL_ROUTING.planner,
            "coder": routing.get("coder") or DEFAULT_MODEL_ROUTING.coder,
            "reviewer": routing.get("reviewer") or DEFAULT_MODEL_ROUTING.reviewer,
            "default": routing.get("default") or DEFAULT_MODEL_ROUTING.default,
        },
    }


def save_config(
    config: Mapping[str, Any],
    path: str | Path | None = None,
) -> Path:
    """Write ``config`` to ``path`` atomically and return the target path."""
    target = Path(path) if path is not None else get_working_dir() / "config.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = yaml.safe_dump(
        dict(config),
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )

    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=target.parent,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("# Poseidon configuration\n")
            handle.write("# Generated by `poseidon config init`.\n")
            handle.write(payload)
        os.replace(temp_name, target)
    except OSError:
        Path(temp_name).unlink(missing_ok=True)
        raise

    return target
