<a id="top"></a>

<div align="center">

<img src="docs/assets/logo.png" width="180" alt="Poseidon Agent — Poseidon holding a golden lantern and trident over dark seas" />

<h1>Poseidon Agent</h1>

<p><strong>The deterministic phase-governance CLI for the coding agent you already use.</strong></p>

<p>
  <a href="https://pypi.org/project/poseidon-agent/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/poseidon-agent?style=for-the-badge&labelColor=061321&color=E0B354" /></a>
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver&style=for-the-badge&labelColor=061321&color=E0B354" /></a>
  <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml"><img alt="CI status" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main&label=CI&style=for-the-badge&labelColor=061321&color=4CC9F0" /></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-2E6E92?style=for-the-badge&labelColor=061321" />
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-2E6E92?style=for-the-badge&labelColor=061321" /></a>
</p>

<p>
  <a href="https://poseidon-agent.apposters.com/"><strong>Website</strong></a> &bull;
  <a href="docs/quickstart.md"><strong>Quickstart</strong></a> &bull;
  <a href="docs/usage.md"><strong>Docs</strong></a> &bull;
  <a href="docs/harness-contract.md"><strong>Harness Contract</strong></a> &bull;
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest"><strong>Releases</strong></a>
</p>

<p>
  <strong>English</strong> ·
  <a href="./README.es.md">Español</a> ·
  <a href="./README.pt.md">Português</a>
</p>

<br/>

<p>
  Your coding agent writes code before anyone audits the spec — and leaves no verifiable trail of what passed.<br/>
  <strong>Poseidon runs Claude Code, Codex, OpenCode, or Antigravity through six fixed phases and blocks TDD before it can call a model until a blind audit accepts the spec.</strong>
</p>

<p>
  <sub><strong>Status: Alpha (v4.8.0)</strong>, under active development · Self-hosted local CLI, not a hosted service, an OS sandbox, or a replacement for your coding agent.</sub>
</p>

<br/>

<p>
  <strong>Claude Code</strong> &nbsp;·&nbsp;
  <strong>Codex</strong> &nbsp;·&nbsp;
  <strong>OpenCode</strong> &nbsp;·&nbsp;
  <strong>Antigravity</strong> &nbsp;·&nbsp;
  <strong>LiteLLM (API)</strong> &nbsp;·&nbsp;
  <strong>Herdr</strong>
</p>

<sub>Works with your existing CLI login · Plus read-only <code>poseidon mcp serve</code> &amp; offline <code>poseidon ci check</code> on <code>main</code> · <a href="docs/executors.md">compare executors →</a></sub>

</div>

<br/>

## See the gate work

<div align="center">
  <img src="docs/assets/demo.gif" alt="Terminal recording of poseidon demo: a draft spec is written, the blind audit rejects it, two gates block Phase 2, and 0 lines of code are written." width="100%" />
  <p><sub><code>poseidon demo</code> runs the real phase runner, state machine, verdict parser, and gates offline with a stubbed model — no config, no network, no API key · <a href="docs/assets/demo.svg">Static SVG version</a></sub></p>
</div>

```text
$ poseidon demo
...
1 spec written
1 audit rejected
2 gates blocked
0 lines of code written
```

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## When NOT to use Poseidon

- **Quick single-file edits:** use Claude Code, Codex, OpenCode, or Antigravity directly — Poseidon's phase overhead will slow you down.
- **Throwaway prototypes:** if you will not review or maintain the result, a blind audit gate adds friction without value.
- **Teams without human spec review:** Poseidon assumes a Navigator reviews findings and approves specs before implementation.
- **OS-level execution sandboxing:** Poseidon isolates prompt context and checks write scope post-hoc; it is not a container or OS sandbox.

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Quickstart

