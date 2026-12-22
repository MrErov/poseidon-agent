# Architecture

[English](architecture.md) · [Español](es/architecture.md) · [Português](pt/architecture.md)

```mermaid
graph LR
    UI["CLI / TUI"] --> Runner["PhaseRunner<br/>(thin orchestrator)"]
    Runner --> SM["SpecStateMachine<br/>frontmatter · gates · atomic writes"]
    Runner --> PB["PromptBuilder<br/>cold memory · context · Graphify"]
    Runner --> EE["ExecutionEngine"]
    EE --> API["LiteLLM / NVIDIA NIM"]
    EE --> CLI["Claude Code · Codex · OpenCode"]
    EE --> HERDR["Herdr (JSON-RPC 2.0)"]
    API --> ART["Artifacts + Spec status"]
    CLI --> ART
    HERDR --> ART
    ART --> SM
```

## Ecosystem

| Component | Responsibility |
|-----------|----------------|
| **[Keel Nav](https://github.com/MrErov/keel-nav)** | Defines the phases, templates, gates and conventions that make up Cold Memory. |
| **Poseidon Agent** | Resolves phases, isolates memory, delegates inference, saves artifacts and enforces the state machine. |
| **NVIDIA NIM or local CLIs** | Execute inference through LiteLLM or Claude Code, Codex and OpenCode. |
| **Graphify MCP** | Optionally injects dynamic code-graph context into Phases 1a and 1b. |

## How It Works

### Memory model

<img src="assets/diagrams/memory-model.svg" alt="Poseidon's three-layer memory model: Cold Memory from .meta-skills, fresh Hot Memory per call, and opt-in Context with Graphify" width="100%">

- **Cold Memory:** instructions resolved from `.meta-skills/` using a phase alias or exact filename; phases belong to the target project, not to Poseidon.
- **Hot Memory:** a new message list for every call, with no previous history.
- **Context:** the content of `--context` is injected before `--spec` into Hot Memory.
- **Goldfish Audit:** any phase resolved as `02-egm-goldfish-audit` displays its memory-isolation warning and runs without history.

### Phase aliases

| Alias | File in `.meta-skills/` |
|-------|--------------------------|
| `0`, `00`, `context` | `00-context-bootstrap.md` |
| `1a`, `spec` | `01-sdd-spec-writer.md` |
| `1b`, `goldfish` | `02-egm-goldfish-audit.md` |
| `2`, `tdd` | `03-tdd-cycle.md` |
| `3`, `odd` | `04-odd-vertical-slice.md` |
| `4`, `drift` | `05-drift-control.md` |

You can also provide the exact filename, with or without `.md`. If the phase does not match an alias, Poseidon searches for a Markdown file whose name starts with or contains the phase. If no match is found, it stops with a controlled error.

### Automatic artifacts

| Phase | Generated file |
|-------|----------------|
| `1a` | `specs/<name>.spec.md` |
| `1b` | `specs/<name>.audit.<N>.md` |
| `2` | `specs/<name>.tdd.<N>.md` (plus `specs/<name>.tdd.<N>.evidence.json` when `evidence_mode` is enabled) |
| `3` | `specs/<name>.observation.md` |
| `4` | `specs/<name>.drift.<N>.md` |

Writes are atomic (temp file + `os.replace`). Verdicts come only from the report frontmatter via `yaml.safe_load`; free text is ignored.

### Spec state machine

Valid transitions: `draft → audited`; `audited → {approved, implemented, observed}`; `approved → {implemented, observed, certified}`; `implemented → {observed, certified}`; `observed → certified`. Illegal jumps raise `IllegalTransitionError`. Phase 2 requires `audited`, `approved`, or `implemented` (re-entry) before any inference call.

## Internal architecture notes

- [Overview](context/00-overview.md)
- [Dependency map](context/01-dependency-map.md)
- [Risk register](context/02-risk-register.md)
- [Execution engine](context/execution.md)
- [State machine](context/state_machine.md)
