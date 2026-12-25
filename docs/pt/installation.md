# Instalação

[English](../installation.md) · [Español](../es/installation.md) · [Português](installation.md)

## Requisitos

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recomendado) ou `pip`
- Uma assinatura de codificação com IA com um CLI instalado: [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://github.com/openai/codex), [OpenCode](https://opencode.ai) ou Antigravity CLI (`agy`)
- Ou, se preferir pay-per-token: uma chave API para LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

## Instale do PyPI

```bash
# Configuração padrão gerada (`executor: api`, provedores LiteLLM)
uv tool install "poseidon-agent[api]"

# Apenas CLI local (Claude Code, Codex, OpenCode ou Antigravity via `poseidon config init --minimal --executor <cli>`)
uv tool install poseidon-agent
```

## Instale do fonte

```bash
uv venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv/Scripts/Activate.ps1
uv pip install -e .
```

## Credenciais

**Executores de assinatura não precisam de chave.** Poseidon faz shell out para `claude`, `codex`, `opencode` ou `agy`, e cada CLI usa o login e plano que você já tem. `agy` é resolvido de um mapping explícito, `POSEIDON_ANTIGRAVITY_BIN`, `PATH` ou `~/.gemini/bin/agy` (`agy.exe` no Windows).

Apenas o executor API precisa de chave. Crie um arquivo `.env` com sua credencial de provedor (Graphify é opcional):

```dotenv
NVIDIA_NIM_API_KEY=...
# GRAPHIFY_MCP_URL=https://api.graphify.com/mcp
```

## Binário standalone

Se você não quiser usar Python, baixe o executável da [página de releases](https://github.com/MrErov/poseidon-agent/releases/latest):

- `poseidon.exe` — Windows (um instalador Inno Setup, `poseidon-agent-setup.exe`, também é publicado)
- `poseidon-linux-amd64` — Linux
- `poseidon-macos-arm64` — macOS

Ou compile localmente com PyInstaller:

```powershell
# Windows
./scripts/build_binary.ps1
```

```bash
# Linux / macOS
./scripts/build_binary.sh
```

Os executáveis de arquivo único são escritos em `dist/`.
