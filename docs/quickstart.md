# Quickstart

[English](quickstart.md) · [Español](es/quickstart.md) · [Português](pt/quickstart.md)

**Use the AI plan you already have.** Poseidon drives Claude Code, Codex, OpenCode or Antigravity through six gated phases; it never asks for its own API key.

```bash
# 1. Install from PyPI (Python 3.10+)
#    Local CLI only (Claude Code, Codex, OpenCode, Antigravity):
uv tool install poseidon-agent
#    Using the default `api` executor (LiteLLM):
#    uv tool install "poseidon-agent[api]"
# No Python? Download a standalone binary from Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Initialize minimal config.yaml (no herdr block) + specs/
#    No local .meta-skills/ copy required: Poseidon falls back to bundled skills.
poseidon config init --minimal --executor claude-code
#    Or run the interactive wizard (`poseidon config init`) for codex / opencode / antigravity / api.

# 3. Verify and run
poseidon doctor
poseidon run --phase 1a
# Artifacts land in specs/.
```

**See a gate reject a spec in seconds** — offline, no config, no API key:

```bash
poseidon demo
```

**See it working first?** Clone and inspect the six phases without config or API key:

```bash
git clone --depth 1 https://github.com/MrErov/poseidon-agent
cd poseidon-agent
uv sync
uv run poseidon status
```

**One-off run** with any local CLI:

```bash
poseidon run --phase 1a --executor claude-code   # or codex / opencode / antigravity
```

**Prefer an API key?** Pick **"API key via LiteLLM"** in the wizard, then set a provider key in `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` shows routing; `poseidon models check` validates OpenCode model IDs against the local `opencode models` catalog. `antigravity` uses `agy` from PATH or `~/.gemini/bin/agy(.exe)` (override with `POSEIDON_ANTIGRAVITY_BIN`) and accepts `--model` or a role `model` for Antigravity model IDs. The API path supports 100+ providers through LiteLLM.

> Poseidon ships bundled canonical phase templates from [Keel Nav](https://github.com/MrErov/keel-nav), so projects work immediately without copying `.meta-skills/`. Add a repo-local `.meta-skills/` directory (or run `poseidon provision apply --apply`) only when you want per-file local overrides.
