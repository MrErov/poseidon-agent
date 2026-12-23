"""Utility functions for Poseidon."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from poseidon.metrics import (
    COST_USD,
    FIRST_ATTEMPT_RUNS,
    FIRST_ATTEMPT_SUCCESSES,
    HUMAN_OVERRIDES,
    ILLEGAL_TRANSITIONS,
    INVALID_ARTIFACTS,
    PHASE_DURATION,
    PROVIDER_FATAL_ERRORS,
    RETRIES_RESUMES,
    TOKENS,
)


def get_working_dir() -> Path:
    """Return the actual workspace directory, handling PyInstaller frozen state.

    When running as a compiled binary (PyInstaller --onefile), ``sys.executable``
    points to the extracted executable in a temporary directory. The user's
    actual working directory is the parent of that executable, not the
    extraction directory (``sys._MEIPASS``).
    """
    if getattr(sys, "frozen", False):
        # Running as a compiled binary (.exe on Windows, binary on Unix)
        return Path(sys.executable).parent
    # Running as a Python script
    return Path.cwd()


# --- Structured JSONL Logging ---

_LOG_LOCK = threading.Lock()
_LOG_FILE: Path | None = None
_ZERO_CHAIN_HEAD = "0" * 64
class _ObservabilityState(threading.local):
    """Thread-local correlation context and OTLP buffer for one phase run."""

    def __init__(self) -> None:
        self.context: dict[str, Any] | None = None
        self.buffer: list[dict[str, Any]] | None = None
        self.flushing = False
        self.chain_count = 0
        self.chain_head = _ZERO_CHAIN_HEAD


_STATE = _ObservabilityState()


def set_run_context(
    *,
    run_id: str,
    phase_id: str,
    attempt: int,
    spec_hash: str,
    executor: str,
    model: str,
    policy_version: str,
    parent_span_id: str,
) -> None:
    """Start a run-scoped correlation context and an empty OTLP buffer."""
    _STATE.context = {
        "run_id": run_id,
        "phase_id": phase_id,
        "attempt": attempt,
        "spec_hash": spec_hash,
        "executor": executor,
        "model": model,
        "policy_version": policy_version,
        "parent_span_id": parent_span_id,
    }
    _STATE.buffer = [] if os.environ.get("POSEIDON_OTLP_ENDPOINT") else None
    _STATE.flushing = False
    _STATE.chain_count = 0
    _STATE.chain_head = _ZERO_CHAIN_HEAD


def clear_run_context() -> None:
    """Clear the active run context and discard any unflushed events."""
    _STATE.context = None
    _STATE.buffer = None
    _STATE.flushing = False
    _STATE.chain_count = 0
    _STATE.chain_head = _ZERO_CHAIN_HEAD


def current_run_id() -> str | None:
    """Return the active run_id from thread-local run context, if any."""
    context = _STATE.context
    if not isinstance(context, dict):
        return None
    run_id = context.get("run_id")
    if isinstance(run_id, str) and run_id.strip():
        return run_id
    return None


def event_chain_snapshot() -> tuple[int, str]:
    """Return the JSONL event-chain ``(count, head)`` for the active run."""
    return _STATE.chain_count, _STATE.chain_head


def flush_otlp_events() -> bool:
    """Export and clear the active run's buffered events, never raising."""
    if not _STATE.buffer:
        return False
    events = _STATE.buffer
    _STATE.buffer = None
    _STATE.flushing = True
    try:
        return export_otlp_spans(
            events,
            timeout=float(_OTLP_EXPORT_TIMEOUT_SECONDS),
            attempts=2,
            backoff_seconds=1.0,
            budget_seconds=5.0,
        )
    except Exception:
        log_event("fatal_error", error="OTLP export failed", phase="unknown")
        return False
    finally:
        _STATE.flushing = False


def _is_log_enabled() -> bool:
    """Check if JSONL logging is enabled via environment variable."""
    return os.environ.get("POSEIDON_LOG_JSON") == "1"


def _get_log_file() -> Path | None:
    """Return the log file path, creating the directory if needed."""
    global _LOG_FILE
    if _LOG_FILE is not None:
        return _LOG_FILE
    if not _is_log_enabled():
        return None
    try:
        log_dir = get_working_dir() / ".poseidon" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        _LOG_FILE = log_dir / "poseidon.log.jsonl"
        return _LOG_FILE
    except OSError:
        return None


