# Quickstart

[English](quickstart.md) · [Español](es/quickstart.md) · [Português](pt/quickstart.md)

**Use the AI plan you already have.** Poseidon drives Claude Code, Codex or OpenCode through six gated phases; it never asks for its own API key.

```bash
# 1. Install (Python 3.10+). Not on PyPI yet, so install from Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"
# No Python? Download a standalone binary from Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Add the phase templates to your project
#    Copy .meta-skills/ from this repository into your project root.

# 3. Choose how phases run
poseidon config init
#   Claude Code → your Claude subscription
#   Codex       → your ChatGPT subscription
#   OpenCode    → your configured provider
#   API key     → LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

# 4. Verify and run
poseidon doctor
poseidon run -i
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
poseidon run --phase 1a --executor claude-code   # or codex / opencode
```

**Prefer an API key?** Pick **"API key via LiteLLM"** in the wizard, then set a provider key in `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` shows routing; `poseidon models check` validates OpenCode model IDs against the local `opencode models` catalog. The API path supports 100+ providers through LiteLLM.

> The `.meta-skills/` directory holds the phase templates Poseidon resolves against your project. They are defined by [Keel Nav](https://github.com/MrErov/keel-nav), and **this repository ships a complete copy**, so a fresh clone can run `poseidon status` and see all six phases as `ready`.
