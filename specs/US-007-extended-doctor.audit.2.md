# GOLDFISH AUDIT — US-007 Extended Offline Doctor

- **Round:** 2
- **Verdict:** `changes-required`
- **Date:** 2026-12-08

B-1 from round 1 is resolved: OTel uses distribution metadata, not dotted `find_spec`, so Doctor can remain import-free. Four ambiguities remain.

| ID | Finding | Required correction |
|----|---------|---------------------|
| R-1 | `valid port` is undefined. | Port is optional (scheme default applies); if present it must be an integer 1–65535. |
| R-2 | Userinfo validity vs rendering is unclear. | Allow userinfo in an otherwise valid URL, but never render URL/host/userinfo/secrets. |
| R-3 | Singular endpoint wording is ambiguous. | Validate both `POSEIDON_OTLP_ENDPOINT` and `POSEIDON_OTLP_METRICS_ENDPOINT` with their respective exact paths. |
| R-4 | Calling `shutil.which` inside the new module would break existing `poseidon.main.shutil.which` mocks. | Inject the resolver from `main.py` at call time through an explicit `which` callable parameter. |

## Minor clarifications

- Override failure detail must include the env var and reason (`not found`/`not executable`); the full path is optional and never executed.
- T-6 must assert no `opentelemetry*`, `litellm` or `poseidon.core` modules in a fresh subprocess after import/checks.
- Section 8 remains the certified repository convention, not a new blocker.

All other ACs and the original offline scope remain viable.
