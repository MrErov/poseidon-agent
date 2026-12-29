"""Poseidón phase execution core (orchestrator)."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import stat
import threading
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from rich.console import Console
from rich.markdown import Markdown

from poseidon._litellm import litellm  # noqa: F401 - re-exported for tests
from poseidon.artifact_contract import validate_phase_artifact
from poseidon.artifacts import round_for_path
from poseidon.config_manager import ConfigManager
from poseidon.delegator import LocalCLIDelegator
from poseidon.evidence import (
    build_human_override,
    build_run_manifest,
    hash_file,
    write_run_manifest,
)
from poseidon.exceptions import (
    ArtifactSaveError,
    ArtifactValidationError,
    CompletionError,  # noqa: F401 - re-exported for backward compatibility
    ConfigValidationError,
    GateError,  # noqa: F401 - re-exported for backward compatibility
    IllegalTransitionError,
    InputValidationError,
    PolicyViolationError,
    PoseidonError,  # noqa: F401 - re-exported for backward compatibility
    ScopeViolationError,
    TestEvidenceError,
)
from poseidon.execution_engine import ExecutionEngine
from poseidon.goldfish_contract import (
    CONTEXT_DOC_PATTERN,
    validate_spec_for_goldfish,
)
from poseidon.herdr_delegator import HerdrDelegator
from poseidon.hygiene import apply_moves, plan_retention
from poseidon.metrics import build_run_metrics, export_otlp_metrics
from poseidon.model_router import DEFAULT_MODEL_ROUTING, ModelRouter, ModelRouting
from poseidon.notifications import notify_run_end
from poseidon.prompt_builder import PromptBuilder
from poseidon.provision import SKILL_FILES, resolve_effective_skill
from poseidon.scope_gate import (
    builtin_scope,
    evaluate_scope,
    parse_write_scope,
    snapshot_workspace,
    write_scope_report,
)
from poseidon.snapshots import EXCLUDED_DIRS
from poseidon.spec_state_machine import SpecStateMachine
from poseidon.tdd_evidence import (
    DEFAULT_OVERRIDE_REASON,
    evidence_path_for_artifact,
    extract_test_paths,
    parse_test_command,
    run_test_command,
    utc_timestamp,
    validate_test_paths,
    write_tdd_evidence,
)
from poseidon.types import (
    _ALLOWED_GATE_STATUSES,
    _LOCAL_EXECUTORS,
    _PHASE_ALIASES,
    _PHASE_KINDS_BY_PREFIX,
    _PHASE_PATTERN,
    SpecStatus,
    _split_frontmatter,
)
from poseidon.utils import (
    clear_run_context,
    create_dashboard,
    evaluate_policy,
    evaluate_policy_stage,
    event_chain_snapshot,
    flush_otlp_events,
    get_working_dir,
    log_event,
    set_run_context,
)

MAX_AUDIT_ROUNDS = 3
MAX_BOOTSTRAPPED_SCOPE_FILES = 25
_ODD_GATE_STATUSES: set[str] = {
    SpecStatus.APPROVED.value,
    SpecStatus.IMPLEMENTED.value,
}
_DRIFT_GATE_STATUSES: set[str] = {
    SpecStatus.IMPLEMENTED.value,
    SpecStatus.OBSERVED.value,
}
_DEFAULT_OVERRIDE_REASON = "audit limit override"
_SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class PhaseRunner:
    """Orchestrate phase execution across StateMachine, PromptBuilder, and ExecutionEngine."""

    def __init__(
        self,
        console: Console | None = None,
        delegator: LocalCLIDelegator | None = None,
        herdr_delegator: HerdrDelegator | None = None,
        model_router: ModelRouter | None = None,
        model_routing: ModelRouting | None = None,
    ) -> None:
        self.console = console or Console()
        self.state_machine = SpecStateMachine(console=self.console)
        self.prompt_builder = PromptBuilder(console=self.console)
        self.execution_engine = ExecutionEngine(
            console=self.console, delegator=delegator, herdr_delegator=herdr_delegator
        )
        # Backward compatibility: expose delegator directly
        self.delegator = self.execution_engine.delegator
        # Session directory for API resume
        self._session_dir = get_working_dir() / ".poseidon" / "sessions"
        self._session_dir.mkdir(parents=True, exist_ok=True)
        # Model routing
        if model_router is not None:
            self.model_router = model_router
        elif model_routing is not None:
            self.model_router = ModelRouter(model_routing)
        else:
            self.model_router = ModelRouter(DEFAULT_MODEL_ROUTING)
        self._last_verdict: str | None = None
        self.last_run_result: dict[str, Any] | None = None

    def _session_file_path(self, phase: str, session_id: str | None = None) -> Path:
        """Get the session file path for a phase."""
        if session_id:
            return self._session_dir / f"session_{phase}_{session_id}.json"
        # Auto-find latest session for phase
        pattern = f"session_{phase}_*.json"
        sessions = sorted(
            self._session_dir.glob(pattern),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if sessions:
            return sessions[0]
        return self._session_dir / f"session_{phase}_{int(time.time())}.json"

    def _save_session(
        self,
        phase: str,
        messages: list[dict[str, str]],
        spec_path: str | None,
        context_path: str | None,
        model_name: str | None,
        executor: str,
    ) -> Path:
        """Save session state for potential resume."""
        session_data = {
            "phase": phase,
            "messages": messages,
            "spec_path": spec_path,
            "context_path": context_path,
            "model_name": model_name,
            "executor": executor,
            "timestamp": time.time(),
        }
        session_file = self._session_file_path(phase)
        try:
            session_file.write_text(json.dumps(session_data, indent=2), encoding="utf-8")
        except OSError:
            pass  # Best effort
        return session_file

    def _load_session(self, session_file: Path) -> dict[str, Any] | None:
        """Load session state from a regular non-symlink file inside ``_session_dir``."""
        try:
            mode = os.lstat(session_file).st_mode
        except OSError:
            return None
        if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
            return None
        try:
            data = json.loads(session_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        raw_messages = data.get("messages")
        if raw_messages is not None and (
            not isinstance(raw_messages, list)
            or not all(
                isinstance(msg, dict)
                and isinstance(msg.get("role"), str)
                and isinstance(msg.get("content"), str)
                for msg in raw_messages
            )
        ):
            data = {**data, "messages": None}
        return data

    def run(
        self,
        phase: str,
        spec_path: str | None,
        model_name: str | None = None,
        context_path: str | None = None,
        executor: str = "api",
        herdr_agent: str | None = None,
        cancel_event: threading.Event | None = None,
        resume_session: str | None = None,
        force: bool = False,
        approved_by: str | None = None,
        override_reason: str | None = None,
        scope_gate: str | None = None,
        test_command: str | None = None,
        allow_unverified_tdd: bool = False,
        *,
        verify_only: bool = False,
    ) -> str:
        """Validate and run a phase with run correlation and an OTLP flush."""
        self._last_verdict = None
        self.last_run_result = None
        executor = executor.strip().lower()
        if executor != "api" and executor not in _LOCAL_EXECUTORS | {"herdr"}:
            raise InputValidationError(f"Unsupported executor: '{executor}'.")

        if verify_only:
            if self._canonical_phase_id(phase) != "2":
                raise InputValidationError("--verify-only requires --phase 2.")
            if resume_session is not None:
                raise InputValidationError(
                    "--verify-only cannot be combined with --resume."
                )
            if allow_unverified_tdd:
                raise InputValidationError(
                    "--verify-only cannot be combined with --allow-unverified-tdd."
                )
            if scope_gate not in (None, "off"):
                raise InputValidationError(
                    "--verify-only cannot be combined with --scope-gate."
                )
            model_name = None
            self.execution_engine.last_usage = None
        else:
            if model_name is None and executor == "api":
                model_name = self.model_router.resolve(phase)

            if executor == "api" and not (model_name and model_name.strip()):
                raise InputValidationError(
                    "The --model parameter is required when executor='api'."
                )
        if cancel_event is not None and cancel_event.is_set():
            raise InputValidationError("Execution cancelled before start.")
        if resume_session is not None and self._canonical_phase_id(phase) == "1b":
            raise InputValidationError(
                "Phase 1b (goldfish) cannot be resumed because blind audits "
                "require a fresh session."
            )

        run_started = time.monotonic()
        working_dir = get_working_dir().resolve()
        run_context = self._build_run_context(
            phase, spec_path, model_name, executor, resume_session
        )
        set_run_context(**run_context)
        self._last_message_count = 0
        self._last_response_length = 0
        self._last_artifact_path: Path | None = None
        self._tdd_evidence_path: Path | None = None
        self._human_override_reason: str | None = None
        self._human_override: dict[str, Any] | None = None
        spec_input_hash = self._spec_input_hash(phase, spec_path, working_dir)
        config_manager = ConfigManager()
        config_file = config_manager.config_path
        config_abs = config_file if config_file.is_absolute() else working_dir / config_file
        config_hash = hash_file(config_abs)
        config_manifest_path = (
            self._relative_posix(config_abs, working_dir)
            if config_hash is not None and config_manager.config_source == "local"
            else None
        )
        outcome: dict[str, Any] = {"status": "error", "error": None, "error_type": None}
        policy_config: dict[str, Any] | None = None
        preflight_blocked = False
        policy_violation: PolicyViolationError | None = None
        scope_gate_mode = "off"
        scope_gate_ignore: tuple[str, ...] = ()
        evidence_mode = "off"
        try:
            try:
                policy_config = ConfigManager().load()
            except ConfigValidationError:
                raise
            except Exception as exc:
                log_event(
                    "error",
                    error=f"policy config load failed: {exc}",
                    error_type=type(exc).__name__,
                    phase=phase,
                )

            if verify_only:
                scope_gate_mode = "off"
                evidence_mode = "enforce"
            else:
                scope_gate_mode, scope_gate_ignore = self._resolve_scope_gate(
                    scope_gate,
                    policy_config if isinstance(policy_config, dict) else None,
                )
                evidence_mode = self._resolve_evidence_mode(
                    policy_config if isinstance(policy_config, dict) else None
                )

            if policy_config is not None and self._has_policy_stage(
                policy_config, "preflight"
            ):
                preflight_event = {
                    **run_context,
                    "phase": phase,
                    "event": "phase_start",
                }
                try:
                    decision = evaluate_policy_stage(
                        preflight_event, policy_config, stage="preflight"
                    )
                except Exception as exc:
                    log_event(
                        "error",
                        error=f"policy evaluation failed: {exc}",
                        error_type=type(exc).__name__,
                        phase=phase,
                    )
                else:
                    if decision and decision.get("enforced"):
                        preflight_blocked = True
                        raise PolicyViolationError(
                            f"Policy violation: preflight rule "
                            f"'{decision['rule_id']}' denied the run."
                        )

            result = self._run_phase(
                phase,
                spec_path,
                model_name,
                context_path,
                executor,
                herdr_agent,
                cancel_event,
                resume_session,
                force,
                approved_by,
                override_reason,
                spec_input_hash,
                scope_gate_mode=scope_gate_mode,
                scope_gate_ignore=scope_gate_ignore,
                evidence_mode=evidence_mode,
                test_command=test_command,
                allow_unverified_tdd=allow_unverified_tdd,
                run_id=str(run_context["run_id"]),
                verify_only=verify_only,
            )
            outcome["status"] = "success"
            return result
        except Exception as exc:
            outcome["error"] = str(exc)
            outcome["error_type"] = type(exc).__name__
            raise
        finally:
            outcome["message_count"] = self._last_message_count
            outcome["response_length"] = self._last_response_length
            if not preflight_blocked and policy_config is not None:
                decision = self._evaluate_run_policies(
                    phase, outcome, run_context, policy_config
                )
                if decision and decision.get("enforced"):
                    message = (
                        f"Policy violation: terminal rule "
                        f"'{decision['rule_id']}' denied the run."
                    )
                    outcome["status"] = "error"
                    outcome["error"] = message
                    outcome["error_type"] = "PolicyViolationError"
                    policy_violation = PolicyViolationError(message)
            elapsed = round(max(0.0, time.monotonic() - run_started), 3)
            self.last_run_result = {
                "run_id": str(run_context["run_id"]),
                "phase": str(run_context["phase_id"]),
                "executor": str(run_context["executor"]),
                "model": str(run_context["model"]).strip() or None,
                "spec_path": spec_path,
                "artifact_path": self._last_artifact_path,
                "tdd_evidence_path": self._tdd_evidence_path,
                "verdict": self._last_verdict,
                "duration_seconds": elapsed,
                "usage": getattr(self.execution_engine, "last_usage", None),
            }
            try:
                # Metrics have their own best-effort budget and never prevent the
                # certified trace flush or context cleanup from running.
                run_metrics = build_run_metrics(
                    outcome,
                    run_context,
                    usage=getattr(self.execution_engine, "last_usage", None),
                    duration_seconds=elapsed,
                    human_override_reason=self._human_override_reason,
                )
                export_otlp_metrics(run_metrics)
            except Exception as exc:
                log_event(
                    "error",
                    error=f"OTLP metrics export failed: {exc}",
                    error_type=type(exc).__name__,
                    phase=phase,
                )
            try:
                flush_otlp_events()
            except Exception:
                pass
            try:
                self._write_evidence_manifest(
                    phase=phase,
                    run_context=run_context,
                    outcome=outcome,
                    spec_path=spec_path,
                    working_dir=working_dir,
                    spec_input_hash=spec_input_hash,
                    config_path=config_manifest_path,
                    config_hash=config_hash,
                )
            finally:
                try:
                    clear_run_context()
                finally:
                    try:
                        notify_run_end(
                            phase=phase,
                            status=outcome["status"],
                            error_type=outcome["error_type"],
                            run_context=run_context,
                        )
                    except Exception:
                        pass
            if policy_violation is not None:
                raise policy_violation

    @staticmethod
    def _resolve_scope_gate(
        override: str | None, config: dict[str, Any] | None
    ) -> tuple[str, tuple[str, ...]]:
        modes = {"off", "observe", "enforce"}
        if override is not None:
            if not isinstance(override, str) or override not in modes:
                raise InputValidationError(
                    f"invalid scope_gate: {override!r}; "
                    "expected off, observe or enforce"
                )
            mode = override
        else:
            configured = (config or {}).get("scope_gate", "off")
            mode = configured if isinstance(configured, str) and configured in modes else "off"
        raw_ignored = (config or {}).get("scope_gate_ignore", [])
        ignored = (
            tuple(pattern for pattern in raw_ignored if isinstance(pattern, str))
            if isinstance(raw_ignored, list)
            else ()
        )
        return mode, ignored

    @staticmethod
    def _resolve_evidence_mode(config: dict[str, Any] | None) -> str:
        configured = (config or {}).get("evidence_mode", "off")
        return (
            configured
            if isinstance(configured, str)
            and configured in {"off", "warn", "enforce"}
            else "off"
        )

    @staticmethod
    def _has_policy_stage(config: dict[str, Any], stage: str) -> bool:
        for rule in config.get("policies") or []:
            if (rule.get("stage") or "terminal") == stage:
                return True
        return False

    def _evaluate_run_policies(
        self,
        phase: str,
        outcome: dict[str, Any],
        run_context: dict[str, Any],
        config: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Evaluate terminal policies against the run's final event (US-003)."""
        if not self._has_policy_stage(config, "terminal"):
            return None

        final_event = {
            **run_context,
            "phase": phase,
            "message_count": outcome["message_count"],
            "response_length": outcome["response_length"],
            "error": outcome["error"],
            "error_type": outcome["error_type"],
            "status": outcome["status"],
            "event": "phase_end" if outcome["status"] == "success" else "error",
        }
        try:
            return evaluate_policy(final_event, config)
        except Exception as exc:
            log_event(
                "error",
                error=f"policy evaluation failed: {exc}",
                error_type=type(exc).__name__,
                phase=phase,
            )
            return None

    def _build_run_context(
        self,
        phase: str,
        spec_path: str | None,
        model_name: str | None,
        executor: str,
        resume_session: str | None,
    ) -> dict[str, Any]:
        """Compute the eight correlation values once for one phase run."""
        return {
            "run_id": str(uuid.uuid4()),
            "phase_id": self._canonical_phase_id(phase),
            "attempt": 2 if resume_session else 1,
            "spec_hash": self._spec_hash(phase, spec_path),
            "executor": executor,
            "model": model_name or "",
            "policy_version": self._policy_version(),
            "parent_span_id": self._traceparent_parent_id(os.environ.get("TRACEPARENT", "")),
        }

    @staticmethod
    def _canonical_phase_id(phase: str) -> str:
        normalized = phase.strip().lower()
        if normalized in {"0", "00", "context"} or normalized.startswith("00-"):
            return "0"
        if normalized in {"1a", "spec"} or normalized.startswith("01-"):
            return "1a"
        if "1b" in normalized or "goldfish" in normalized or normalized.startswith("02-"):
            return "1b"
        if normalized == "2" or "tdd" in normalized or normalized.startswith("03-"):
            return "2"
        if normalized in {"3", "odd"} or normalized.startswith("04-"):
            return "3"
        if normalized in {"4", "drift"} or normalized.startswith("05-"):
            return "4"
        return normalized

    def _spec_hash(self, phase: str, spec_path: str | None) -> str:
        if self._canonical_phase_id(phase) == "0" or not spec_path:
            return ""
        try:
            return hashlib.sha256(Path(spec_path).read_bytes()).hexdigest()[:12]
        except OSError:
            return ""

    @staticmethod
    def _policy_version() -> str:
        try:
            value = ConfigManager().load().get("version")
        except Exception:
            return "0.0.0"
        if not isinstance(value, (str, int, float, bool)):
            return "0.0.0"
        return str(value).strip() or "0.0.0"

    @staticmethod
    def _traceparent_parent_id(traceparent: str) -> str:
        match = re.fullmatch(
            r"00-[0-9a-fA-F]{32}-([0-9a-fA-F]{16})-[0-9a-fA-F]{2}",
            traceparent.strip(),
        )
        return match.group(1) if match else ""

    @staticmethod
    def _relative_posix(path: Path, root: Path) -> str:
        resolved = path if path.is_absolute() else root / path
        try:
            resolved = resolved.resolve()
        except OSError:
            resolved = resolved.absolute()
        try:
            return resolved.relative_to(root).as_posix()
        except ValueError:
            try:
                return Path(os.path.relpath(resolved, root)).as_posix()
            except ValueError:
                return resolved.as_posix()

    def _spec_input_hash(
        self, phase: str, spec_path: str | None, working_dir: Path
    ) -> str | None:
        if not spec_path or self._canonical_phase_id(phase) in {"0", "1a"}:
            return None
        candidate = Path(spec_path)
        return hash_file(
            candidate if candidate.is_absolute() else working_dir / candidate
        )

    def _write_evidence_manifest(
        self,
        *,
        phase: str,
        run_context: dict[str, Any],
        outcome: dict[str, Any],
        spec_path: str | None,
        working_dir: Path,
        spec_input_hash: str | None,
        config_path: str | None,
        config_hash: str | None,
    ) -> None:
        """Build and write the run manifest; never changes the run outcome."""
        try:
            spec_abs: Path | None = None
            spec_manifest_path: str | None = None
            if spec_path:
                candidate = Path(spec_path)
                spec_abs = (
                    candidate
                    if candidate.is_absolute()
                    else working_dir / candidate
                )
                spec_manifest_path = self._relative_posix(spec_abs, working_dir)

            artifact_abs = self._last_artifact_path
            artifact_manifest_path = (
                self._relative_posix(artifact_abs, working_dir)
                if artifact_abs is not None
                else None
            )
            evidence_abs = self._tdd_evidence_path
            evidence_manifest_path = (
                self._relative_posix(evidence_abs, working_dir)
                if evidence_abs is not None
                else None
            )
            event_count, events_hash = event_chain_snapshot()
            manifest = build_run_manifest(
                phase=phase,
                run_context=run_context,
                outcome=outcome,
                spec_path=spec_manifest_path,
                spec_input_hash=spec_input_hash,
                spec_hash=hash_file(spec_abs) if spec_abs is not None else None,
                config_path=config_path,
                config_hash=config_hash,
                artifact_path=artifact_manifest_path,
                artifact_hash=(
                    hash_file(artifact_abs) if artifact_abs is not None else None
                ),
                event_count=event_count,
                events_hash=events_hash,
                human_override=self._human_override,
                tdd_evidence_path=evidence_manifest_path,
                tdd_evidence_hash=(
                    hash_file(evidence_abs) if evidence_abs is not None else None
                ),
            )
            write_run_manifest(
                manifest, evidence_dir=working_dir / ".poseidon" / "evidence"
            )
        except Exception as exc:
            log_event(
                "error",
                error=f"could not write the evidence manifest: {exc}",
                error_type=type(exc).__name__,
                phase=phase,
            )

    @staticmethod
    def _is_test_rel(rel_posix: str) -> bool:
        if rel_posix.endswith((".spec.md", ".evidence.json")):
            return False
        basename = rel_posix.rsplit("/", 1)[-1]
        return any(
            fnmatch.fnmatchcase(basename, pattern)
            for pattern in ("test_*.py", "*_test.py", "*.test.*", "*.spec.*")
        )

    @classmethod
    def _discover_verify_only_tests(
        cls, root: Path, write_scope_patterns: list[str]
    ) -> list[str]:
        workspace_files: list[str] = []
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            current_dir = Path(dirpath)
            safe_dirs: list[str] = []
            for name in sorted(dirnames):
                if name in EXCLUDED_DIRS or name.startswith(".env"):
                    continue
                candidate_dir = current_dir / name
                try:
                    dir_mode = os.lstat(candidate_dir).st_mode
                except OSError:
                    continue
                if stat.S_ISLNK(dir_mode) or not stat.S_ISDIR(dir_mode):
                    continue
                safe_dirs.append(name)
            dirnames[:] = safe_dirs

            for filename in sorted(filenames):
                if filename.startswith(".env"):
                    continue
                candidate = current_dir / filename
                try:
                    file_mode = os.lstat(candidate).st_mode
                except OSError:
                    continue
                if stat.S_ISLNK(file_mode) or not stat.S_ISREG(file_mode):
                    continue
                try:
                    rel_posix = candidate.relative_to(root).as_posix()
                except ValueError:
                    continue
                workspace_files.append(rel_posix)

        if write_scope_patterns:
            matched = [
                rel_posix
                for rel_posix in workspace_files
                if cls._is_test_rel(rel_posix)
                and any(
                    fnmatch.fnmatchcase(rel_posix, pattern)
                    for pattern in write_scope_patterns
                )
            ]
        else:
            matched = [
                rel_posix
                for rel_posix in workspace_files
                if rel_posix.startswith("tests/") and cls._is_test_rel(rel_posix)
            ]
        return sorted(set(matched))

    def _run_verify_only_tdd(
        self,
        *,
        phase: str,
        spec_path: str | None,
        context_file: Path | None,
        executor: str,
        test_command: str | None,
        run_id: str | None,
    ) -> str:
        from poseidon.status import resolve_confined_spec

        if self._canonical_phase_id(phase) != "2":
            raise InputValidationError("--verify-only requires --phase 2.")

        root = get_working_dir().resolve()
        raw_spec = (spec_path or "").strip()
        if (
            not raw_spec
            or "\\" in raw_spec
            or raw_spec.startswith("/")
            or re.match(r"^[A-Za-z]:", raw_spec) is not None
        ):
            raise InputValidationError(
                f"Specification path is invalid or outside workspace: {spec_path!r}"
            )
        cursor = root
        for segment in raw_spec.split("/"):
            if segment in {"", ".", ".."}:
                raise InputValidationError(
                    f"Specification path is invalid or outside workspace: {spec_path!r}"
                )
            cursor = cursor / segment
            try:
                seg_mode = os.lstat(cursor).st_mode
            except OSError as exc:
                raise InputValidationError(
                    f"Specification file not found: {spec_path}"
                ) from exc
            if stat.S_ISLNK(seg_mode):
                raise InputValidationError(
                    f"Specification path must not be a symlink: {spec_path}"
                )
        resolved_spec, spec_err = resolve_confined_spec(raw_spec, root)
        if spec_err is not None or resolved_spec is None:
            raise InputValidationError(
                f"Specification path is invalid or outside workspace: {spec_path!r}"
            )

        self.state_machine.validate_gate(str(resolved_spec), _ALLOWED_GATE_STATUSES)
        write_scope_patterns = parse_write_scope(resolved_spec)
        tdd_test_command = parse_test_command(resolved_spec, override=test_command)

        tdd_artifact_path = self._artifact_path("tdd", resolved_spec, context_file)
        if tdd_artifact_path is None:
            raise InputValidationError("Could not resolve TDD artifact path.")

        valid_paths: list[str] = []
        invalid_paths: list[str] = []
        exit_code: int | None = None
        timed_out = False
        stdout = ""
        stderr = ""

        if tdd_test_command is None:
            evidence_status = "missing-command"
        else:
            valid_paths = self._discover_verify_only_tests(root, write_scope_patterns)
            if not valid_paths:
                evidence_status = "invalid-paths"
                invalid_paths = ["<no-confined-test-files>"]
            else:
                command_result = run_test_command(tdd_test_command, cwd=root)
                exit_code = command_result.exit_code
                timed_out = command_result.timed_out
                stdout = command_result.stdout
                stderr = command_result.stderr
                evidence_status = (
                    "passed" if exit_code == 0 and not timed_out else "failed"
                )

        verified = evidence_status == "passed"
        ts = utc_timestamp()
        evidence_path = evidence_path_for_artifact(tdd_artifact_path)
        spec_rel = self._relative_posix(resolved_spec, root)
        artifact_rel = self._relative_posix(tdd_artifact_path, root)
        evidence_relative = self._relative_posix(evidence_path, root)
        payload = {
            "schema_version": 1,
            "kind": "tdd-evidence",
            "run_id": run_id or str(uuid.uuid4()),
            "phase": phase,
            "spec_path": spec_rel,
            "tdd_artifact_path": artifact_rel,
            "test_command": tdd_test_command,
            "test_paths": valid_paths,
            "invalid_paths": invalid_paths,
            "status": evidence_status,
            "verified": verified,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "stdout": stdout,
            "stderr": stderr,
            "override": None,
            "generated_at": ts,
        }
        self._tdd_evidence_path = write_tdd_evidence(root, evidence_path, payload)

        if not verified:
            if evidence_status == "missing-command":
                reason = "missing test_command"
            elif evidence_status == "invalid-paths":
                reason = f"invalid test paths: {', '.join(invalid_paths)}"
            elif timed_out:
                reason = "test command timed out"
            else:
                reason = f"test command failed with exit code {exit_code}"
            raise TestEvidenceError(
                f"unverified TDD evidence: {reason}; evidence: {evidence_relative}"
            )

        frontmatter_data = {
            "phase": "tdd",
            "test_plan": spec_rel,
            "tests": [
                {"name": Path(rel_path).stem, "path": rel_path}
                for rel_path in valid_paths
            ],
            "passed": True,
            "timestamp": ts,
        }
        fm_yaml = yaml.safe_dump(frontmatter_data, sort_keys=False).strip()
        content = (
            f"---\n{fm_yaml}\n---\n\n"
            "# TDD Verification Report (`--verify-only`)\n\n"
            f"- **Spec:** `{spec_rel}`\n"
            f"- **Test command:** `{tdd_test_command}`\n"
            "- **Exit code:** `0`\n"
            f"- **Verified test files:** {len(valid_paths)}\n"
        )
        self._last_response_length = len(content)
        self.console.print(Markdown(content))
        artifact_path = self._save_artifact(
            "tdd", content, resolved_spec, context_file
        )
        self._last_artifact_path = artifact_path
        self._update_spec_metadata(resolved_spec, content, artifact_path, "tdd")

        from poseidon.workspace import WorkspaceConfig, auto_export_if_enabled

        try:
            data = ConfigManager().load()
            ws_config = WorkspaceConfig.normalize(data.get("workspace"))
            auto_export_if_enabled(ws_config, phase)
        except Exception:
            pass

        log_event(
            "phase_end",
            phase=phase,
            executor=executor,
            status="success",
            artifact_path=str(artifact_path) if artifact_path else None,
        )
        return content

    def _run_phase(
        self,
        phase: str,
        spec_path: str | None,
        model_name: str | None = None,
        context_path: str | None = None,
        executor: str = "api",
        herdr_agent: str | None = None,
        cancel_event: threading.Event | None = None,
        resume_session: str | None = None,
        force: bool = False,
        approved_by: str | None = None,
        override_reason: str | None = None,
        spec_input_hash: str | None = None,
        *,
        scope_gate_mode: str = "off",
        scope_gate_ignore: tuple[str, ...] = (),
        evidence_mode: str = "off",
        test_command: str | None = None,
        allow_unverified_tdd: bool = False,
        run_id: str | None = None,
        verify_only: bool = False,
    ) -> str:
        """Execute a phase after validation and run-context setup."""
        log_event(
            "phase_start",
            phase=phase,
            executor=executor,
            model=model_name,
            spec_path=spec_path,
            context_path=context_path,
        )

        if verify_only:
            context_file = Path(context_path) if context_path else None
            return self._run_verify_only_tdd(
                phase=phase,
                spec_path=spec_path,
                context_file=context_file,
                executor=executor,
                test_command=test_command,
                run_id=run_id,
            )

        phase_file = self._resolve_phase_file(phase)
        phase_kind = self._phase_kind(phase, phase_file)
        spec_file = Path(spec_path) if spec_path else None
        context_file = Path(context_path) if context_path else None

        if phase_kind == "goldfish":
            self._check_audit_limit(
                spec_file,
                force,
                approved_by,
                override_reason,
                spec_input_hash,
            )

        # Validate gates using the resolved phase_kind
        if phase_kind == "tdd":
            self.state_machine.validate_gate(spec_path, _ALLOWED_GATE_STATUSES)
        elif phase_kind == "odd":
            self.state_machine.validate_gate(spec_path, _ODD_GATE_STATUSES)
        elif phase_kind == "drift":
            self.state_machine.validate_gate(spec_path, _DRIFT_GATE_STATUSES)

        self._ensure_file(
            phase_file,
            f"Cold memory not found for phase '{phase}': {phase_file}",
        )
        cold_memory = self._read_file(phase_file, "cold memory")

        specification: str | None = None
        if spec_file is not None and phase_kind != "spec":
            # For phase 1a (spec writer), the spec is the OUTPUT, not input.
            self._ensure_file(
                spec_file, f"Specification file not found: {spec_file}"
            )
            specification = self._read_file(spec_file, "the specification")

        context: str | None = None
        if context_file is not None:
            self._ensure_file(
                context_file, f"Context file not found: {context_file}"
            )
            context = self._read_file(context_file, "the context")

        if phase_kind == "goldfish" and specification is not None:
            validate_spec_for_goldfish(
                specification, root=get_working_dir(), today=date.today()
            )

        if context is None and spec_file is not None and specification is not None:
            if phase_kind == "goldfish":
                context = self._bootstrap_goldfish_context(
                    spec_file, specification, context_file
                )
            elif phase_kind == "drift":
                context = self._bootstrap_drift_context(spec_file, context_file)

        graph_context = self.prompt_builder.fetch_graph_context_if_needed(
            phase_kind, spec_file, context_file
        )

        if phase_kind == "goldfish":
            self.console.print("Isolating memory for Goldfish", style="bold yellow")

        evidence_mode = (
            evidence_mode
            if evidence_mode in {"off", "warn", "enforce"}
            else "off"
        )
        tdd_test_command: str | None = None
        evidence_override: dict[str, str] | None = None
        tdd_evidence_artifact_path: Path | None = None
        if phase_kind == "tdd" and evidence_mode != "off":
            tdd_test_command = parse_test_command(spec_file, override=test_command)
            if allow_unverified_tdd:
                actor = approved_by.strip() if isinstance(approved_by, str) else ""
                if not actor:
                    raise InputValidationError(
                        "--allow-unverified-tdd requires --approved-by NAME."
                    )
                if override_reason is not None and (
                    not isinstance(override_reason, str)
                    or not override_reason.strip()
                ):
                    raise InputValidationError("--override-reason must not be blank.")
                evidence_override = {
                    "approved_by": actor,
                    "reason": (
                        override_reason.strip()
                        if isinstance(override_reason, str)
                        else DEFAULT_OVERRIDE_REASON
                    ),
                }
            elif override_reason is not None and (
                not isinstance(override_reason, str) or not override_reason.strip()
            ):
                raise InputValidationError("--override-reason must not be blank.")
            tdd_evidence_artifact_path = self._artifact_path(
                "tdd", spec_file, context_file
            )

        scope_state: tuple[Path, str, tuple[str, ...]] | None = None
        if scope_gate_mode != "off":
            scope_root = get_working_dir().resolve()
            scope_artifact_path = self._artifact_path(
                phase_kind, spec_file, context_file
            )
            write_scope_patterns = (
                parse_write_scope(spec_file) if spec_file is not None else []
            )
            allowed_patterns = tuple(
                sorted(
                    set(builtin_scope(phase_kind, scope_artifact_path, scope_root))
                    | set(write_scope_patterns)
                )
            )
            snapshot_id = snapshot_workspace(scope_root)
            scope_state = (scope_root, snapshot_id, allowed_patterns)

        artifact_path = (
            self._artifact_path(phase_kind, spec_file, context_file)
            if phase_kind != "tdd"
            and (executor == "herdr" or executor in _LOCAL_EXECUTORS)
            else None
        )

        # Handle session resume
        resumed_messages = None
        if resume_session and executor == "api":
            session_root = self._session_dir.resolve()
            raw_resume = Path(resume_session)
            if raw_resume.is_absolute():
                candidate = raw_resume
            elif "\\" in resume_session or "/" in resume_session or resume_session in {".", ".."}:
                raise InputValidationError(
                    f"Invalid resume session identifier: '{resume_session}'."
                )
            else:
                candidate = session_root / resume_session
            if ".." in raw_resume.parts:
                raise InputValidationError(
                    f"Invalid resume session identifier: '{resume_session}'."
                )
            try:
                resolved_candidate = candidate.resolve()
            except (OSError, RuntimeError) as exc:
                raise InputValidationError(
                    f"Invalid resume session identifier: '{resume_session}'."
                ) from exc
            if resolved_candidate.parent != session_root:
                raise InputValidationError(
                    f"Invalid resume session identifier: '{resume_session}'."
                )
            session_file = candidate
            if not raw_resume.is_absolute() and not session_file.is_file():
                if _SESSION_ID_PATTERN.fullmatch(resume_session) is None:
                    raise InputValidationError(
                        f"Invalid resume session identifier: '{resume_session}'."
                    )
                session_file = self._session_file_path(phase, resume_session)
            session_data = self._load_session(session_file)
            if session_data and session_data.get("messages") is not None:
                resumed_messages = session_data.get("messages")
                self.console.print(f"[cyan]📂 Resumed session from {session_file.name}[/cyan]")
            else:
                self.console.print(
                    f"[yellow]⚠️ Session file not found or invalid: {resume_session}[/yellow]"
                )

        messages = self.prompt_builder.build_messages(
            phase=phase,
            spec_path=spec_file,
            cold_memory=cold_memory,
            specification=specification,
            context=context,
            graph_context=graph_context,
            artifact_path=artifact_path,
            preserve_spec_state=phase_kind == "tdd",
            phase_kind=phase_kind,
            resumed_messages=resumed_messages,
        )
        self._last_message_count = len(messages)

        log_event(
            "llm_call",
            phase=phase,
            executor=executor,
            model=model_name,
            message_count=len(messages),
        )

        try:
            content = self.execution_engine.execute(
                messages,
                executor,
                model_name,
                herdr_agent,
                phase_kind=phase_kind,
                artifact_path=artifact_path,
                cancel_event=cancel_event,
            )
        except Exception as exc:
            log_event(
                "error",
                phase=phase,
                executor=executor,
                error=str(exc),
                error_type=type(exc).__name__,
            )
            raise

        self._last_response_length = len(content)
        response_event: dict[str, Any] = {
            "phase": phase,
            "executor": executor,
            "response_length": len(content),
        }
        step_count = getattr(self.execution_engine, "last_step_count", None)
        if step_count is not None:
            response_event["step_count"] = step_count
        log_event("llm_response", **response_event)

        if scope_state is not None:
            scope_root, snapshot_id, allowed_patterns = scope_state
            evaluation = evaluate_scope(
                scope_root,
                snapshot_id,
                allowed=allowed_patterns,
                ignored=scope_gate_ignore,
            )
            report_rel = write_scope_report(
                scope_root,
                run_id=run_id or str(uuid.uuid4()),
                phase=phase,
                phase_kind=phase_kind,
                mode=scope_gate_mode,
                evaluation=evaluation,
            )
            if scope_gate_mode == "enforce" and evaluation.violations:
                raise ScopeViolationError(
                    f"scope violation: {', '.join(evaluation.violations)}; "
                    f"report: {report_rel}"
                )

        if (
            phase_kind == "tdd"
            and evidence_mode != "off"
            and tdd_evidence_artifact_path is not None
        ):
            root = get_working_dir().resolve()
            clean_for_evidence = self._strip_markdown_fences(content)
            self._validate_artifact(
                "tdd", clean_for_evidence, spec_file, tdd_evidence_artifact_path
            )
            declared_paths = extract_test_paths(clean_for_evidence)
            valid_paths, invalid_paths = validate_test_paths(root, declared_paths)
            evidence_status = "passed"
            exit_code: int | None = None
            timed_out = False
            stdout = ""
            stderr = ""
            if invalid_paths:
                evidence_status = "invalid-paths"
            elif tdd_test_command is None:
                evidence_status = "missing-command"
            else:
                command_result = run_test_command(tdd_test_command, cwd=root)
                exit_code = command_result.exit_code
                timed_out = command_result.timed_out
                stdout = command_result.stdout
                stderr = command_result.stderr
                evidence_status = (
                    "passed"
                    if exit_code == 0 and not timed_out
                    else "failed"
                )
            verified = evidence_status == "passed"
            evidence_path = evidence_path_for_artifact(tdd_evidence_artifact_path)
            spec_rel = (
                self._relative_posix(spec_file, root)
                if spec_file is not None
                else None
            )
            artifact_rel = self._relative_posix(
                tdd_evidence_artifact_path, root
            )
            evidence_relative = self._relative_posix(evidence_path, root)
            payload = {
                "schema_version": 1,
                "kind": "tdd-evidence",
                "run_id": run_id or str(uuid.uuid4()),
                "phase": phase,
                "spec_path": spec_rel,
                "tdd_artifact_path": artifact_rel,
                "test_command": tdd_test_command,
                "test_paths": sorted(set(valid_paths)),
                "invalid_paths": sorted(set(invalid_paths)),
                "status": evidence_status,
                "verified": verified,
                "exit_code": exit_code,
                "timed_out": timed_out,
                "stdout": stdout,
                "stderr": stderr,
                "override": evidence_override if not verified else None,
                "generated_at": utc_timestamp(),
            }
            self._tdd_evidence_path = write_tdd_evidence(
                root, evidence_path, payload
            )
            if not verified:
                if evidence_status == "invalid-paths":
                    reason = (
                        "invalid test paths: "
                        f"{', '.join(sorted(set(invalid_paths)))}"
                    )
                elif evidence_status == "missing-command":
                    reason = "missing test_command"
                elif timed_out:
                    reason = "test command timed out"
                else:
                    reason = (
                        f"test command failed with exit code {exit_code}"
                    )
                if evidence_override is not None:
                    self.console.print(
                        "Unverified TDD allowed by "
                        f"{evidence_override['approved_by']}: {reason}; "
                        f"evidence: {evidence_relative}",
                        style="yellow",
                        markup=False,
                    )
                elif evidence_mode == "warn":
                    self.console.print(
                        f"Unverified TDD evidence: {reason}; "
                        f"evidence: {evidence_relative}",
                        style="yellow",
                        markup=False,
                    )
                else:
                    raise TestEvidenceError(
                        f"unverified TDD evidence: {reason}; "
                        f"evidence: {evidence_relative}"
                    )

        # Save session for API executor (for potential resume)
        if executor == "api":
            self._save_session(
                phase=phase,
                messages=messages,
                spec_path=spec_path,
                context_path=context_path,
                model_name=model_name,
                executor=executor,
            )

        self.console.print(Markdown(content))

        if executor == "herdr" and artifact_path is not None:
            owned_path = self.execution_engine.herdr_delegator.last_artifact_path
            if owned_path is None:
                raise ArtifactSaveError(
                    "Herdr did not produce a readable artifact for this phase."
                )
            artifact_path = owned_path
            self._validate_artifact(phase_kind, content, spec_file, artifact_path)
            self.console.print(
                f"✅ Saved to {self._display_path(artifact_path)}",
                style="green",
                markup=False,
            )
        elif executor in _LOCAL_EXECUTORS and artifact_path is not None:
            # A local CLI owns its artifact: never overwrite the file it wrote.
            owned_path = self.execution_engine.delegator.last_artifact_path
            if owned_path is not None:
                artifact_path = owned_path
                self._validate_artifact(phase_kind, content, spec_file, artifact_path)
                if getattr(
                    self.execution_engine.delegator, "adopted_after_timeout", False
                ):
                    self.console.print(
                        f"⚠️ {executor} timed out after writing a valid artifact: "
                        f"{self._display_path(artifact_path)}",
                        style="yellow",
                        markup=False,
                    )
                    log_event(
                        "artifact_adopted_after_timeout",
                        phase=phase,
                        executor=executor,
                        artifact_path=self._display_path(artifact_path),
                    )
                self.console.print(
                    f"✅ Kept the artifact written by {executor}: "
                    f"{self._display_path(artifact_path)}",
                    style="green",
                    markup=False,
                )
            else:
                artifact_path = self._save_artifact(
                    phase_kind, content, spec_file, context_file
                )
        else:
            artifact_path = self._save_artifact(phase_kind, content, spec_file, context_file)
        self._last_artifact_path = artifact_path
        if phase_kind in {"goldfish", "odd", "drift", "tdd"}:
            self._update_spec_metadata(spec_file, content, artifact_path, phase_kind)
        if phase_kind == "goldfish" and artifact_path is not None:
            self._retain_audit_history(spec_file, artifact_path)

        # US-003: dashboard hook after successful phase 1a artifact save
        if phase_kind == "spec" and artifact_path is not None:
            try:
                create_dashboard()
            except Exception as exc:
                log_event(
                    "fatal_error",
                    error="dashboard generation failed",
                    error_type=type(exc).__name__,
                    phase=phase,
                )

        # US-004: Auto-export hook after metadata update for all six phase kinds
        if phase_kind in {"context", "spec", "goldfish", "tdd", "odd", "drift"}:
            from poseidon.workspace import auto_export_if_enabled

            try:
                config_manager = ConfigManager()
                data = config_manager.load()
                raw = data.get("workspace")
                from poseidon.workspace import WorkspaceConfig

                ws_config = WorkspaceConfig.normalize(raw)
                auto_export_if_enabled(ws_config, phase)
            except Exception:
                # Failure is logged inside auto_export_if_enabled
                pass

        log_event(
            "phase_end",
            phase=phase,
            executor=executor,
            status="success",
            artifact_path=str(artifact_path) if artifact_path else None,
        )

        return content

    @staticmethod
    def _read_confined_file(root: Path, rel_path: str) -> tuple[str, str] | None:
        """Read a workspace-relative regular file strictly confined inside ``root``."""
        if not isinstance(rel_path, str):
            return None
        cleaned = rel_path.strip()
        if not cleaned or "\\" in cleaned or cleaned.startswith("/"):
            return None
        if len(cleaned) >= 2 and cleaned[1] == ":":
            return None
        parts = cleaned.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            return None
        root_resolved = root.resolve()
        cursor = root_resolved
        for part in parts:
            cursor = cursor / part
            if cursor.is_symlink():
                return None
        try:
            resolved = cursor.resolve()
        except OSError:
            return None
        if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
            return None
        try:
            content = resolved.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return None
        return "/".join(parts), content

    def _bootstrap_goldfish_context(
        self,
        spec_file: Path,
        specification: str,
        context_file: Path | None,
    ) -> str:
        """Build deterministic pre-turn context for Phase 1b (Goldfish)."""
        root = get_working_dir().resolve()
        target_path = self._artifact_path("goldfish", spec_file, context_file)
        audit_round = round_for_path(target_path) or 1

        seen: set[str] = set()
        sections: list[str] = [
            f"# Bootstrapped Phase 1b Inputs\naudit_round: {audit_round}"
        ]
        for rel_path in CONTEXT_DOC_PATTERN.findall(specification):
            if rel_path in seen:
                continue
            seen.add(rel_path)
            loaded = self._read_confined_file(root, rel_path)
            if loaded is None:
                continue
            normalized_rel, body = loaded
            sections.append(
                f"## Context Doc: {normalized_rel}\n{body.rstrip()}"
            )
        return "\n\n".join(sections) + "\n"

    def _bootstrap_drift_context(
        self,
        spec_file: Path,
        context_file: Path | None,
    ) -> str:
        """Build deterministic pre-turn context for Phase 4 (Drift Control)."""
        root = get_working_dir().resolve()
        target_path = self._artifact_path("drift", spec_file, context_file)
        drift_round = round_for_path(target_path) or 1

        sections: list[str] = [
            f"# Bootstrapped Phase 4 Inputs\ndrift_round: {drift_round}"
        ]
        fields = self.state_machine.read_frontmatter_fields(spec_file)
        audit_ref = fields.get("goldfish_audit")
        if isinstance(audit_ref, str) and audit_ref.strip():
            loaded_audit = self._read_confined_file(root, audit_ref)
            if loaded_audit is not None:
                normalized_audit, audit_body = loaded_audit
                sections.append(
                    f"## Goldfish Audit Report: {normalized_audit}\n"
                    f"{audit_body.rstrip()}"
                )

        try:
            patterns = parse_write_scope(spec_file)
        except InputValidationError:
            patterns = []

        if patterns:
            workspace_files: list[str] = []
            for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
                current_dir = Path(dirpath)
                dirnames[:] = sorted(
                    name
                    for name in dirnames
                    if name not in EXCLUDED_DIRS
                    and not name.startswith(".env")
                    and not (current_dir / name).is_symlink()
                )
                for filename in sorted(filenames):
                    if filename.startswith(".env"):
                        continue
                    candidate = current_dir / filename
                    if candidate.is_symlink() or not candidate.is_file():
                        continue
                    try:
                        resolved = candidate.resolve()
                        if not resolved.is_relative_to(root):
                            continue
                        rel_posix = candidate.relative_to(root).as_posix()
                    except (OSError, ValueError):
                        continue
                    workspace_files.append(rel_posix)

            inventory_lines = ["## Declared Write Scope Inventory"]
            matched_all: set[str] = set()
            for pattern in patterns:
                matches = [
                    rel_posix
                    for rel_posix in workspace_files
                    if fnmatch.fnmatchcase(rel_posix, pattern)
                ]
                matched_all.update(matches)
                inventory_lines.append(
                    f"- {pattern} -> matched_files={len(matches)}"
                )

            sorted_matched = sorted(matched_all)
            for rel_posix in sorted_matched[:MAX_BOOTSTRAPPED_SCOPE_FILES]:
                try:
                    text = (root / rel_posix).read_text(
                        encoding="utf-8", errors="replace"
                    )
                    line_count = len(text.splitlines())
                except OSError:
                    continue
                inventory_lines.append(f"- {rel_posix} ({line_count} lines)")
            if len(sorted_matched) > MAX_BOOTSTRAPPED_SCOPE_FILES:
                overflow = len(sorted_matched) - MAX_BOOTSTRAPPED_SCOPE_FILES
                inventory_lines.append(
                    f"... (+{overflow} more matched files omitted)"
                )
            sections.append("\n".join(inventory_lines))

        return "\n\n".join(sections) + "\n"

    def _validate_artifact(
        self,
        phase_kind: str,
        content: str,
        spec_path: Path | None,
        artifact_path: Path | None,
    ) -> None:
        fields: dict[str, str] = {}
        if spec_path is not None and spec_path.is_file():
            fields = self.state_machine.read_frontmatter_fields(spec_path)
        audit_round = (
            round_for_path(artifact_path) if artifact_path is not None else -1
        )
        try:
            validate_phase_artifact(
                phase_kind,
                content,
                spec_id=fields.get("us_id", ""),
                spec_version=fields.get("spec_version", ""),
                audit_round=audit_round,
                today=date.today(),
            )
        except ArtifactValidationError as exc:
            raise ArtifactValidationError(f"artifact invalid: {exc}") from exc

    def _save_artifact(
        self,
        phase_kind: str,
        content: str,
        spec_path: Path | None,
        context_path: Path | None,
    ) -> Path | None:
        artifact_path = self._artifact_path(phase_kind, spec_path, context_path)
        if artifact_path is None:
            return None

        clean_content = self._strip_markdown_fences(content)
        self._validate_artifact(phase_kind, clean_content, spec_path, artifact_path)

        try:
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_machine._atomic_write(artifact_path, clean_content)
        except OSError as exc:
            raise ArtifactSaveError(
                f"Could not save the artifact to {artifact_path}: {exc}"
            ) from exc

        self.console.print(
            f"✅ Saved to {self._display_path(artifact_path)}",
            style="green",
            markup=False,
        )
        return artifact_path

    def _update_spec_metadata(
        self,
        spec_path: Path | None,
        report_content: str,
        report_path: Path | None,
        phase_kind: str = "goldfish",
    ) -> None:
        if spec_path is None:
            return

        if phase_kind == "goldfish":
            verdict = self._extract_strict_verdict(report_content, "goldfish")
            self._last_verdict = verdict
            if verdict != "audited":
                self.console.print(
                    "⚠️ Audit rejected. The spec remains in draft.",
                    style="yellow",
                    markup=False,
                )
                if report_path is not None and self.state_machine.read_frontmatter_fields(
                    spec_path
                ):
                    current = self.state_machine.read_status(spec_path)
                    self.state_machine.transition(
                        spec_path, current, report_path, "goldfish_audit"
                    )
                return
            target_status = SpecStatus.AUDITED
            report_field = "goldfish_audit"
            success_message = "✅ Spec updated to status: audited"
        elif phase_kind == "tdd":
            target_status = SpecStatus.IMPLEMENTED
            report_field = None
            success_message = "✅ Spec updated to status: implemented"
            if self.state_machine.read_status(spec_path) == target_status:
                self.console.print(
                    "⚠️ The spec was already in status: implemented; "
                    "Poseidon did not rewrite it.",
                    style="yellow",
                    markup=False,
                )
                return
        elif phase_kind == "odd":
            verdict = self._extract_strict_verdict(report_content, "odd")
            self._last_verdict = verdict
            if verdict not in {"approved", "observed"}:
                self.console.print(
                    "✅ ODD observation saved", style="green", markup=False
                )
                return
            target_status = SpecStatus.OBSERVED
            report_field = None
            success_message = "✅ Spec updated to status: observed"
        elif phase_kind == "drift":
            verdict = self._extract_strict_verdict(report_content, "drift")
            self._last_verdict = verdict
            if verdict == "drifted":
                self.console.print(
                    "❌ Drift rejected. The spec cannot be certified",
                    style="red",
                    markup=False,
                )
                return
            if verdict == "observation-blocked":
                self.console.print(
                    "⚠️ Drift observation blocked; the spec was not changed.",
                    style="yellow",
                    markup=False,
                )
                return
            if verdict not in {"no-drift", "drifted-accepted"}:
                self.console.print(
                    "⚠️ No certifiable Drift verdict was found; the spec was not changed.",
                    style="yellow",
                    markup=False,
                )
                return
            target_status = SpecStatus.CERTIFIED
            report_field = "drift_report"
            success_message = "✅ Drift certified. Spec updated to status: certified"
        else:
            raise InputValidationError(
                f"Unsupported phase kind for metadata update: {phase_kind}"
            )

        try:
            self.state_machine.transition(
                spec_path, target_status, report_path, report_field
            )
        except IllegalTransitionError:
            raise
        except ArtifactSaveError:
            raise
        except Exception as exc:
            raise ArtifactSaveError(f"Could not update the spec: {exc}") from exc

        self.console.print(success_message, style="green", markup=False)

    @staticmethod
    def _strip_markdown_fences(content: str) -> str:
        stripped = content.strip()
        fence_pattern = re.compile(
            r"^```(?:markdown|md)?\s*\n(.*?)\n```\s*$", re.DOTALL | re.IGNORECASE
        )
        match = fence_pattern.match(stripped)
        if match:
            return match.group(1)
        return content

    @staticmethod
    def _extract_strict_verdict(report_content: str, phase_kind: str) -> str | None:
        import yaml

        parts = _split_frontmatter(report_content)
        if parts is None:
            return None
        _, frontmatter_body, _ = parts
        try:
            data = yaml.safe_load(frontmatter_body) or {}
        except yaml.YAMLError:
            return None
        for key in ("effective_verdict", "verdict", "status"):
            raw = data.get(key)
            if raw is None:
                continue
            value = str(raw).strip().lower()
            if value:
                return value
        return None

    @staticmethod
    def _is_goldfish_phase(phase: str) -> bool:
        normalized_phase = phase.lower()
        return "1b" in normalized_phase or "goldfish" in normalized_phase

    @classmethod
    def _phase_kind(cls, phase: str, phase_file: Path) -> str:
        kind = _PHASE_KINDS_BY_PREFIX.get(phase_file.stem[:2])
        if kind is not None:
            return kind
        normalized_phase = phase.lower()
        if cls._is_goldfish_phase(phase):
            return "goldfish"
        if normalized_phase == "2" or "tdd" in normalized_phase:
            return "tdd"
        if normalized_phase in {"1a", "spec"}:
            return "spec"
        if normalized_phase in {"0", "00", "context"}:
            return "context"
        if normalized_phase in {"3", "odd"}:
            return "odd"
        if normalized_phase in {"4", "drift"}:
            return "drift"
        return "unknown"

    def _artifact_path(
        self,
        phase_kind: str,
        spec_path: Path | None,
        context_path: Path | None,
    ) -> Path | None:
        if phase_kind not in {"spec", "goldfish", "odd", "drift", "tdd"}:
            return None

        spec_name = self._spec_name(spec_path, context_path)
        if spec_name is None:
            self.console.print(
                "⚠️ Could not determine the spec name; the artifact was not saved.",
                style="yellow",
            )
            return None

        specs_dir = get_working_dir() / "specs"
        if phase_kind == "spec":
            return specs_dir / f"{spec_name}.spec.md"
        if phase_kind == "goldfish":
            audit_number = self._next_audit_number(specs_dir, spec_name)
            return specs_dir / f"{spec_name}.audit.{audit_number}.md"
        if phase_kind == "odd":
            return specs_dir / f"{spec_name}.observation.md"
        if phase_kind == "tdd":
            tdd_number = self._next_tdd_number(specs_dir, spec_name)
            return specs_dir / f"{spec_name}.tdd.{tdd_number}.md"
        drift_number = self._next_drift_number(specs_dir, spec_name)
        return specs_dir / f"{spec_name}.drift.{drift_number}.md"

    def _check_audit_limit(
        self,
        spec_file: Path | None,
        force: bool,
        approved_by: str | None = None,
        override_reason: str | None = None,
        spec_input_hash: str | None = None,
    ) -> None:
        if spec_file is None:
            return
        spec_name = self._spec_name(spec_file, None)
        if spec_name is None:
            return
        audit_rounds = self._audit_round_count(spec_name)
        if audit_rounds < MAX_AUDIT_ROUNDS:
            return

        message_prefix = (
            f"Goldfish audit limit reached ({MAX_AUDIT_ROUNDS} rounds for "
            f"{spec_name})."
        )
        if not force:
            raise InputValidationError(
                f"{message_prefix} Rerun with --force and --approved-by NAME "
                "after a Navigator override."
            )

        actor = (approved_by or "").strip()
        if not actor:
            raise InputValidationError(
                f"{message_prefix} --force requires --approved-by NAME."
            )
        if override_reason is not None and not override_reason.strip():
            raise InputValidationError(
                f"{message_prefix} --override-reason must not be blank."
            )
        if spec_input_hash is None:
            raise InputValidationError(
                f"{message_prefix} --force requires a readable spec input hash."
            )

        reason = (
            override_reason.strip()
            if override_reason is not None
            else _DEFAULT_OVERRIDE_REASON
        )
        spec_manifest_path = self._relative_posix(
            spec_file, get_working_dir().resolve()
        )
        try:
            override = build_human_override(
                actor=actor,
                reason=reason,
                spec_path=spec_manifest_path,
                spec_hash=spec_input_hash,
                audit_rounds=audit_rounds,
                limit=MAX_AUDIT_ROUNDS,
            )
        except ValueError as exc:
            raise InputValidationError(str(exc)) from None
        self._human_override = override
        # Count only an actual bypass, not every forced Goldfish run.
        self._human_override_reason = "audit_limit"
        # The run context also has a short spec_hash; the provenance hash must
        # remain the full US-012 spec_input_hash.
        log_event("human_override", _preserve_event_data=True, **override)

    @staticmethod
    def _audit_round_count(spec_name: str) -> int:
        working_dir = get_working_dir()
        roots = [
            working_dir / "specs",
            working_dir / ".poseidon" / "archive" / "specs",
        ]
        return sum(
            len(list(root.glob(f"{spec_name}.audit.*.md")))
            for root in roots
            if root.is_dir()
        )

    def _retain_audit_history(self, spec_file: Path | None, keep: Path) -> None:
        if spec_file is None or not isinstance(keep, Path) or not keep.is_file():
            return
        spec_name = self._spec_name(spec_file, None)
        if spec_name is None:
            return
        moves = plan_retention(keep.parent, spec_name, keep)
        try:
            applied = apply_moves(moves)
        except OSError as exc:
            log_event(
                "error",
                error="audit retention failed",
                error_type="audit_retention",
                phase="goldfish",
            )
            self.console.print(
                f"⚠️ Could not archive old audits: {exc}",
                style="yellow",
                markup=False,
            )
            return
        for move in applied:
            self.console.print(
                f"📦 Archived {move.source.name} → {move.destination}",
                style="dim",
                markup=False,
            )

    @staticmethod
    def _spec_name(spec_path: Path | None, context_path: Path | None) -> str | None:
        for candidate in (spec_path, context_path):
            if candidate is None:
                continue
            name = candidate.name
            lowered = name.lower()
            for suffix in (".spec.md", ".md"):
                if lowered.endswith(suffix):
                    name = name[: -len(suffix)]
                    break
            if name:
                return name
        return None

    @staticmethod
    def _next_audit_number(specs_dir: Path, spec_name: str) -> int:
        return PhaseRunner._next_artifact_number(specs_dir, spec_name, "audit")

    @staticmethod
    def _next_tdd_number(specs_dir: Path, spec_name: str) -> int:
        return PhaseRunner._next_artifact_number(specs_dir, spec_name, "tdd")

    @staticmethod
    def _next_drift_number(specs_dir: Path, spec_name: str) -> int:
        return PhaseRunner._next_artifact_number(specs_dir, spec_name, "drift")

    @staticmethod
    def _next_artifact_number(
        specs_dir: Path, spec_name: str, artifact_kind: str
    ) -> int:
        if not specs_dir.is_dir():
            return 1
        artifact_pattern = re.compile(
            rf"^{re.escape(spec_name)}\.{re.escape(artifact_kind)}\.(\d+)\.md$",
            re.IGNORECASE,
        )
        try:
            entries = list(specs_dir.iterdir())
        except OSError as exc:
            raise ArtifactSaveError(
                f"Could not inspect the specs directory {specs_dir}: {exc}"
            ) from exc
        numbers = [
            int(match.group(1))
            for path in entries
            if path.is_file() and (match := artifact_pattern.match(path.name))
        ]
        return max(numbers, default=0) + 1

    @staticmethod
    def _display_path(path: Path) -> str:
        try:
            return path.relative_to(Path.cwd()).as_posix()
        except ValueError:
            return path.as_posix()

    @staticmethod
    def _resolve_phase_file(phase: str) -> Path:
        normalized = phase.strip()
        if normalized.lower().endswith(".md"):
            normalized = normalized[:-3]
        if not normalized or not _PHASE_PATTERN.fullmatch(normalized):
            raise InputValidationError(
                "A phase may contain only letters, numbers, hyphens, and underscores."
            )
        root = get_working_dir()
        skills_dir = root / ".meta-skills"
        normalized_lower = normalized.lower()
        alias = _PHASE_ALIASES.get(normalized_lower)
        if alias is not None:
            resolved, source = resolve_effective_skill(alias, root)
            if source != "missing" and resolved is not None:
                return resolved
            # Fail closed immediately if a local symlink/non-regular conflict exists;
            # only return skills_dir / alias when genuinely absent so gates run first.
            try:
                dir_mode = os.lstat(skills_dir).st_mode
            except FileNotFoundError:
                return skills_dir / alias
            except OSError as exc:
                raise InputValidationError(
                    f"Could not read the phases directory {skills_dir}: {exc}"
                ) from exc
            if stat.S_ISLNK(dir_mode) or not stat.S_ISDIR(dir_mode):
                raise InputValidationError(
                    f"Cold memory directory is invalid or symlinked: {skills_dir}"
                )
            local_alias = skills_dir / alias
            try:
                file_mode = os.lstat(local_alias).st_mode
            except FileNotFoundError:
                return local_alias
            except OSError as exc:
                raise InputValidationError(
                    f"Cold memory could not be inspected for phase '{phase}': {exc}"
                ) from exc
            if stat.S_ISLNK(file_mode) or not stat.S_ISREG(file_mode):
                raise InputValidationError(
                    f"Cold memory path is invalid or symlinked for phase '{phase}': "
                    f"{local_alias}"
                )
            return local_alias

        local_dir_present = False
        try:
            dir_mode = os.lstat(skills_dir).st_mode
        except FileNotFoundError:
            local_dir_present = False
        except OSError as exc:
            raise InputValidationError(
                f"Could not read the phases directory {skills_dir}: {exc}"
            ) from exc
        else:
            if stat.S_ISLNK(dir_mode) or not stat.S_ISDIR(dir_mode):
                raise InputValidationError(
                    f"Cold memory directory is invalid or symlinked: {skills_dir}"
                )
            local_dir_present = True

        if local_dir_present:
            exact_file = skills_dir / f"{normalized}.md"
            try:
                exact_mode = os.lstat(exact_file).st_mode
            except FileNotFoundError:
                pass
            except OSError as exc:
                raise InputValidationError(
                    f"Cold memory could not be inspected for phase '{phase}': {exc}"
                ) from exc
            else:
                if stat.S_ISLNK(exact_mode) or not stat.S_ISREG(exact_mode):
                    raise InputValidationError(
                        f"Cold memory path is invalid or symlinked for phase '{phase}': "
                        f"{exact_file}"
                    )
                return exact_file

            try:
                entries = list(skills_dir.iterdir())
            except OSError as exc:
                raise InputValidationError(
                    f"Could not read the phases directory {skills_dir}: {exc}"
                ) from exc
            candidates: list[Path] = []
            for path in entries:
                if path.suffix.lower() != ".md":
                    continue
                try:
                    mode = os.lstat(path).st_mode
                except OSError:
                    continue
                if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
                    continue
                candidates.append(path)
            candidates.sort(key=lambda path: path.name.lower())
            exact_ci = [
                path for path in candidates if path.stem.lower() == normalized_lower
            ]
            if exact_ci:
                return exact_ci[0]
            starts_with = [
                path
                for path in candidates
                if path.stem.lower().startswith(normalized_lower)
            ]
            if starts_with:
                return starts_with[0]
            contains = [
                path for path in candidates if normalized_lower in path.stem.lower()
            ]
            if contains:
                return contains[0]

        canonical_sorted = sorted(SKILL_FILES, key=str.lower)
        exact_canonical = [
            name
            for name in canonical_sorted
            if Path(name).stem.lower() == normalized_lower
        ]
        starts_canonical = [
            name
            for name in canonical_sorted
            if Path(name).stem.lower().startswith(normalized_lower)
        ]
        contains_canonical = [
            name
            for name in canonical_sorted
            if normalized_lower in Path(name).stem.lower()
        ]
        matched_canonical = (
            exact_canonical[0]
            if exact_canonical
            else (
                starts_canonical[0]
                if starts_canonical
                else (contains_canonical[0] if contains_canonical else None)
            )
        )
        if matched_canonical is not None:
            resolved, source = resolve_effective_skill(matched_canonical, root)
            if source != "missing" and resolved is not None:
                return resolved
            raise InputValidationError(
                f"Cold memory not found for phase '{phase}' in {skills_dir}"
            )

        raise InputValidationError(
            f"Cold memory not found for phase '{phase}' in {skills_dir}"
        )

    @staticmethod
    def _ensure_file(path: Path, message: str) -> None:
        if not path.is_file():
            raise InputValidationError(message)

    @staticmethod
    def _read_file(path: Path, description: str) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise InputValidationError(f"Could not read {description} at {path}: {exc}") from exc