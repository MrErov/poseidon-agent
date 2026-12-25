<p align="center">
  <img src="readme/assets/hero.svg" width="100%" alt="Poseidon Agent: put Claude Code, Codex, OpenCode or Antigravity through six phases; TDD stays blocked until an independent audit accepts the spec. Alpha v4.8.0, Python 3.10+, MIT.">
</p>

<p align="center">
  <strong>English</strong> ·
  <a href="./README.es.md">Español</a> ·
  <a href="./README.pt.md">Português</a>
</p>

<p align="center">
  <a href="https://pypi.org/project/poseidon-agent/">
    <img alt="PyPI version" src="https://img.shields.io/pypi/v/poseidon-agent" />
  </a>
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest">
    <img alt="Latest release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver" />
  </a>
  <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml">
    <img alt="CI status" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main&label=CI" />
  </a>
  <a href="LICENSE">
    <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-green.svg" />
  </a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg" />
  <a href="https://poseidon-agent.apposters.com/">
    <img alt="Website" src="https://img.shields.io/badge/website-poseidon--agent.apposters.com-4cc9f0" />
  </a>
</p>

**Status: Alpha (v4.8.0), under active development.** Poseidon Agent is an early-stage, self-hosted CLI for developers using Claude Code, Codex, OpenCode, or Antigravity. It runs those agents through six fixed phases, saves reviewable artifacts, and **blocks the TDD phase before it can call a model until the spec passes a blind audit**. Use it when you want a review trail for agent-written code; it is not a hosted service, a sandbox, or a replacement for your coding agent.

## See the gate work

<p align="center">
  <img src="docs/assets/demo.gif" alt="Terminal recording of poseidon demo: a draft spec is written, the blind audit rejects it, two gates block Phase 2, and 0 lines of code are written." width="100%">
</p>

`poseidon demo` runs the real phase runner, state machine, verdict parser, and gates against a throwaway project with a stubbed model. It needs no config, no network, and no API key.

```text
$ poseidon demo
...
1 spec written
1 audit rejected
2 gates blocked
0 lines of code written
```

[Static SVG version](docs/assets/demo.svg) of the recording.

## When NOT to use Poseidon

- **Quick single-file edits:** use Claude Code, Codex, OpenCode, or Antigravity directly — Poseidon's phase overhead will slow you down.
- **Throwaway prototypes:** if you will not review or maintain the result, a blind audit gate adds friction without value.
- **Teams without human spec review:** Poseidon assumes a Navigator reviews findings and approves specs before implementation.
- **OS-level execution sandboxing:** Poseidon isolates prompt context and checks write scope post-hoc; it is not a container or OS sandbox.

## Quickstart