def validate_event(line: str) -> bool:
    """Validate one JSONL event line against the v1 event contract.

    Legacy lines without ``schema_version`` are accepted as v0 when they carry
    ``event`` and ``timestamp``. Unknown fields are ignored and this function
    never raises.
    """
    try:
        event = json.loads(line)
    except (TypeError, ValueError):
        return False
    if not isinstance(event, dict):
        return False

    event_type = event.get("event")
    if not isinstance(event_type, str) or not event_type:
        return False

    timestamp = event.get("timestamp")
    if type(timestamp) not in (int, float):
        return False

    if "schema_version" not in event:
        return True

    version = event["schema_version"]
    if type(version) is not int or version != 1:
        return False

    event_id = event.get("event_id")
    if not isinstance(event_id, str):
        return False
    try:
        parsed = uuid.UUID(event_id)
    except (AttributeError, TypeError, ValueError):
        return False
    return parsed.version == 4 and str(parsed) == event_id


def log_event(event_type: str, **data: Any) -> None:
    """Write a structured event to JSONL and/or the active OTLP buffer.

    The six correlation fields plus executor/model come from the active run
    context and win over per-call values. The internal ``_preserve_event_data``
    flag reverses that merge for the US-014 override (its full ``spec_hash``
    must not become the short correlation hash); envelope fields still win.
    JSONL and OTLP are independent sinks: a failure in one never prevents the
    other.
    """
    context = _STATE.context
    preserve_event_data = data.pop("_preserve_event_data", False)
    if context is not None:
        if preserve_event_data:
            data = {**context, **data}
        else:
            data.update(context)

    log_enabled = _is_log_enabled()
    should_buffer = (
        bool(os.environ.get("POSEIDON_OTLP_ENDPOINT"))
        and context is not None
        and not _STATE.flushing
    )
    if not log_enabled and not should_buffer:
        return

    try:
        safe_data = redact_sensitive(dict(data))
    except Exception:
        safe_data = data  # Logging must never break the caller
    entry = {
        **safe_data,
        "timestamp": time.time(),
        "event": event_type,
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
    }

    if should_buffer:
        try:
            if _STATE.buffer is None:
                _STATE.buffer = []
            _STATE.buffer.append(entry)
        except Exception:
            pass  # OTLP buffering must never break JSONL logging

    if not log_enabled:
        return
    try:
        log_file = _get_log_file()
    except Exception:
        log_file = None
    if log_file is None:
        return
    with _LOG_LOCK:
        try:
            line = json.dumps(entry, ensure_ascii=False)
            with log_file.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except (OSError, TypeError, ValueError):
            return  # Best effort, don't crash on logging failure
        canonical = json.dumps(
            entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        _STATE.chain_head = hashlib.sha256(
            (_STATE.chain_head + canonical).encode("utf-8")
        ).hexdigest()
        _STATE.chain_count += 1


# --- Redaction & Opt-in CLI Traces (US-039) ---

MAX_TRACE_BYTES: int = 262_144
_TRACE_RUN_ID_RE = re.compile(r"[A-Za-z0-9._-]+")
_PEM_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)
_BEARER_RE = re.compile(r"\b(Bearer[ \t]+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_KEY_PREFIX_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|glpat-[A-Za-z0-9_-]{16,}|xox[baprs]-[A-Za-z0-9-]{16,})\b"
)
_SECRET_ASSIGN_RE = re.compile(
    r"\b([A-Za-z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD))([ \t]*[:=][ \t]*)"
    r"(\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s\"'`,;}\]]+)",
    re.IGNORECASE,
)


def is_trace_enabled() -> bool:
    """Return True iff opt-in raw CLI tracing is enabled via POSEIDON_TRACE=1."""
    return os.environ.get("POSEIDON_TRACE", "").strip() == "1"


def scrub_text_secrets(text: str) -> str:
    """Scrub common secret patterns from free-form text deterministically."""
    scrubbed = _PEM_BLOCK_RE.sub("[REDACTED]", text)
    scrubbed = _BEARER_RE.sub(r"\1[REDACTED]", scrubbed)
    scrubbed = _KEY_PREFIX_RE.sub("[REDACTED]", scrubbed)
    scrubbed = _SECRET_ASSIGN_RE.sub(r"\1\2[REDACTED]", scrubbed)
    return scrubbed


