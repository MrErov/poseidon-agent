# Known Limitations

> Gaps in the Keel Nav methodology that Poseidon ships in `.meta-skills/`.
> They are documented and accepted, not engine bugs: they are places where
> the method deliberately stops so it can stay small.
>
> This list originated in the Keel Nav repository and is maintained here for
> the bundled snapshot. The 11 live gaps across Skills 03, 04, and 05 are
> listed below. If a gap blocks a real pilot twice, it graduates into a
> Phase 1a spec before it becomes code.

---

## [Skill 03 — TDD Cycle](../.meta-skills/03-tdd-cycle.md)

| # | Gap | Workaround |
|---|-----|------------|
| 1 | **Test framework selection.** The skill does not prescribe a test framework. It relies on the repo's existing convention; if none, the agent picks the most standard option for the language and declares it. | State the framework in the spec's Section 7 (Exit Gate) or in the phase invocation. |
| 2 | **Coverage threshold.** No numeric threshold is enforced. The skill uses manual per-line traceability ("cite the test") as a substitute. | Use tool coverage as a supplement; never as a certification. |
| 3 | **Cross-context tests.** A test exercising two bounded contexts is out of scope for Phase 2 (it belongs to Phase 3's vertical slice). | Declare cross-context tests in the spec's Section 6 (Observation Notes) and cover them in Phase 3. |

## [Skill 04 — ODD Vertical Slice](../.meta-skills/04-odd-vertical-slice.md)

| # | Gap | Workaround |
|---|-----|------------|
| 4 | **UI test tool selection.** The skill does not prescribe Playwright/Cypress/RTL. It follows repo convention. | Declare the tool in the spec's Section 7 or in the phase invocation. |
| 5 | **DB migration convention.** The skill does not prescribe Alembic/Prisma/raw SQL. It follows repo convention. | If the repo has no precedent, ask the Navigator before choosing. |
| 6 | **Observation checklist persistence (resolved in US-050).** `templates/observation-report.template.md` and `poseidon observe` now persist `specs/<spec>.observation.md` atomically offline. | Use `poseidon observe --spec <path> --verdict approved\|failed\|blocked --observed-by <name> --json`. |

## [Skill 05 — Drift Control](../.meta-skills/05-drift-control.md)

| # | Gap | Workaround |
|---|-----|------------|
| 7 | **Dead code detection.** The skill finds unjustified *files*, not unused *functions* within justified files. | Manual review of justified files during Phase 4. A per-language linter could formalize this later. |
| 8 | **Complexity thresholds.** No formal check for "this function is 500 lines and no AC justifies the length". | Manual review by the Navigator. A linter integration could formalize it. |
| 9 | **Dependency audit.** No check for unused `package.json` / `pyproject.toml` entries. | Manual review. Out of scope for the current release. |
| 10 | **Override retirement.** Overrides have a `scope` field, but no automatic retirement when the scope is satisfied. | The Navigator explicitly retires them in the next drift report (manual for the current skill version). |
| 11 | **Cross-context drift.** If a spec touches two contexts and one context's code was modified after certification, the report does not re-audit the other context. | Multi-spec drift coordination is a future concern. For now, run Phase 4 per spec. |

---

## Scope of this file

This file tracks methodology debt only. Poseidon engine risks live in
[`docs/context/02-risk-register.md`](context/02-risk-register.md); bugs belong
in the [issue tracker](https://github.com/MrErov/poseidon-agent/issues).

## How these gaps evolve

Each item is a candidate for a future release. The pattern:

1. A gap becomes a **blocker** when a real pilot project hits it twice.
2. It becomes a **feature** when the workaround stabilizes into a shape
   that is general, not repo-specific.
3. It becomes a **spec** (Phase 1a) before it becomes code.

When a gap closes, remove it from this file and update the count in
[`Skill 05`](../.meta-skills/05-drift-control.md#known-gaps). Until then,
this file is the authoritative record.
