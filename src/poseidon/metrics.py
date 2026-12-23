"""OTLP run metrics for the Grafana dashboard (US-005).

The module is intentionally free of top-level OpenTelemetry imports: importing
``poseidon.metrics`` must stay cheap and must not import the metrics SDK when
``POSEIDON_OTLP_METRICS_ENDPOINT`` is unset. The builder is pure so it can be
tested without an exporter; the exporter is best-effort and never raises.
"""

from __future__ import annotations

import math
import os
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# OTel instrument names. Prometheus suffixes are added by the collector:
# counters gain ``_total`` and the histogram gains ``_seconds``/``_bucket``/etc.
PHASE_DURATION = "poseidon_phase_duration"
PHASE_RUNS = "poseidon_phase_runs"
FIRST_ATTEMPT_RUNS = "poseidon_first_attempt_runs"
FIRST_ATTEMPT_SUCCESSES = "poseidon_first_attempt_successes"
RETRIES_RESUMES = "poseidon_retries_resumes"
ILLEGAL_TRANSITIONS = "poseidon_illegal_transitions_blocked"
INVALID_ARTIFACTS = "poseidon_invalid_artifacts_rejected"
PROVIDER_FATAL_ERRORS = "poseidon_provider_fatal_errors"
HUMAN_OVERRIDES = "poseidon_human_overrides"
TOKENS = "poseidon_tokens"
COST_USD = "poseidon_cost_usd"

COUNTER_NAMES = frozenset(
    {
        PHASE_RUNS,
        FIRST_ATTEMPT_RUNS,
        FIRST_ATTEMPT_SUCCESSES,
        RETRIES_RESUMES,
        ILLEGAL_TRANSITIONS,
        INVALID_ARTIFACTS,
        PROVIDER_FATAL_ERRORS,
        HUMAN_OVERRIDES,
        TOKENS,
        COST_USD,
    }
)
METRIC_NAMES = COUNTER_NAMES | {PHASE_DURATION}

# Second-scale buckets: CLI phases range from sub-second failures to long runs.
HISTOGRAM_BUCKETS = (
    0.1,
    0.5,
    1.0,
    2.0,
    5.0,
    10.0,
    30.0,
    60.0,
    120.0,
    300.0,
    600.0,
    1800.0,
    3600.0,
)

_OTLP_EXPORT_TIMEOUT_SECONDS = 5.0
_INVALID_ARTIFACT_ERRORS = frozenset(
    {"ArtifactSaveError", "ArtifactValidationError"}
)
_PROVIDER_ERRORS = {"CompletionError", "DelegationError"}


@dataclass(frozen=True)
class RunMetrics:
    """One phase run's metrics, ready to be recorded on an OTel meter."""

    duration_seconds: float
    attributes: dict[str, str]
    counters: dict[str, float]
    token_counts: dict[str, int]
    cost_usd: float | None


def _read_field(value: Any, name: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)


def _non_negative_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if math.isfinite(value) and value >= 0 and value.is_integer():
            return int(value)
    return None


def _non_negative_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isfinite(number) and number >= 0:
            return number
    return None


def extract_usage(response: Any) -> dict[str, Any] | None:
    """Best-effort extraction of LiteLLM usage and cost.

    ``usage`` may be a mapping or an object. ``response_cost`` is read from the
    response attribute first, then from ``_hidden_params``. Invalid, negative or
    non-finite values are ignored. Returns only the keys present, or ``None``.
    """
    usage = _read_field(response, "usage")
    prompt = _non_negative_int(_read_field(usage, "prompt_tokens"))
    completion = _non_negative_int(_read_field(usage, "completion_tokens"))

    cost = _non_negative_float(_read_field(response, "response_cost"))
    if cost is None:
        hidden = _read_field(response, "_hidden_params")
        cost = _non_negative_float(_read_field(hidden, "response_cost"))

    result: dict[str, Any] = {}
    if prompt is not None:
        result["prompt_tokens"] = prompt
    if completion is not None:
        result["completion_tokens"] = completion
    if cost is not None:
        result["cost_usd"] = cost
    return result or None


