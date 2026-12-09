# GOLDFISH AUDIT — US-007 Extended Offline Doctor

- **Round:** 1
- **Verdict:** `changes-required`
- **Date:** 2026-12-08

## Finding

**B-1 — CONTRACT_DRIFT — AC-3 vs AC-6.** The spec requires dotted `importlib.util.find_spec` probes for OpenTelemetry while also prohibiting OTel imports. CPython 3.12 imports parent packages during dotted discovery: `find_spec("opentelemetry.sdk.metrics")` leaves `opentelemetry` and `opentelemetry.sdk` in `sys.modules`, and exporter discovery additionally loads `.http.version`.

## Required correction

Avoid weakening the offline guarantee or making tests environment-dependent:

- Keep `find_spec("litellm")` for the API integration (no parent side effect).
- Check the `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-http` distributions through `importlib.metadata.distribution`, treating `PackageNotFoundError` as a failed required dependency.
- Do not use dotted OTel `find_spec`; no OTel module may be imported during Doctor.
- T-3 must cover distribution/probe outcomes; T-6 can then assert no OTel/litellm/core imports in a fresh subprocess.

Local verification confirmed distribution metadata returns versions 1.46.1 with zero `opentelemetry*` entries in `sys.modules`.

No other scope expansion is required. Existing Doctor behavior, executor override checks, URL redaction, permission checks and static validation remain unchanged.