def _scrub_recursive(value: Any) -> Any:
    if isinstance(value, str):
        return scrub_text_secrets(value)
    if isinstance(value, dict):
        return {k: _scrub_recursive(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub_recursive(item) for item in value]
    return value


def write_cli_trace(
    root: Path,
    run_id: str,
    raw_stdout: str,
    *,
    timed_out: bool = False,
    max_bytes: int = MAX_TRACE_BYTES,
) -> Path | None:
    """Atomically write a scrubbed CLI trace under .poseidon/traces/<run_id>.jsonl.

    Pure writer (does not inspect POSEIDON_TRACE). Never raises; returns None on
    invalid inputs, symlink/confinement violations, or I/O failures.
    """
    try:
        if (
            not isinstance(run_id, str)
            or run_id in {".", ".."}
            or _TRACE_RUN_ID_RE.fullmatch(run_id) is None
        ):
            return None
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            return None

        truncated_marker = (
            json.dumps(
                {"event": "trace_truncated", "timed_out": bool(timed_out)},
                ensure_ascii=False,
            )
            + "\n"
        ).encode("utf-8")
        if max_bytes < len(truncated_marker):
            return None

        root_resolved = Path(root).resolve()
        poseidon_dir = root_resolved / ".poseidon"
        traces_dir = poseidon_dir / "traces"
        if poseidon_dir.is_symlink() or traces_dir.is_symlink():
            return None
        traces_dir.mkdir(parents=True, exist_ok=True)
        traces_resolved = traces_dir.resolve()
        if not traces_resolved.is_relative_to(root_resolved):
            return None
        target = traces_resolved / f"{run_id}.jsonl"
        if target.is_symlink() or target.resolve().parent != traces_resolved:
            return None

        pre_scrubbed = _PEM_BLOCK_RE.sub("[REDACTED]", raw_stdout or "")
        encoded_lines: list[bytes] = []
        for raw_line in pre_scrubbed.splitlines():
            if not raw_line.strip():
                continue
            parsed: Any = None
            is_structured = False
            try:
                parsed = json.loads(raw_line)
                is_structured = isinstance(parsed, (dict, list))
            except (TypeError, ValueError):
                is_structured = False
            if is_structured:
                cleaned = _scrub_recursive(redact_sensitive(parsed))
                serialized = json.dumps(cleaned, ensure_ascii=False) + "\n"
            else:
                serialized = (
                    json.dumps(
                        {"event": "raw_line", "line": scrub_text_secrets(raw_line)},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            encoded_lines.append(serialized.encode("utf-8"))

        timeout_marker = (
            (
                json.dumps(
                    {"event": "trace_timeout", "timed_out": True},
                    ensure_ascii=False,
                )
                + "\n"
            ).encode("utf-8")
            if timed_out
            else b""
        )

        total_size = sum(len(item) for item in encoded_lines) + len(timeout_marker)
        if total_size <= max_bytes:
            payload_bytes = b"".join(encoded_lines) + timeout_marker
        else:
            budget = max_bytes - len(truncated_marker)
            kept: list[bytes] = []
            used = 0
            for item in encoded_lines:
                if used + len(item) > budget:
                    break
                kept.append(item)
                used += len(item)
            payload_bytes = b"".join(kept) + truncated_marker

        temp_path: Path | None = None
        fd, temp_name = tempfile.mkstemp(
            dir=traces_resolved, prefix=f".{run_id}.", suffix=".tmp"
        )
        temp_path = Path(temp_name)
        try:
            try:
                handle = os.fdopen(fd, "wb")
            except BaseException:
                os.close(fd)
                raise
            with handle:
                handle.write(payload_bytes)
            os.replace(temp_path, target)
        except BaseException:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise
        return target
    except Exception:
        return None


_REDACTION_KEYS = frozenset(
    {"prompt", "code", "credentials", "secrets", "api_key", "token", "password"}
)


def redact_sensitive(
    payload: Any,
    depth: int = 0,
    visited: set | None = None,
    max_depth: int = 10,
    memo: dict | None = None,
) -> Any:
    """Recursively redact sensitive string values from a payload.

    Args:
        payload: The payload to redact (dict, list, or scalar).
        depth: Current recursion depth (internal use).
        visited: Set of visited object ids for circular reference detection.
        max_depth: Maximum recursion depth.
        memo: Maps object ids to their redacted copies (preserves circular refs).

    Returns:
        A deep copy of the payload with sensitive string values replaced by "[REDACTED]".
        Circular references are preserved in the output structure.

    Depth rules:
        - root = 0
        - nested object: depth + 1
        - array elements: no additional depth (same level)
        - object inside array: depth + 1 from array's depth
    """
    if depth > max_depth:
        return payload

    if visited is None:
        visited = set()
    if memo is None:
        memo = {}

    # Handle circular references - return already-processed copy if available
    obj_id = id(payload)
    if obj_id in memo:
        return memo[obj_id]

    # Handle circular references during traversal
    if obj_id in visited:
        # This shouldn't happen if memo is working correctly, but fallback
        return "[CIRCULAR]"
    visited.add(obj_id)

    try:
        if isinstance(payload, dict):
            # Create new dict and register in memo BEFORE processing children
            # This allows circular references to be resolved correctly
            result = {}
            memo[obj_id] = result
            for key, value in payload.items():
                if key in _REDACTION_KEYS and isinstance(value, str):
                    result[key] = "[REDACTED]"
                else:
                    result[key] = redact_sensitive(value, depth + 1, visited, max_depth, memo)
            return result

        if isinstance(payload, list):
            # Array elements don't increment depth, but objects inside do
            # Create list and register in memo BEFORE processing children
            result = []
            memo[obj_id] = result
            for item in payload:
                result.append(redact_sensitive(item, depth + 1, visited, max_depth, memo))
            return result

        return payload
    finally:
        visited.discard(obj_id)


# --- Policy Evaluation (AC-7) ---

_CONFIG_VERSION_PATH = "config.yaml.version"

_WHEN_TOKEN_RE = re.compile(
    r"""\s*(?:
        (?P<not_in>not\s+in)
      | (?P<eq>==)
      | (?P<neq>!=)
      | (?P<lparen>\()
      | (?P<rparen>\))
      | (?P<lbracket>\[)
      | (?P<rbracket>\])
      | (?P<comma>,)
      | (?P<string>'[^']*'|"[^"]*")
      | (?P<number>-?\d+(?:\.\d+)?)
      | (?P<word>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*|\[\d+\])*)
    )""",
    re.VERBOSE,
)

_KEYWORD_LITERALS = {"true": True, "false": False, "null": None}


def _tokenize_when(condition: str) -> list[tuple[str, Any]]:
    """Tokenize a policy ``when`` expression.

    Returns (kind, value) pairs where kind is one of:
    "op" (==, !=, in, not in), "logic" (and, or), "not", "lit", "path",
    "lparen", "rparen", "lbracket", "rbracket", "comma".
    """
    tokens: list[tuple[str, Any]] = []
    pos = 0
    while pos < len(condition):
        match = _WHEN_TOKEN_RE.match(condition, pos)
        if match is None:
            if condition[pos:].strip():
                raise ValueError(f"Invalid token in when expression: {condition[pos:]!r}")
            break
        pos = match.end()
        kind = match.lastgroup
        text = match.group(kind)
        if kind == "not_in":
            tokens.append(("op", "not in"))
        elif kind == "eq":
            tokens.append(("op", "=="))
        elif kind == "neq":
            tokens.append(("op", "!="))
        elif kind == "lparen":
            tokens.append(("lparen", "("))
        elif kind == "rparen":
            tokens.append(("rparen", ")"))
        elif kind == "lbracket":
            tokens.append(("lbracket", "["))
        elif kind == "rbracket":
            tokens.append(("rbracket", "]"))
        elif kind == "comma":
            tokens.append(("comma", ","))
        elif kind == "string":
            tokens.append(("lit", text[1:-1]))
        elif kind == "number":
            tokens.append(("lit", float(text) if "." in text else int(text)))
        elif kind == "word":
            if text in _KEYWORD_LITERALS:
                tokens.append(("lit", _KEYWORD_LITERALS[text]))
            elif text in ("and", "or"):
                tokens.append(("logic", text))
            elif text == "not":
                tokens.append(("not", "not"))
            elif text == "in":
                tokens.append(("op", "in"))
            else:
                tokens.append(("path", text))
    return tokens


class _WhenParser:
    """Recursive-descent parser for policy ``when`` expressions.

    Grammar (precedence strongest first: () > not > ==/!=/in/not in > and > or):

        expr     := and_expr (or and_expr)*
        and_expr := cmp_expr (and cmp_expr)*
        cmp_expr := unary ((== | != | in | not in) unary)?
        unary    := not unary | operand
        operand  := literal | list | path | '(' expr ')'

    Produces an AST of tuples:
        ("or" | "and", [nodes]) | ("not", node)
        ("cmp", op, left, right) | ("path", name) | ("lit", value) | ("list", [values])
    """

    def __init__(self, tokens: list[tuple[str, Any]]):
        self._tokens = tokens
        self._pos = 0

    def parse(self):
        node = self._or_expr()
        if self._pos != len(self._tokens):
            raise ValueError("Unexpected trailing tokens in when expression")
        return node

    def _peek(self) -> tuple[str, Any] | None:
        return self._tokens[self._pos] if self._pos < len(self._tokens) else None

    def _next(self) -> tuple[str, Any] | None:
        token = self._peek()
        self._pos += 1
        return token

    def _or_expr(self):
        parts = [self._and_expr()]
        while (tok := self._peek()) and tok[0] == "logic" and tok[1] == "or":
            self._next()
            parts.append(self._and_expr())
        return parts[0] if len(parts) == 1 else ("or", parts)

    def _and_expr(self):
        parts = [self._cmp_expr()]
        while (tok := self._peek()) and tok[0] == "logic" and tok[1] == "and":
            self._next()
            parts.append(self._cmp_expr())
        return parts[0] if len(parts) == 1 else ("and", parts)

    def _cmp_expr(self):
        left = self._unary()
        tok = self._peek()
        if tok and tok[0] == "op":
            self._next()
            right = self._unary()
            return ("cmp", tok[1], left, right)
        return left

    def _unary(self):
        tok = self._peek()
        if tok and tok[0] == "not":
            self._next()
            return ("not", self._unary())
        return self._operand()

    def _operand(self):
        tok = self._next()
        if tok is None:
            raise ValueError("Unexpected end of when expression")
        kind, value = tok
        if kind == "lit":
            return ("lit", value)
        if kind == "path":
            return ("path", value)
        if kind == "lbracket":
            items = []
            tok = self._peek()
            if tok and tok[0] == "rbracket":
                self._next()
                return ("list", items)
            while True:
                items.append(self._literal_value())
                tok = self._next()
                if tok is None:
                    raise ValueError("Unterminated list in when expression")
                if tok[0] == "rbracket":
                    return ("list", items)
                if tok[0] != "comma":
                    raise ValueError("Expected ',' or ']' in list literal")
        if kind == "lparen":
            node = self._or_expr()
            closing = self._next()
            if closing is None or closing[0] != "rparen":
                raise ValueError("Missing closing parenthesis in when expression")
            return node
        raise ValueError(f"Unexpected token {value!r} in when expression")

    def _literal_value(self):
        tok = self._next()
        if tok is None:
            raise ValueError("Unexpected end of list literal")
        if tok[0] == "lit":
            return tok[1]
        raise ValueError("Only literals are allowed inside a when list")


def _eval_when(node, context: dict) -> Any:
    """Evaluate a when AST against a context dict."""
    kind = node[0]
    if kind == "or":
        return any(_eval_when(part, context) for part in node[1])
    if kind == "and":
        return all(_eval_when(part, context) for part in node[1])
    if kind == "not":
        return not _eval_when(node[1], context)
    if kind == "cmp":
        _, op, left, right = node
        left_val = _eval_when(left, context)
        right_val = _eval_when(right, context)
        if op == "==":
            # Same-type coercion only; cross-type -> False; null == null -> True
            return left_val == right_val
        if op == "!=":
            return left_val != right_val
        if op == "in":
            return left_val in right_val if isinstance(right_val, (list, tuple, set)) else False
        if op == "not in":
            return left_val not in right_val if isinstance(right_val, (list, tuple, set)) else True
    if kind == "path":
        return _get_nested_value(context, node[1])
    if kind == "lit":
        return node[1]
    if kind == "list":
        return list(node[1])
    raise ValueError(f"Unknown when node kind: {kind!r}")


def _collect_paths(node: Any, out: list[str]) -> None:
    """Collect every path reference from a when AST (for policy evidence)."""
    kind = node[0]
    if kind in ("or", "and"):
        for part in node[1]:
            _collect_paths(part, out)
    elif kind == "not":
        _collect_paths(node[1], out)
    elif kind == "cmp":
        _collect_paths(node[2], out)
        _collect_paths(node[3], out)
    elif kind == "path":
        out.append(node[1])


def _get_nested_value(obj: dict, path: str) -> Any:
    """Get a nested value from a dict using dot notation and array indexing.

    Examples:
        "field" -> obj["field"]
        "user.address.city" -> obj["user"]["address"]["city"]
        "users[0].name" -> obj["users"][0]["name"]

    Missing fields, partial paths and out-of-range array indexes resolve to
    null (AC-7). The config version is exposed both as "config.yaml.version"
    (dot notation) and as the short alias "config_version".
    """
    if not isinstance(obj, dict):
        return None

    if path in (_CONFIG_VERSION_PATH, "config_version"):
        return obj.get("_config_version")

    parts = path.split(".")
    current = obj

    for part in parts:
        if not isinstance(current, dict):
            return None

        # Check for array indexing: "field[index]"
        if "[" in part and part.endswith("]"):
            field_name, index_str = part.split("[", 1)
            index_str = index_str.rstrip("]")
            try:
                index = int(index_str)
            except ValueError:
                return None
            current = current.get(field_name)
            if isinstance(current, list) and 0 <= index < len(current):
                current = current[index]
            else:
                return None
        else:
            current = current.get(part)

        if current is None:
            return None

    return current


def evaluate_policy(event: dict, config: dict) -> dict | None:
    """Evaluate YAML policies against an event with the terminal default."""
    return evaluate_policy_stage(event, config, stage="terminal")


def evaluate_policy_stage(
    event: dict, config: dict, *, stage: str = "terminal"
) -> dict | None:
    """Evaluate YAML policies for one stage.

    The first matching rule wins. A policy_decision event with rule_id,
    action, evidence, stage, mode and enforced is logged for the match.
    """
    if stage not in ("preflight", "terminal"):
        raise ValueError(f"Unsupported policy stage: '{stage}'.")

    version = config.get("version", "0.0.0")
    policies = config.get("policies", []) or []
    mode = config.get("policy_mode") or "observe"

    # Evaluation context: full event + config version. The when expression
    # references the version via dot notation (config.yaml.version) or the
    # short alias config_version (AC-7).
    context = {**event, "_config_version": version}

    for policy in policies:
        if (policy.get("stage") or "terminal") != stage:
            continue
        rule_id = policy.get("id")
        when = policy.get("when", "")
        action = policy.get("action")

        if not when or not rule_id or not action:
            continue

        # Evaluate the when condition; malformed expressions never match
        try:
            node = _WhenParser(_tokenize_when(when)).parse()
            matches = bool(_eval_when(node, context))
        except Exception:
            continue

        if matches:
            evidence = _extract_referenced_fields(when, event, version)
            enforced = (
                mode == "enforce"
                and action == "deny"
                and (stage == "preflight" or event.get("status") != "error")
            )

            result = {
                "rule_id": rule_id,
                "action": action,
                "evidence": evidence,
                "stage": stage,
                "mode": mode,
                "enforced": enforced,
            }

            # Log policy_decision event
            log_event(
                "policy_decision",
                **event,
                rule_id=rule_id,
                action=action,
                evidence=evidence,
                stage=stage,
                mode=mode,
                enforced=enforced,
            )

            return result

    return None


def _extract_referenced_fields(condition: str, event: dict, version: str) -> dict:
    """Extract all event fields referenced in a when expression.

    Evidence maps every referenced field to its value, including null values.
    Config version references resolve to the actual configured version.
    """
    evidence: dict = {}

    paths: list[str] = []
    try:
        _collect_paths(_WhenParser(_tokenize_when(condition)).parse(), paths)
    except ValueError:
        paths = []

    for path in paths:
        if path in (_CONFIG_VERSION_PATH, "config_version"):
            continue  # handled explicitly below
        value = _get_nested_value(event, path)
        if value is not None or path in event:
            evidence[path] = value

    if _CONFIG_VERSION_PATH in condition:
        evidence[_CONFIG_VERSION_PATH] = version
    elif "config_version" in condition:
        evidence["config_version"] = version

    return evidence


# --- Grafana Dashboard Generation ---

def create_dashboard(output_path: Path | None = None) -> Path:
    """Create the Grafana dashboard JSON file.

    Args:
        output_path: Optional custom path. Defaults to docs/observability/grafana-dashboard.json.

    Returns:
        Path to the created dashboard file.
    """
    if output_path is None:
        working_dir = get_working_dir()
        output_path = working_dir / "docs" / "observability" / "grafana-dashboard.json"

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # The OTel collector adds ``_total`` to counters and ``_seconds_bucket`` to
    # the duration histogram. Poseidon is a CLI: each run exports a fresh
    # snapshot, so panels query the latest exported values, not a long-lived
    # process counter. ``or vector(0)`` keeps empty panels at zero.
    def counter(name: str) -> str:
        return f"sum({name}_total) or vector(0)"

    duration_query = (
        "histogram_quantile(0.95, sum by (le, phase_id) "
        f"({PHASE_DURATION}_seconds_bucket))"
    )
    success_query = (
        f"(sum({FIRST_ATTEMPT_SUCCESSES}_total) / "
        f"clamp_min(sum({FIRST_ATTEMPT_RUNS}_total), 1e-9)) or vector(0)"
    )
    datasource = {"type": "prometheus", "uid": "${DS_PROMETHEUS}"}
    panels = [
        {
            "id": "phase_duration",
            "title": "Phase Duration",
            "type": "graph",
            "datasource": datasource,
            "targets": [
                {
                    "expr": duration_query,
                    "legendFormat": "p95 {{phase_id}}",
                    "refId": "A",
                }
            ],
        },
        {
            "id": "first_attempt_success",
            "title": "First Attempt Success Rate",
            "type": "stat",
            "datasource": datasource,
            "targets": [
                {"expr": success_query, "legendFormat": "success", "refId": "A"}
            ],
        },
        {
            "id": "retries_resumes",
            "title": "Retries & Resumes",
            "type": "graph",
            "datasource": datasource,
            "targets": [
                {
                    "expr": f"sum by (phase_id) ({RETRIES_RESUMES}_total) or vector(0)",
                    "legendFormat": "{{phase_id}}",
                    "refId": "A",
                }
            ],
        },
        {
            "id": "illegal_transitions_blocked",
            "title": "Illegal Transitions Blocked",
            "type": "stat",
            "datasource": datasource,
            "targets": [{"expr": counter(ILLEGAL_TRANSITIONS), "refId": "A"}],
        },
        {
            "id": "invalid_artifacts_rejected",
            "title": "Invalid Artifacts Rejected",
            "type": "stat",
            "datasource": datasource,
            "targets": [{"expr": counter(INVALID_ARTIFACTS), "refId": "A"}],
        },
        {
            "id": "provider_fatal_errors",
            "title": "Provider Fatal Errors & Detection Time",
            "type": "graph",
            "datasource": datasource,
            "targets": [{"expr": counter(PROVIDER_FATAL_ERRORS), "refId": "A"}],
        },
        {
            "id": "human_overrides",
            "title": "Human Overrides",
            "type": "stat",
            "datasource": datasource,
            "targets": [{"expr": counter(HUMAN_OVERRIDES), "refId": "A"}],
        },
        {
            "id": "tokens_cost",
            "title": "Tokens & Cost",
            "type": "graph",
            "datasource": datasource,
            "targets": [
                {
                    "expr": f"sum by (kind) ({TOKENS}_total) or vector(0)",
                    "legendFormat": "{{kind}} tokens",
                    "refId": "A",
                },
                {"expr": counter(COST_USD), "legendFormat": "cost USD", "refId": "B"},
            ],
        },
    ]

    dashboard = {
        "title": "Poseidon Observability",
        "uid": "poseidon-observability",
        "timezone": "utc",
        "__inputs": [
            {
                "name": "DS_PROMETHEUS",
                "label": "Prometheus",
                "type": "datasource",
                "pluginId": "prometheus",
                "pluginName": "Prometheus",
            }
        ],
        "panels": panels,
        "schemaVersion": 16,
        "version": 1,
        "editable": True,
        "time": {"from": "now-6h", "to": "now"},
        "refresh": "30s",
    }

    # Atomic write: temp file + os.replace
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    temp_path.write_text(json.dumps(dashboard, indent=2), encoding="utf-8")
    try:
        os.replace(temp_path, output_path)
    except OSError:
        # Fallback for cross-filesystem on Windows
        import shutil
        shutil.move(str(temp_path), str(output_path))

    return output_path


# --- OTLP Export ---

def _try_import_opentelemetry():
    """Lazily probe for opentelemetry modules.

    Callers must check POSEIDON_OTLP_ENDPOINT *before* calling this so that
    opentelemetry is never imported when OTLP export is disabled (AC-3,
    zero-cost when disabled). Returns (available, modules_dict).
    """
    try:
        import importlib.util

        if importlib.util.find_spec("opentelemetry") is None:
            return False, {}

        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SpanExportResult

        return True, {
            "OTLPSpanExporter": OTLPSpanExporter,
            "TracerProvider": TracerProvider,
            "Resource": Resource,
            "SERVICE_NAME": SERVICE_NAME,
            "SpanExportResult": SpanExportResult,
        }
    except ImportError:
        return False, {}


_OTLP_EXPORT_TIMEOUT_SECONDS = 5  # Spec mitigation: 5s total (2s conn + 3s read)


def _export_otlp_once(events: list[dict], modules: dict, endpoint: str, timeout: float) -> None:
    """Build and export one batch, raising on any exporter failure."""
    resource = modules["Resource"].create({modules["SERVICE_NAME"]: "poseidon"})
    provider = modules["TracerProvider"](resource=resource)
    tracer = provider.get_tracer("poseidon")
    exporter = modules["OTLPSpanExporter"](endpoint=endpoint, timeout=timeout)

    spans = []
    for event in events:
        # ``log_event`` already redacted buffered events; direct US-001 calls
        # outside a flush still redact here before export.
        safe_event = event if _STATE.flushing else redact_sensitive(event)
        span = tracer.start_span(safe_event.get("event", "unknown"))
        span.set_attribute("poseidon.run_id", safe_event.get("run_id", ""))
        span.set_attribute("poseidon.phase_id", safe_event.get("phase_id", ""))
        span.set_attribute("poseidon.attempt", safe_event.get("attempt", 0))
        span.set_attribute("poseidon.spec_hash", safe_event.get("spec_hash", ""))
        span.set_attribute("poseidon.executor", safe_event.get("executor", ""))
        span.set_attribute("poseidon.model", safe_event.get("model", ""))
        span.set_attribute("poseidon.policy_version", safe_event.get("policy_version", ""))
        span.set_attribute("poseidon.parent_span_id", safe_event.get("parent_span_id", ""))
        span.end()
        spans.append(span)

    result = exporter.export(spans)
    if result != modules["SpanExportResult"].SUCCESS:
        raise RuntimeError("OTLP export failed")


def export_otlp_spans(
    events: list[dict],
    *,
    timeout: float = _OTLP_EXPORT_TIMEOUT_SECONDS,
    attempts: int = 1,
    backoff_seconds: float = 0.0,
    budget_seconds: float | None = None,
) -> bool:
    """Export events as OTLP/HTTP protobuf spans (OTLP 1.0, 1 span/event).

    US-001's single-attempt behavior is the default. US-002's flush passes a
    total budget, two attempts and a 1 s backoff; each attempt is bounded by
    the remaining budget. One ``fatal_error`` is logged after the last failed
    attempt, and export never raises.
    """
    endpoint = os.environ.get("POSEIDON_OTLP_ENDPOINT")
    if not endpoint:
        return False

    has_otel, modules = _try_import_opentelemetry()
    if not has_otel:
        # Preserve US-001's default error text; US-002's flush uses the
        # uniform AC-4 message after its final attempt.
        error = (
            "OTLP export failed"
            if attempts != 1 or budget_seconds is not None
            else "OTLP export failed: opentelemetry not available"
        )
        log_event("fatal_error", error=error, phase="unknown")
        return False

    budget = timeout if budget_seconds is None else budget_seconds
    deadline = time.monotonic() + budget
    for attempt in range(max(1, int(attempts))):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        attempt_timeout = timeout if budget_seconds is None else min(timeout, remaining)
        try:
            _export_otlp_once(events, modules, endpoint, attempt_timeout)
            return True
        except Exception:
            if attempt + 1 >= attempts:
                break
            remaining = deadline - time.monotonic()
            if remaining <= backoff_seconds:
                break
            time.sleep(backoff_seconds)

    log_event("fatal_error", error="OTLP export failed", phase="unknown")
    return False


__all__ = [
    "get_working_dir",
    "log_event",
    "validate_event",
    "redact_sensitive",
    "evaluate_policy",
    "create_dashboard",
    "export_otlp_spans",
    "set_run_context",
    "clear_run_context",
    "event_chain_snapshot",
    "flush_otlp_events",
]