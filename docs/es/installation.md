# Instalación

[English](../installation.md) · [Español](installation.md) · [Português](../pt/installation.md)

## Requisitos

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recomendado) o `pip`
- Una suscripción de codificación con IA con un CLI instalado: [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://github.com/openai/codex) u [OpenCode](https://opencode.ai)
- O, si prefiere pay-per-token: una clave API para LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

## Instale desde fuente

```bash
uv venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv/Scripts/Activate.ps1
uv pip install -e .
```

## Credenciales

**Los ejecutores de suscripción no necesitan clave.** Poseidon hace shell out a `claude`, `codex` u `opencode`, y cada CLI usa el login y plan que ya tiene.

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