def build_run_metrics(
    outcome: Mapping[str, Any],
    run_context: Mapping[str, Any],
    usage: Mapping[str, Any] | None = None,
    duration_seconds: float = 0.0,
    human_override_reason: str | None = None,
) -> RunMetrics:
    """Build one run's metrics without touching OpenTelemetry or the network."""
    try:
        duration = float(duration_seconds)
    except (TypeError, ValueError):
        duration = 0.0
    if not math.isfinite(duration) or duration < 0:
        duration = 0.0

    status = str(outcome.get("status", ""))
    attributes = {
        "phase_id": str(run_context.get("phase_id", "")),
        "executor": str(run_context.get("executor", "")),
        "model": str(run_context.get("model", "")),
        "status": status,
        "policy_version": str(run_context.get("policy_version", "")),
    }

    counters: dict[str, float] = {PHASE_RUNS: 1.0}
    attempt = run_context.get("attempt", 1)
    if attempt == 1:
        counters[FIRST_ATTEMPT_RUNS] = 1.0
        if status == "success":
            counters[FIRST_ATTEMPT_SUCCESSES] = 1.0
    elif attempt > 1:
        counters[RETRIES_RESUMES] = 1.0

    error_type = outcome.get("error_type")
    if error_type == "IllegalTransitionError":
        counters[ILLEGAL_TRANSITIONS] = 1.0
    elif error_type in _INVALID_ARTIFACT_ERRORS:
        counters[INVALID_ARTIFACTS] = 1.0
    elif error_type in _PROVIDER_ERRORS:
        counters[PROVIDER_FATAL_ERRORS] = 1.0
    if human_override_reason:
        counters[HUMAN_OVERRIDES] = 1.0

    token_counts: dict[str, int] = {}
    if usage:
        prompt = _non_negative_int(_read_field(usage, "prompt_tokens"))
        completion = _non_negative_int(_read_field(usage, "completion_tokens"))
        if prompt is not None:
            token_counts["prompt"] = prompt
        if completion is not None:
            token_counts["completion"] = completion

    cost_usd = _non_negative_float(_read_field(usage, "cost_usd")) if usage else None
    return RunMetrics(
        duration_seconds=duration,
        attributes=attributes,
        counters=counters,
        token_counts=token_counts,
        cost_usd=cost_usd,
    )


def record_run_metrics(meter: Any, run_metrics: RunMetrics) -> None:
    """Record a ``RunMetrics`` snapshot on an OpenTelemetry meter."""
    attributes = dict(run_metrics.attributes)
    histogram = meter.create_histogram(
        PHASE_DURATION,
        unit="s",
        description="Phase run duration in seconds",
        explicit_bucket_boundaries_advisory=HISTOGRAM_BUCKETS,
    )
    histogram.record(run_metrics.duration_seconds, attributes)

    for name, value in run_metrics.counters.items():
        meter.create_counter(name, description=f"Poseidon counter {name}").add(
            value, attributes
        )

    for kind, count in run_metrics.token_counts.items():
        meter.create_counter(TOKENS, description="Tokens used by the phase").add(
            count, {**attributes, "kind": kind}
        )

    if run_metrics.cost_usd is not None:
        meter.create_counter(COST_USD, description="Phase cost in US dollars").add(
            run_metrics.cost_usd, attributes
        )


def _try_import_otel_metrics() -> tuple[bool, dict[str, Any]]:
    """Lazily probe the metrics SDK only (never the trace exporter)."""
    try:
        import importlib.util

        if importlib.util.find_spec("opentelemetry.sdk.metrics") is None:
            return False, {}

        from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
            OTLPMetricExporter,
        )
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import (
            InMemoryMetricReader,
            MetricExportResult,
        )
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource

        return True, {
            "OTLPMetricExporter": OTLPMetricExporter,
            "MeterProvider": MeterProvider,
            "InMemoryMetricReader": InMemoryMetricReader,
            "MetricExportResult": MetricExportResult,
            "Resource": Resource,
            "SERVICE_NAME": SERVICE_NAME,
        }
    except ImportError:
        return False, {}


