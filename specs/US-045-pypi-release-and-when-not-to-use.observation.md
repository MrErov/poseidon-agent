---
phase: odd
spec_id: US-045
spec_version: 0.1.2
verdict: approved
effective_verdict: approved
observed_by: Navigator
observed_at: 2026-12-24
---

# ODD Observation: US-045 — PyPI Release 4.8.0 & When NOT to Use

Navigator confirmed Phase 3 observation on 2026-12-24:

1. `poseidon --version` prints `poseidon 4.8.0`, `uv lock --check --offline` exits `0`, and `uv build` generates `poseidon_agent-4.8.0-py3-none-any.whl` (with all 6 bundled `poseidon/.meta-skills/*.md`) plus `poseidon_agent-4.8.0.tar.gz` (covered by `tests/test_docs_sync.py` T-1 and `tests/test_packaging.py`).
2. Trilingual `README{,.es,.pt}.md` and `docs/{,es/,pt/}{installation,quickstart,architecture}.md` display the upfront 4-bullet "When NOT to use" block before localized Quickstart, PyPI badge, `[api]` vs no-extra local CLI installs, and the engine-owned `.meta-skills/02..05` Keel Nav note (covered by `tests/test_docs_sync.py` T-4/T-5 and `tests/test_docs_links.py`).
3. `.github/workflows/release.yml` defines `publish-pypi` with `needs: [build-windows, build-linux, build-macos]`, `if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')`, `environment: pypi`, OIDC `id-token: write`, and zero static tokens (covered by `tests/test_release_workflow.py` T-3).
