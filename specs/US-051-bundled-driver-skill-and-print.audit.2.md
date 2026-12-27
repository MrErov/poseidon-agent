---
audit: goldfish
version: 0.1.0
spec_id: US-051
spec_version_audited: 0.1.1
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 4
findings_info: 4
audited_at: 2026-12-26
audited_by: 02-egm-goldfish-audit
audit_round: 2
---

# GOLDFISH AUDIT: US-051 — Bundled Harness Driver Skill & `poseidon skill print`

## Verdict

**audited** — 0 blocking, 4 warning, 4 info.

## Blocking findings (0)

None.

## Warnings (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | HIDDEN_ASSUMPTION | §2 AC-2 / §3.1 vs §2 AC-3 / §3.2 / §4 T-3 | `read_bundled_driver_skill()` specifies `_read_bytes(path).decode("utf-8")` (preserving CRLF bytes) while AC-3, §3.2, and T-3 require output to equal `SKILL.md.read_text(encoding="utf-8")` (which normalizes CRLF to LF by default), leaving an unstated LF-only line-ending assumption on Windows. |
| W2 | AMBIGUITY | §2 AC-2 / §3.1 / §4 T-2 | AC-2's Given and T-2 refer to a "symlinked package dir/file" falling through to the second base, whereas §3.1 and AC-2's Then compute `base` via `Path(__file__).resolve().parent` (dereferencing any symlink on the package directory itself) and apply `os.lstat` only to `skills`, `skills/poseidon-harness-driver`, and `SKILL.md`. |
| W3 | UNTESTABLE | §2 AC-5 / §3.2 / §4 T-5 | AC-5 requires `consumes_commands` to remain "unchanged" and `SKILL.md` to stay `<= 250` lines, yet neither the expected `consumes_commands` value nor either check appears in §3.2 or T-5's assertion scope. |
| W4 | GAP | Frontmatter `test_command` / §4 | `src/poseidon/main.py` is modified to register a new `skill` Typer sub-app, yet `test_command` and §4 omit `tests/test_cli.py`, the CLI test suite listed in `docs/context/cli.md`. |

## Info (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | HIDDEN_ASSUMPTION | §2 AC-2 / §3.1 | Evaluating `Path(__file__).resolve().parents[2]` unconditionally assumes `provision.py` sits at least three directory levels below the filesystem root and raises `IndexError` on shallower layouts. |
| I2 | GAP | §3.1 vs §2 / §4 | `DRIVER_SKILL_RELPATH` and `__all__` export membership are required by §3.1 but are not covered by any AC in §2 or test in §4. |
| I3 | GAP | §1 vs §2 AC-1 / §4 T-1 | §1 targets bundling inside both wheels and PyInstaller binaries, whereas AC-1 and T-1 verify a built wheel artifact directly and verify PyInstaller bundling only via `build.spec` inspection. |
| I4 | GAP | §2 AC-5 / `docs/context/cli.md` | AC-5 requires adding `"skill print"` and `"US-051"` to `docs/context/cli.md` without noting the existing `Gotchas` statement that `build.spec` mirrors `provision.SKILL_FILES`, which becomes partial once `driver_skill_datas` is added. |

## 8. Navigator overrides

None.

## Auditor's note

Self-consistency checks against §7 exit gates pass (≤120 lines, 5 ACs mapped to T-1..T-5, clean out-of-scope separation from `write_scope`). Only the four provided inputs were used; no other files were read or modified.