def _log_metrics_error(detail: str) -> None:
    """Log a metrics failure without ever breaking the phase."""
    try:
        # Local import avoids a cycle: utils imports metric names for the dashboard.
        from poseidon.utils import log_event

        log_event(
            "error",
            error=f"OTLP metrics export failed: {detail}",
            phase="unknown",
        )
    except Exception:
        pass


def export_otlp_metrics(
    run_metrics: RunMetrics,
    endpoint: str | None = None,
    timeout: float = _OTLP_EXPORT_TIMEOUT_SECONDS,
) -> bool:
    """Collect and export exactly one snapshot, observing the exporter result.

    One monotonic deadline covers collection, export and cleanup. Every failure
    produces exactly one Poseidon ``error`` event and returns ``False``; only an
    observed ``MetricExportResult.SUCCESS`` within the budget returns ``True``.
    """
    endpoint = endpoint or os.environ.get("POSEIDON_OTLP_METRICS_ENDPOINT")
    if not endpoint:
        return False

    started = time.monotonic()
    deadline = started
    exporter: Any = None
    provider: Any = None
    failure: Exception | None = None

    def remaining_ms() -> int:
        return max(0, math.ceil((deadline - time.monotonic()) * 1000))

    try:
        timeout_seconds = max(0.0, float(timeout))
        deadline = started + timeout_seconds
        has_otel, modules = _try_import_otel_metrics()
        if not has_otel:
            raise RuntimeError("opentelemetry not available")
        if remaining_ms() == 0:
            raise TimeoutError(f"export exceeded {timeout_seconds:g} s budget")

        resource = modules["Resource"].create({modules["SERVICE_NAME"]: "poseidon"})
        exporter = modules["OTLPMetricExporter"](
            endpoint=endpoint,
            timeout=max(0.0, deadline - time.monotonic()),
        )
        reader = modules["InMemoryMetricReader"]()
        provider = modules["MeterProvider"](resource=resource, metric_readers=[reader])
        record_run_metrics(provider.get_meter("poseidon"), run_metrics)
        metrics_data = reader.get_metrics_data()

        export_timeout_ms = remaining_ms()
        if export_timeout_ms == 0:
            raise TimeoutError(f"export exceeded {timeout_seconds:g} s budget")
        result = exporter.export(metrics_data, timeout_millis=export_timeout_ms)
        if result != modules["MetricExportResult"].SUCCESS:
            result_name = getattr(result, "name", str(result))
            raise RuntimeError(f"exporter returned {result_name}")
        if time.monotonic() > deadline:
            raise TimeoutError(f"export exceeded {timeout_seconds:g} s budget")
    except Exception as exc:
        failure = exc
    finally:
        # Cleanup is independent for each resource: one failure must not skip the
        # other shutdown, and cleanup errors are folded into the single log below.
        if provider is not None:
            try:
                provider.shutdown(timeout_millis=remaining_ms())
            except Exception as exc:
                if failure is None:
                    failure = exc
        if exporter is not None:
            try:
                exporter.shutdown(timeout_millis=remaining_ms())
            except Exception as exc:
                if failure is None:
                    failure = exc

    if failure is not None:
        _log_metrics_error(str(failure))
        return False
    return True


__all__ = [
    "COST_USD",
    "COUNTER_NAMES",
    "FIRST_ATTEMPT_RUNS",
    "FIRST_ATTEMPT_SUCCESSES",
    "HISTOGRAM_BUCKETS",
    "HUMAN_OVERRIDES",
    "ILLEGAL_TRANSITIONS",
    "INVALID_ARTIFACTS",
    "METRIC_NAMES",
    "PHASE_DURATION",
    "PHASE_RUNS",
    "PROVIDER_FATAL_ERRORS",
    "RETRIES_RESUMES",
    "TOKENS",
    "RunMetrics",
    "build_run_metrics",
    "export_otlp_metrics",
    "extract_usage",
    "record_run_metrics",
]
