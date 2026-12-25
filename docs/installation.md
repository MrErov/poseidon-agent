# Installation

[English](installation.md) · [Español](es/installation.md) · [Português](pt/installation.md)

## Requirements

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recommended) or `pip`
- An AI coding subscription with one CLI installed: [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://github.com/openai/codex), [OpenCode](https://opencode.ai) or Antigravity CLI (`agy`)
- Or, if you prefer pay-per-token: an API key for LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

## Install from PyPI

```bash
# Default generated config (`executor: api`, LiteLLM providers)
uv tool install "poseidon-agent[api]"

# Local CLI only (Claude Code, Codex, OpenCode, or Antigravity via `poseidon config init --minimal --executor <cli>`)
uv tool install poseidon-agent
```

## Install from source

```bash
uv venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv/Scripts/Activate.ps1
uv pip install -e .
```

## Credentials

**Subscription executors need no key.** Poseidon shells out to `claude`, `codex`, `opencode` or `agy`, and each CLI uses the login and plan you already have. `agy` is resolved from an explicit mapping, `POSEIDON_ANTIGRAVITY_BIN`, `PATH`, or `~/.gemini/bin/agy` (`agy.exe` on Windows).

Only the API executor needs a key. Create a `.env` file with your provider credential (Graphify is optional):

```dotenv
NVIDIA_NIM_API_KEY=...
# GRAPHIFY_MCP_URL=https://api.graphify.com/mcp
```

## Standalone binary

If you don't want to use Python, download the executable from the [releases page](https://github.com/MrErov/poseidon-agent/releases/latest):

- `poseidon.exe` — Windows (an Inno Setup installer, `poseidon-agent-setup.exe`, is also published)
- `poseidon-linux-amd64` — Linux
- `poseidon-macos-arm64` — macOS

Or build it locally with PyInstaller:

```powershell
# Windows
./scripts/build_binary.ps1
```

```bash
# Linux / macOS
./scripts/build_binary.sh
```

The one-file executables are written to `dist/`.
