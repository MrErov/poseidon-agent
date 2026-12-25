# Instalación

[English](../installation.md) · [Español](installation.md) · [Português](../pt/installation.md)

## Requisitos

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recomendado) o `pip`
- Una suscripción de codificación con IA con un CLI instalado: [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://github.com/openai/codex), [OpenCode](https://opencode.ai) o Antigravity CLI (`agy`)
- O, si prefiere pay-per-token: una clave API para LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

## Instale desde PyPI

```bash
# Configuración por defecto (`executor: api`, proveedores LiteLLM)
uv tool install "poseidon-agent[api]"

# Solo CLI local (Claude Code, Codex, OpenCode o Antigravity vía `poseidon config init --minimal --executor <cli>`)
uv tool install poseidon-agent
```

## Instale desde fuente

```bash
uv venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv/Scripts/Activate.ps1
uv pip install -e .
```

## Credenciales

**Los ejecutores de suscripción no necesitan clave.** Poseidon hace shell out a `claude`, `codex`, `opencode` o `agy`, y cada CLI usa el login y plan que ya tiene. `agy` se resuelve desde un mapping explícito, `POSEIDON_ANTIGRAVITY_BIN`, `PATH` o `~/.gemini/bin/agy` (`agy.exe` en Windows).

Solo el executor API necesita clave. Cree un archivo `.env` con su credencial de proveedor (Graphify es opcional):

```dotenv
NVIDIA_NIM_API_KEY=...
# GRAPHIFY_MCP_URL=https://api.graphify.com/mcp
```

## Binario standalone

Si no quiere usar Python, descargue el ejecutable de la [página de releases](https://github.com/MrErov/poseidon-agent/releases/latest):

- `poseidon.exe` — Windows (un instalador Inno Setup, `poseidon-agent-setup.exe`, también se publica)
- `poseidon-linux-amd64` — Linux
- `poseidon-macos-arm64` — macOS

O compile localmente con PyInstaller:

```powershell
# Windows
./scripts/build_binary.ps1
```

```bash
# Linux / macOS
./scripts/build_binary.sh
```

Los ejecutables de archivo único se escriben en `dist/`.