Requires **Python 3.10+** and either a local coding CLI (Claude Code, Codex, OpenCode, or Antigravity) or LiteLLM provider credentials. Install from PyPI with `uv` or download a standalone binary from [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

```bash
# 1. Install from PyPI with [api] if you use the default generated `api` config
uv tool install "poseidon-agent[api]"
# Using only a local CLI (Claude Code, Codex, OpenCode, Antigravity)? No extra needed:
# uv tool install poseidon-agent

# 2. Try the gate offline: no config, no network, no API key
poseidon demo

# 3. In your project: preview, then write the repo-local setup
cd path/to/your-project
poseidon provision plan
poseidon provision apply --apply
poseidon doctor
```

`poseidon provision apply --apply` writes `config.yaml`, `opencode.json`, and `.meta-skills/` into the current project. The generated `config.yaml` uses the `api` executor, which is why step 1 installs the `api` extra. For minimal non-interactive onboarding with a local CLI (no `.meta-skills/` copy and no `herdr` block — Poseidon falls back to its bundled canonical skills automatically), install without `[api]` and run `poseidon config init --minimal --executor claude-code` (or `codex`, `opencode`, `antigravity`, `api`), which creates `config.yaml` and `specs/`; you can also run `poseidon config init` interactively or pass `--executor` to a single run. Preview first with `poseidon provision plan`, or omit `--apply` for a dry run. `poseidon doctor` checks the prerequisites of the configured executor. Continue with the [Quickstart guide](docs/quickstart.md) and [Installation](docs/installation.md).

**Credentials:** Local executors (`claude-code`, `codex`, `opencode`, `antigravity`) use the CLI's existing login or provider configuration, so Poseidon does not ask for its own key on that path. `antigravity` shells out to `agy` (resolved from `PATH`, `~/.gemini/bin/agy(.exe)`, or `POSEIDON_ANTIGRAVITY_BIN`) and uses your Google AI Pro subscription. The `api` executor calls LiteLLM providers instead, so it needs the optional `api` extra and a provider key in `.env` (for example `NVIDIA_NIM_API_KEY`); pass `--model` to override the configured route. See [Executors](docs/executors.md).

No Python? Standalone Windows, Linux, and macOS binaries are available on [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

## Where it fits

- **Direct coding CLIs** are faster for one-off edits. Poseidon adds fixed phases, saved artifacts, and a hard audit gate when you need a review trail.
- **Agent orchestrators and LLM frameworks** are for running or building multi-agent systems. Poseidon is a local CLI around existing coding agents, not a hosted runtime or an SDK.
- **SDD/TDD methods** give you a process. Poseidon ships phase templates and turns verdicts and gates into deterministic checks, while leaving 11 documented methodology gaps to the skill text and to your judgment.

## Features

### Six phases, one hard gate

<p align="center">
  <img src="docs/assets/diagrams/phase-gate.svg" alt="Poseidon's six phases: 0 Context, 1a Spec, 1b Goldfish Audit, 2 Strict TDD, 3 ODD Vertical Slice and 4 Drift Control. A highlighted gate blocks Phase 2 until the spec is audited or approved." width="100%">
</p>

Poseidon implements the [Keel Nav](https://github.com/MrErov/keel-nav) protocol: `.meta-skills/` holds the phase prompts, and you are the **Navigator** who approves specs and observations.

`0 Context` maps the repo · `1a Spec` writes a bounded spec · `1b Goldfish Audit` is a blind spec review with no prior chat history · `2 Strict TDD` runs red-green-refactor · `3 ODD Vertical Slice` means Observation-Driven Development: the agent wires one end-to-end slice and you run it before approving · `4 Drift Control` compares the result with the spec.

Before Phase 2 sends any prompt to a model, the state machine requires spec status `audited` or `approved` (or `implemented` when re-entering Phase 2 after it has already run). Only YAML frontmatter sets the verdict; free-form text saying "approved" is ignored. The gate is deterministic; model output is not.

**What the engine enforces**

- **Frontmatter verdicts and atomic artifacts.** Specs plus audit, TDD, observation, and drift reports are written under `specs/` atomically. Verdicts are parsed from YAML frontmatter, not stdout. Phase 0 does not create a `specs/` artifact.
- **Opt-in write-scope and TDD evidence checks.** `scope_gate` (`off|observe|enforce`, default `off`) snapshots the workspace around a phase and can block out-of-scope changes; `evidence_mode` (`off|warn|enforce`, default `off`) can run a declared test command and record verifiable TDD evidence. Both are opt-in and leave existing configs unchanged.
- **Fresh prompt memory & deterministic pre-turn bootstrapping.** Each run builds a new message list, and the blind audit runs with no prior chat history. When `--context` is omitted, Phase 1b pre-loads `audit_round` and referenced context docs, and Phase 4 pre-loads `drift_round`, the audit report, and a bounded `write_scope` inventory. This is context isolation, not an operating-system sandbox.
- **Six executor backends with different prerequisites.** `claude-code` uses the local `claude` CLI; `codex` uses `codex`; `opencode` uses `opencode`; `antigravity` uses `agy` with `stream-json`, `--disable-slash-commands`, and your Google AI Pro subscription; `api` calls LiteLLM and needs the optional `api` extra plus provider credentials; `herdr` runs agents in persistent Herdr terminals and requires `hc`. Local CLI timeouts are configurable via `cli_timeout_seconds` / per-role `timeout_seconds`, and valid newly written artifacts are adopted fail-closed on timeout (`artifact_adopted_after_timeout`). See [Executors](docs/executors.md).
- **Opt-in observability and policies.** JSONL logs, raw scrubbed CLI traces (`POSEIDON_TRACE=1`), OTLP traces/metrics, and terminal alerts are optional. Policies default to `policy_mode: observe` (advisory); `policy_mode: enforce` can block matching deny rules. Export is best-effort and never changes a phase result.
- **Same engine in the terminal.** `poseidon tui` opens the Textual interface, and an optional workspace mirror can export artifacts to ICM or Obsidian.

For a deeper tour, see the [architecture guide](docs/architecture.md), [observability guide](docs/observability.md), and [workspace mirror guide](docs/workspace.md).

## Limits and safety

**Known methodology limits.** The bundled TDD, vertical-slice, and drift skills have [11 documented gaps](docs/known-limitations.md) (English) that the engine does not enforce:

- **TDD:** the test framework is not prescribed, there is no numeric coverage threshold, and cross-context tests belong to Phase 3.
- **Vertical slice:** UI test tooling and database migration conventions follow the repo, and the observation checklist is chat text rather than a saved template.
- **Drift:** it finds unjustified files but not unused functions, has no complexity threshold, dependency audit, or automatic override retirement, and runs per spec without cross-context re-audit.

**Security and support.** Alpha software: security fixes cover `4.8.x`, and only the latest tagged release receives them. Report vulnerabilities privately through [GitHub security advisories](https://github.com/MrErov/poseidon-agent/security/advisories/new); do not open a public issue. The policy targets an acknowledgement within 72 hours. Memory isolation is **not** a sandbox: a local CLI can still write files, so run phases over code you have already committed and keep `.env` out of git. Full policy: [SECURITY.md](SECURITY.md).

## Documentation

- [Website](https://poseidon-agent.apposters.com/) — project overview, FAQ and quickstart
- [Quickstart](docs/quickstart.md) — first run, demo, gate checks, credentials
- [Installation](docs/installation.md) — requirements, source install, standalone binaries
- [Usage](docs/usage.md) — CLI commands, wizard, TUI, resume
- [Executors](docs/executors.md) — six backends, Herdr, troubleshooting
- [Observability](docs/observability.md) — JSONL logs, OTLP, policies, alerts
- [Workspace mirror](docs/workspace.md) — optional ICM / Obsidian export
- [Architecture](docs/architecture.md) — phases, memory model, artifacts, state machine
- [Keel Nav protocol](https://github.com/MrErov/keel-nav) — methodology behind the templates
- [Changelog](CHANGELOG.md) — release history

## Contributing

Contributions follow the protocol the tool enforces: specs before code, a failing test first, and a clean lint run. Setup, checks, and contribution rules are in [CONTRIBUTING.md](CONTRIBUTING.md). Use [Issues](https://github.com/MrErov/poseidon-agent/issues) for bugs and feature requests, and follow [SECURITY.md](SECURITY.md) for vulnerabilities instead of opening a public issue.

## License

MIT. See [LICENSE](LICENSE).
