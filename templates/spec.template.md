---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: <US-ID>
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: <YYYY-MM-DD>
status: draft
goldfish_audit: pending
drift_report: pending
write_scope: []
test_command: ""
---

# SPEC: `<US-ID>` — <short User Story title>

## 1. [M] User Story

**As a** `<role>`,
**I want** `<capability>`,
**so that** <business benefit>.

**Bounded context:** `<context-name>` (reference: `docs/context/<name>.md`)

**Explicit out of scope:**
- <what does NOT belong to this story>

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | ... | ... | ... |
| AC-2 | ... | ... | ... |
| AC-3 | ... | ... | ... |

## 3. [M] Interface Contracts

### 3.1 Input contract

```
<VERB> <path/signature>
```

### 3.2 Output contract / side effects

- <what is persisted, emitted, or returned>

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | ... |
| T-2 | AC-2 | integration | ... |
| T-3 | AC-3 | e2e | ... |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** <other stories or contexts>
- **Main risk:** <what could fail>
- **Mitigation:** <how that risk is reduced>

## 6. [O] Observation Notes (ODD)

- <what the Navigator observes to validate the vertical slice>

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [ ] |
| G2 | Explicit out-of-scope list declared | [ ] |
| G3 | 3–7 verifiable acceptance criteria | [ ] |
| G4 | Every AC has at least one test in Section 4 | [ ] |
| G5 | Interface contracts complete or N/A justified | [ ] |
| G6 | Total length <= 120 lines | [ ] |
| G7 | No sections added outside this template | [ ] |

## 8. [M] Traceability Metadata

- `us_id`: <US-ID>
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: <YYYY-MM-DD>
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
