---
audit: drift
version: 0.1.0
spec_id: US-045
spec_version: 0.1.2
drift_round: 1
audit_ref: specs/US-045-pypi-release-and-when-not-to-use.audit.3.md
observation_ref: specs/US-045-pypi-release-and-when-not-to-use.observation.md
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
audited_at: 2026-12-24
audited_by: 05-drift-control
---

# DRIFT REPORT: US-045 — PyPI Release and When Not to Use

## 1. Gate Check & Verdict

- **Spec status at load:** `observed` (pass)
- **Goldfish audit:** `specs/US-045-pypi-release-and-when-not-to-use.audit.3.md` (`effective_verdict: audited`, 0 blocking) (pass)
- **Section 6 observations:** present and Navigator-approved in `specs/US-045-pypi-release-and-when-not-to-use.observation.md` (pass)
- **Verdict:** **`no-drift`** — 0 blocking, 0 overridden, 0 unaddressed.

## 2. Declared Code Scope

Bounded to the 20 files in `spec.write_scope` (18 production/metadata/workflow/doc files + 2 test files; uncommitted US-044 changes in the working tree are outside US-045 scope):
- Metadata/packaging: `pyproject.toml`, `src/poseidon/version.py`, `uv.lock`, `CHANGELOG.md`, `SECURITY.md`
- Release workflow: `.github/workflows/release.yml`
- Public docs (en/es/pt): `README.md`, `README.es.md`, `README.pt.md`, `docs/{,es/,pt/}installation.md`, `docs/{,es/,pt/}quickstart.md`, `docs/{,es/,pt/}architecture.md`
- Tests: `tests/test_docs_sync.py`, `tests/test_release_workflow.py`

## 3. Forward Traceability (Spec → Code)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test (`file:test`) | Verdict |
|----|------------------------------|--------------------|---------|
| AC-1 | `pyproject.toml:7-8,60-64`, `src/poseidon/version.py:9`, `uv.lock:2106-2107`, `SECURITY.md:9-10` | `tests/test_docs_sync.py::test_us045_t1_package_metadata_version_lock_and_security` | `match` |
| AC-2 | `CHANGELOG.md:1-26` (`## [Unreleased]` blank, `## [4.8.0] - 2026-12-24` with `US-028`..`US-045` bullets, `## [4.7.0]`) | `tests/test_docs_sync.py::test_t1_changelog_promotes_us028_through_us045_to_480` | `match` |
| AC-3 | `.github/workflows/release.yml:3-12,371-403` (`on:` intact, `publish-pypi` OIDC job, `uv build`, tag/version + wheel smoke, zero static tokens) | `tests/test_release_workflow.py::test_us045_t3_release_workflow_publish_pypi_oidc_contract` + existing binary-job tests | `match` |
| AC-4 | `README.md:12-14,30,51-67,122`, `README.es.md:12-14,30,51-67,122`, `README.pt.md:12-14,30,51-67,122` | `tests/test_docs_sync.py::test_t2_readmes_reflect_v480_pypi_when_not_and_capabilities[en|es|pt]` | `match` |
| AC-5 | `docs/{,es/,pt/}installation.md:12-29,43-62`, `docs/{,es/,pt/}quickstart.md:7-16`, `docs/{,es/,pt/}architecture.md:35` | `tests/test_docs_sync.py::test_us045_t5_installation_and_quickstart_use_pypi_and_keep_binaries[en|es|pt]`, `test_t4_architecture_guides_document_antigravity_gates_and_bootstrapping[en|es|pt]` | `match` |

### 3.2 Interface Contracts (§3.1 & §3.2)

