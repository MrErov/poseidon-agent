<div align="center">
  <img src="docs/assets/logo.png" alt="Poseidon Agent with lantern and trident" width="150">
  <h1>🔱 Poseidon Agent</h1>
  <p><strong>Put Claude Code, Codex or OpenCode inside a gated 6-phase workflow.</strong></p>
  <p>Auditable AI agents with isolated memory, deterministic gates, strict TDD and drift control — on the plan you already pay for.</p>
  <p>
    <a href="https://github.com/MrErov/poseidon-agent/releases/latest">
      <img alt="Release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml">
      <img alt="Build Status" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/codeql.yml">
      <img alt="CodeQL" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/codeql.yml?branch=main&label=CodeQL" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/blob/main/LICENSE">
      <img alt="License" src="https://img.shields.io/badge/license-MIT-green.svg" />
    </a>
    <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg" />
    <a href="https://github.com/MrErov/poseidon-agent/stargazers">
      <img alt="Stars" src="https://img.shields.io/github/stars/MrErov/poseidon-agent?style=social" />
    </a>
  </p>
</div>

<p align="center">
    <strong>English</strong> ·
    <a href="./README.pt.md">Português</a> ·
    <a href="./README.es.md">Español</a>
</p>

<img src="docs/assets/demo.gif" alt="Terminal recording: poseidon demo runs the real gates offline and Phase 2 stays blocked until the spec is audited" width="100%">

<p align="center"><em>See <code>poseidon demo</code> reject a non-compliant spec offline — no config, no API key.</em></p>

Poseidon is the deterministic execution engine for the **[Keel Nav](https://github.com/MrErov/keel-nav)** protocol. It turns a guided map into auditable software: it isolates memory, delegates inference, persists artifacts and enforces state transitions — the Navigator stays in control of every step.

<p align="center"><strong>Works with the executor you already have</strong><br>
Claude Code · Codex · OpenCode · LiteLLM (100+ models) · Herdr</p>

---

## Quickstart

**Use the AI plan you already have.** Poseidon drives Claude Code, Codex or OpenCode through six gated phases; it never asks for its own API key.

```bash
# 1. Install (Python 3.10+). Not on PyPI yet, so install from Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"

# 2. In your project, copy .meta-skills/ from this repository, then:
poseidon config init
poseidon doctor
poseidon run -i

# 3. See a gate reject a spec in seconds — offline, no config, no API key
poseidon demo
```

No Python? Download a standalone binary from [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

**Full setup, credentials and executor choices:** [Quickstart guide](docs/quickstart.md) · [Installation](docs/installation.md)

---

## Why Poseidon?

AI coding agents are fast at producing code and weak at proving it is correct. Poseidon turns the session into a controlled pipeline:

| The usual failure | What Poseidon does |
|:---|:---|
| Context drifts as the chat grows | **3-layer memory**: immutable cold memory on disk, fresh hot memory per run, context and graph data injected only where needed |
| The agent says "done" and you have to trust it | **Evidence, not self-reports**: verdicts are parsed from audit frontmatter; free text is ignored |
| Tests get deleted to make the build green | **Hard gates**: Phase 2 refuses to start until the spec is `audited` or `approved` |
| Nothing survives the session | **Atomic artifacts + JSONL logs**: every phase writes a file you can diff, review and resume |
| You are locked into one vendor | **Bring your own executor**: Claude Code, Codex, OpenCode, or 100+ models through LiteLLM |
| You need to stay in command | **Human-in-the-loop gates**: the gatekeeper blocks unapproved work; artifacts and verdicts keep every decision inspectable |

> **Poseidon doesn't replace the Navigator — it makes the Navigator's intent executable and verifiable.**

**Who is this for?**
- Engineers using Claude Code, Codex or OpenCode on code that needs a review trail.
- Teams that want TDD enforced by the tool, not by discipline.
- Anyone who has to explain, weeks later, why an AI change was accepted.

## Features

### Six phases, one hard gate

<img src="docs/assets/diagrams/phase-gate.svg" alt="Poseidon's six phases: Phase 2 stays blocked until the spec is audited or approved" width="100%">

`0 Context` → `1a Spec` → `1b Goldfish Audit` → `2 Strict TDD` → `3 ODD Vertical Slice` → `4 Drift Control`. Phase 2 refuses to start until the spec is `audited` or `approved`, and verdicts come from audit frontmatter — never free text. [Architecture →](docs/architecture.md)

**More details in the guides:** [three-layer memory](docs/architecture.md#memory-model) that runs the Goldfish audit with zero prior history · [five interchangeable executors](docs/executors.md) on the subscriptions you already pay for · opt-in [JSONL/OTLP observability](docs/observability.md) with audit-only policies and alerts · the [Textual TUI](docs/usage.md#textual-tui) for the same gates.

---

## Documentation

| Document | What it covers |
|---|---|
| [Quickstart](docs/quickstart.md) | First run, demo, gate checks and API credentials |
| [Installation](docs/installation.md) | Requirements, source install, credentials and standalone binaries |
| [Usage](docs/usage.md) | CLI commands, smart defaults, wizard, TUI and resume |
| [Executors](docs/executors.md) | Claude Code, Codex, OpenCode, LiteLLM, Herdr roles and troubleshooting |
| [Observability](docs/observability.md) | JSONL logs, OTLP traces/metrics, policies and terminal notifications |
| [Workspace mirror](docs/workspace.md) | Optional ICM / Obsidian export |
| [Architecture](docs/architecture.md) | Phases, memory model, artifacts and state machine |
| [Keel Nav Protocol](https://github.com/MrErov/keel-nav) | Methodology and phase templates behind Poseidon |
| [Known limitations](docs/known-limitations.md) | Current boundaries and non-goals |

---

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests, lint and the Keel Nav workflow.

```bash
uv pip install -e ".[dev]"
uv run pytest
uv run ruff check .
```

This repository ships a working `.meta-skills/` directory, so a fresh clone can run every phase without copying templates from Keel Nav.

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the full history. Latest release: **v4.7.0** — OpenCode provisioning and authenticated Graphify.

---

## Support

- [Contributing](CONTRIBUTING.md) — development setup, the ground rules, and how to map a change onto a Keel Nav phase.
- [Security policy](SECURITY.md) — supported versions, private vulnerability reporting, and the local attack surface.
- [Issues](https://github.com/MrErov/poseidon-agent/issues) — bugs and feature requests, with a form for each.

**If Poseidon saves you a bad merge, [star the repository](https://github.com/MrErov/poseidon-agent/stargazers).** Stars help other engineers find it.

---

## License

MIT License. See [LICENSE](LICENSE).