Requires **Python 3.10+** and either a local coding CLI (Claude Code, Codex, OpenCode, or Antigravity) or LiteLLM provider credentials. Install from PyPI with `uv` or grab a standalone binary from [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

```bash
# 1. Install (local CLI only — no extra needed)
uv tool install poseidon-agent
# Or include [api] if you use the LiteLLM `api` executor / default `provision` setup:
uv tool install "poseidon-agent[api]"

# 2. Try the gate offline: no config, no network, no API key
poseidon demo

# 3a. Minimal setup for a local CLI (writes config.yaml + specs/; add --strict for enforce gates or --global for ~/.poseidon/config.yaml)
cd path/to/your-project
poseidon config init --minimal --executor claude-code --strict   # or codex, opencode, antigravity, api
poseidon doctor

# 3b. Or full repo-local OpenCode / `api` setup (writes config.yaml, opencode.json, .meta-skills/)
poseidon provision plan
poseidon provision apply --apply
```

Omit `--apply` on `provision apply` for a dry run, run `poseidon config init` without `--minimal` for the interactive wizard, or override the backend per run with `--executor`. `poseidon doctor` checks prerequisites for the configured executor. Continue with the [Quickstart guide](docs/quickstart.md) and [Installation](docs/installation.md).

**Credentials:** Local executors (`claude-code`, `codex`, `opencode`, `antigravity`) reuse the CLI's own login — Poseidon asks for no separate key (`antigravity` invokes `agy` from `PATH`, `~/.gemini/bin/agy(.exe)`, or `POSEIDON_ANTIGRAVITY_BIN` with your Google AI Pro subscription). The `api` executor uses LiteLLM (`[api]` extra) plus a provider key in `.env` (for example `NVIDIA_NIM_API_KEY`); pass `--model` to override routing. See [Executors](docs/executors.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Where it fits

| Approach | Best for | What Poseidon adds |
| :--- | :--- | :--- |
| **Direct coding CLIs** | Fast one-off edits and exploration | Fixed phases, saved artifacts, and a hard blind-audit gate when you need a review trail |
| **Agent orchestrators & LLM frameworks** | Building or hosting multi-agent runtimes | A local governance CLI wrapped around existing coding agents — not a hosted runtime or SDK |
| **SDD / TDD methodologies** | Defining a team workflow on paper | Bundled phase templates plus deterministic frontmatter verdict parsing and gate checks, leaving [10 open methodology gaps](docs/known-limitations.md) (out of 11 documented) to the skill text and your judgment |

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Features

### Six phases, one hard gate

<div align="center">
  <img src="docs/assets/diagrams/phase-gate.svg" alt="Poseidon's six phases: 0 Context, 1a Spec, 1b Goldfish Audit, 2 Strict TDD, 3 ODD Vertical Slice and 4 Drift Control. A highlighted gate blocks Phase 2 until the spec is audited or approved." width="100%" />
</div>

Poseidon implements the [Keel Nav](https://github.com/MrErov/keel-nav) protocol: `.meta-skills/` holds the phase prompts, and you are the **Navigator** who approves specs and observations.

| Phase | Purpose | Gate / Artifact |
| :--- | :--- | :--- |
| **`0` Context** | Maps bounded contexts and repo conventions | Context docs under `docs/context/` (no `specs/` artifact) |
| **`1a` Spec** | Writes a bounded spec with `write_scope` and test seed | Atomic `specs/<US>.spec.md` (`status: draft`) |
| **`1b` Goldfish Audit** | Blind spec review with zero prior chat history | `specs/<US>.audit.<N>.md` — **must pass before Phase 2** |
| **`2` Strict TDD** | Red-green-refactor inside `write_scope` | Blocked by state machine until `audited` / `approved` (or `implemented` on re-entry) |
| **`3` ODD Vertical Slice** | Wires one end-to-end slice for human observation | Navigator observes real behavior before approval |
| **`4` Drift Control** | Compares final code & tests against the spec | `specs/<US>.drift.<N>.md` → `status: certified` |

Only YAML frontmatter sets a verdict; free-form text saying `"approved"` is ignored. **The gate is deterministic; model output is not.**

---

### What the engine enforces

- **Frontmatter verdicts and atomic artifacts.** Specs plus audit, TDD, observation, and drift reports are written under `specs/` atomically. Verdicts are parsed from YAML frontmatter, not stdout.
- **Opt-in write-scope and TDD evidence checks (or `--strict` from day one).** `scope_gate` (`off|observe|enforce`, default `off`) snapshots the workspace around a phase and can block out-of-scope changes; `evidence_mode` (`off|warn|enforce`, default `off`) runs a declared test command and records verifiable TDD evidence. Pass `--strict` to `poseidon config init` to enable both in `enforce` mode from day one; `poseidon run --phase 2 --verify-only` always enforces `evidence_mode` without spawning a second LLM.
- **Fresh prompt memory & deterministic pre-turn bootstrapping.** Each run builds a new message list, and the blind audit runs with no prior chat history. When `--context` is omitted, Phase 1b pre-loads `audit_round` and referenced context docs, and Phase 4 pre-loads `drift_round`, the audit report, and a bounded `write_scope` inventory. This is context isolation, not an operating-system sandbox.
- **Six executor backends and timeout recovery.** Supports `claude-code` (`claude`), `codex`, `opencode`, `antigravity` (`agy` with `stream-json` and `--disable-slash-commands`), `api` (LiteLLM), and `herdr` (`hc`). Local CLI timeouts are configurable via `cli_timeout_seconds` / per-role `timeout_seconds`, and valid newly written artifacts are adopted fail-closed on timeout (`artifact_adopted_after_timeout`). See [Executors](docs/executors.md).
- **Opt-in observability and policies.** JSONL logs, scrubbed CLI traces (`POSEIDON_TRACE=1`), OTLP traces/metrics, and terminal alerts are optional. Policies default to `policy_mode: observe` (advisory); `policy_mode: enforce` blocks matching deny rules. Export is best-effort and never alters a phase result.
- **External harnesses, fast zero-LLM gates, read-only MCP, and CI gates *(on `main`, post-`v4.8.0`)*.** Schema-v1 JSON CLI contracts (`poseidon status --json`, `poseidon audit --json`, `poseidon run --json`), offline `poseidon audit --preflight` probe (0 LLM, 0 audit rounds), zero-LLM `poseidon run --phase 2 --verify-only` gate (runs `test_command` and transitions `status: implemented` in-session without a nested LLM), automatic `next_action: "run:4"` Phase 3 skip when an `implemented` spec omits Section 6, offline human gates (`poseidon approve`, `poseidon observe`), bundled driver skill (`poseidon skill print`), zero-dependency read-only MCP stdio server (`poseidon mcp serve`), and offline PR/CI gate (`poseidon ci check --json`). See the [Harness contract](docs/harness-contract.md).
- **Same engine in the terminal.** `poseidon tui` opens the Textual interface, and an optional workspace mirror exports artifacts to ICM or Obsidian.

For a deeper tour, see the [architecture guide](docs/architecture.md), [observability guide](docs/observability.md), and [workspace mirror guide](docs/workspace.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Limits and safety

**Known methodology limits.** The bundled TDD, vertical-slice, and drift skills track [11 documented gaps](docs/known-limitations.md) (English; 10 open, Gap #6 resolved on `main`) that the engine leaves to repo conventions or Navigator review:

- **TDD:** the test framework is not prescribed, there is no numeric coverage threshold, and cross-context tests belong to Phase 3.
- **Vertical slice:** UI test tooling and database migration conventions follow the repo (observation reports can now be persisted offline via `poseidon observe` and `templates/observation-report.template.md` on `main`).
- **Drift:** it finds unjustified files but not unused functions, has no complexity threshold, dependency audit, or automatic override retirement, and runs per spec without cross-context re-audit.

**Security and support.** Alpha software: security fixes cover `4.8.x`, and only the latest tagged release receives them. Report vulnerabilities privately through [GitHub security advisories](https://github.com/MrErov/poseidon-agent/security/advisories/new); do not open a public issue. The policy targets an acknowledgement within 72 hours. Memory isolation is **not** a sandbox: a local CLI can still write files, so run phases over code you have already committed and keep `.env` out of git. Full policy: [SECURITY.md](SECURITY.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Documentation

| Guide | Covers |
| :--- | :--- |
| [Website](https://poseidon-agent.apposters.com/) | Project overview, FAQ, and quickstart |
| [Quickstart](docs/quickstart.md) | First run, demo, gate checks, credentials |
| [Installation](docs/installation.md) | Requirements, source install, standalone binaries |
| [Usage](docs/usage.md) | CLI commands, wizard, TUI, resume |
| [Harness contract](docs/harness-contract.md) | JSON v1 envelopes, driver skill, MCP stdio server, CI gate |
| [Executors](docs/executors.md) | Six backends, Herdr, troubleshooting |
| [Observability](docs/observability.md) | JSONL logs, OTLP, policies, alerts |
| [Workspace mirror](docs/workspace.md) | Optional ICM / Obsidian export |
| [Architecture](docs/architecture.md) | Phases, memory model, artifacts, state machine |
| [Keel Nav protocol](https://github.com/MrErov/keel-nav) | Methodology behind the templates |
| [Idea Gatekeeper](https://github.com/MrErov/idea-gatekeeper) | Optional independent pre-spec Markdown skill to validate an idea before Phase 0/1a (not coupled to Poseidon runtime) |
| [Changelog](CHANGELOG.md) | Release history |

<div align="right"><sub><a href="#top">Back to top ↑</a></sub></div>

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Governed with Poseidon

Using Poseidon Agent in your repository? Add the badge to your README so others can see your specs pass blind audit and drift control:

<div align="center">

<a href="https://github.com/MrErov/poseidon-agent">
  <img src="https://img.shields.io/badge/governed%20with-Poseidon%20Agent-E0B354?style=for-the-badge&labelColor=061321" alt="Governed with Poseidon Agent" />
</a>

</div>

```markdown
[![Governed with Poseidon](https://img.shields.io/badge/governed%20with-Poseidon%20Agent-E0B354?style=for-the-badge&labelColor=061321)](https://github.com/MrErov/poseidon-agent)
```

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Contributing

Contributions follow the protocol the tool enforces: specs before code, a failing test first, and a clean lint run. Setup, checks, and contribution rules are in [CONTRIBUTING.md](CONTRIBUTING.md). Use [Issues](https://github.com/MrErov/poseidon-agent/issues) for bugs and feature requests, and follow [SECURITY.md](SECURITY.md) for vulnerabilities instead of opening a public issue.

## License

MIT. See [LICENSE](LICENSE).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

<div align="center">

<img src="docs/assets/logo.png" width="64" alt="Poseidon Agent" />

<h3>Poseidon Agent is built and certified with Poseidon Agent</h3>

<p>Browse <a href="specs/"><code>specs/</code></a> to inspect 54 real certified specs with blind Goldfish audits, observation records, and drift reports committed in this repository.</p>

<sub>If Poseidon saved you from shipping an unaudited spec, a ⭐ helps other developers find it.</sub>

</div>