| Contract | Verification | Verdict |
|----------|--------------|---------|
| `pyproject.toml` version/description/urls + `version.py` + `uv.lock` | `4.8.0`, exact English description, exact 4 `[project.urls]` keys/URLs, lockfile parity | `match` |
| `SECURITY.md` table | `4.8.x` Yes, `< 4.8` No, `4.7.x` removed | `match` |
| `publish-pypi` workflow job | `ubuntu-latest`, `needs: [build-windows, build-linux, build-macos]`, exact `if`, `environment: pypi`, `permissions: {id-token: write, contents: read}`, Python 3.12 + `uv`, `uv build --out-dir dist`, tag + `.venv-smoke/bin/poseidon --version` check, `pypa/gh-action-pypi-publish@release/v1`, no static tokens | `match` |
| README "When NOT to use" + PyPI badge + install commands | Placed immediately before localized Quickstart; 4 `- ` bullets with required topic tokens; PyPI badge; `[api]` + no-extra commands; no `git+https://` | `match` |
| Trilingual guides + `.meta-skills/02..05` note | PyPI `[api]` vs local CLI, no `git+https://`, source install + binaries preserved; `architecture.md` documents `.meta-skills/02..05`, `SpecStateMachine`, `ADR-0001` | `match` |

## 4. Backward Traceability (Code → Spec)

| Production File | Spec Anchor | Verdict |
|-----------------|-------------|---------|
| `pyproject.toml` | §3.1, AC-1 | justified |
| `src/poseidon/version.py` | §3.1, AC-1 | justified |
| `uv.lock` | §3.1, AC-1 | justified |
| `CHANGELOG.md` | AC-2 | justified |
| `SECURITY.md` | §3.1, AC-1 | justified |
| `.github/workflows/release.yml` | §3.1, AC-3 | justified |
| `README.md`, `README.es.md`, `README.pt.md` | §3.1, AC-4 | justified |
| `docs/{,es/,pt/}installation.md` | §3.1, AC-5 | justified |
| `docs/{,es/,pt/}quickstart.md` | §3.1, AC-5 | justified |
| `docs/{,es/,pt/}architecture.md` | §3.2, AC-5 | justified |

## 5. Test Traceability

| Test | Mapped AC / Baseline | Verdict |
|------|----------------------|---------|
| `tests/test_docs_sync.py::test_us045_t1_package_metadata_version_lock_and_security` | AC-1 | `match` |
| `tests/test_docs_sync.py::test_t1_changelog_promotes_us028_through_us045_to_480` | AC-2 | `match` |
| `tests/test_docs_sync.py::test_t2_readmes_reflect_v480_pypi_when_not_and_capabilities` | AC-4 | `match` |
| `tests/test_docs_sync.py::test_t4_architecture_guides_document_antigravity_gates_and_bootstrapping` | AC-5 (extended from US-043) | `match` |
| `tests/test_docs_sync.py::test_us045_t5_installation_and_quickstart_use_pypi_and_keep_binaries` | AC-5 | `match` |
| `tests/test_docs_sync.py` (4 unchanged US-043 tests: `test_t3_*`, `test_t4_executors_*`, `test_t4_usage_*`, `test_t5_context_*`) | Pre-existing baseline (untouched) | `match` |
| `tests/test_release_workflow.py::test_us045_t3_release_workflow_publish_pypi_oidc_contract` | AC-3 | `match` |
| `tests/test_release_workflow.py` (3 unchanged US-027 binary-job tests) | AC-3 regression baseline (untouched) | `match` |

## 6. Observation Traceability (§6 ODD)

| Observation | Coverage | Navigator Approved | Code Matches | Verdict |
|-------------|----------|--------------------|--------------|---------|
| `poseidon --version` (`4.8.0`), `uv lock --check --offline`, `uv build` wheel + sdist | T-1 / `test_packaging.py` | Yes (2026-12-24) | Yes | `match` |
| Trilingual READMEs & guides (4-bullet "When NOT to use", PyPI badge, `[api]` vs no-extra, `.meta-skills/02..05`) | T-4 / T-5 / `test_docs_links.py` | Yes (2026-12-24) | Yes | `match` |
| `.github/workflows/release.yml` `publish-pypi` OIDC job with `push` + `refs/tags/v*` guard | T-3 | Yes (2026-12-24) | Yes | `match` |

## 7. Findings

### 7.1 Blocking findings (0)

None.

### 7.2 Warnings / Notes (0)

None.

## 8. Navigator Overrides

None.
