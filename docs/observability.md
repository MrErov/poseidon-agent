# Observability

[English](observability.md) · [Español](es/observability.md) · [Português](pt/observability.md)

JSONL logging, OTLP traces and OTLP metrics are independent opt-ins:

<img src="assets/diagrams/observability.svg" alt="Observability sinks: JSONL journal, OTLP traces, OTLP metrics, audit-only policies and terminal alerts" width="100%">

```bash
export POSEIDON_LOG_JSON=1
export POSEIDON_OTLP_ENDPOINT=http://localhost:4318/v1/traces          # optional
export POSEIDON_OTLP_METRICS_ENDPOINT=http://localhost:4318/v1/metrics # optional
pip install "poseidon-agent[otlp]"  # only needed for OTLP export
```

Logs go to `.poseidon/logs/poseidon.log.jsonl`. With a trace endpoint, Poseidon buffers the run's correlated events and flushes them at the terminal state with a 5-second budget and one retry. With a metrics endpoint, it exports the phase duration, outcome counters, and LiteLLM token/cost usage once, also with an independent 5-second budget. Export failures never change the phase result. Local executors do not emit token or cost metrics. For Antigravity runs, `llm_response` includes an additive `step_count` field derived from `step_update` events; when a local CLI times out after writing a valid artifact, Poseidon emits `artifact_adopted_after_timeout` after semantic validation passes.

## Opt-in raw CLI traces (`POSEIDON_TRACE=1`)

Capture scrubbed NDJSON traces from local CLI runs independently of `POSEIDON_LOG_JSON`:

```bash
export POSEIDON_TRACE=1
```

Traces are written atomically to `.poseidon/traces/<run_id>.jsonl` (including partial output on timeout). Secret scrubbing is best-effort (`redact_sensitive` plus pattern scrubbing replacing PEM keys, Bearer tokens, common API key prefixes, and secret assignments with `[REDACTED]`), and each trace file is capped at `256 KiB` (`262144` bytes) with a `trace_truncated` footer when truncated. Trace write failures never alter the phase result.

A successful phase 1a also generates `docs/observability/grafana-dashboard.json` with eight importable Prometheus panels. See `examples/observability/README.md` for a local Collector/Prometheus/Grafana stack and import instructions. Optional policies in `config.yaml` are evaluated once against the terminal event:

```yaml
version: "1.0.0"
policies:
  - id: deny-herdr
    when: "executor == 'herdr'"
    action: deny       # allow | deny
```

The first matching rule emits a correlated `policy_decision` with evidence to the enabled sinks. `deny` is audit-only: it records the decision but never blocks or changes a phase.

## Terminal notifications (optional)

Get an alert when a phase run finishes instead of polling:

```bash
export POSEIDON_NOTIFY_DESKTOP=1
export POSEIDON_NOTIFY_WEBHOOK_URL=https://hooks.example/poseidon
```

Each enabled channel sends at most one alert per started run, on success or failure; validation failures before a run starts send none. Desktop notifications use PowerShell on Windows, `osascript` on macOS and `notify-send` on Linux. The webhook receives one JSON POST with `event`, `status`, `phase`, `phase_id`, `run_id`, `attempt`, `executor`, `model` and `error_type`, with a 5-second timeout and no retries.

Notifications are best-effort and independent: a channel failure is logged as a sanitized event and never changes the phase result, artifact or exit code. They run after policy evaluation, metrics export, trace flush and context cleanup. Configuration is environment-only; `config.yaml` is unchanged.
