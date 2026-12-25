# Inicio Rápido

[English](../quickstart.md) · [Español](quickstart.md) · [Português](../pt/quickstart.md)

**Use el plan de IA que ya tiene.** Poseidon conduce Claude Code, Codex, OpenCode o Antigravity a través de seis fases con gates; nunca pide su propia clave API.

```bash
# 1. Instale desde PyPI (Python 3.10+)
#    Solo CLI local (Claude Code, Codex, OpenCode, Antigravity):
uv tool install poseidon-agent
#    Si usa el ejecutor `api` por defecto (LiteLLM):
#    uv tool install "poseidon-agent[api]"
# ¿Sin Python? Descargue un binario standalone de Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Añada las plantillas de fases a su proyecto
#    Copie .meta-skills/ de este repositorio a la raíz de su proyecto.

# 3. Elija cómo se ejecutan las fases
poseidon config init
#   Claude Code → su suscripción de Claude
#   Codex       → su suscripción de ChatGPT
#   OpenCode    → su proveedor configurado
#   Antigravity → su suscripción Google AI Pro (agy)
#   API key     → LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

# 4. Verifique y ejecute
poseidon doctor
poseidon run -i
# Los artefactos van a specs/.
```

**Vea un gate rechazar una spec en segundos** — offline, sin config, sin clave API:

```bash
poseidon demo
```

**¿Quiere verlo funcionar primero?** Clone e inspeccione las seis fases sin config ni clave API:

```bash
git clone --depth 1 https://github.com/MrErov/poseidon-agent
cd poseidon-agent
uv sync
uv run poseidon status
```

**Ejecución única** con cualquier CLI local:

```bash
poseidon run --phase 1a --executor claude-code   # o codex / opencode / antigravity
```

**¿Prefiere una clave API?** Elija **"API key via LiteLLM"** en el wizard, luego defina la clave del proveedor en `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` muestra el enrutamiento; `poseidon models check` valida IDs de modelos de OpenCode contra el catálogo local `opencode models`. `antigravity` usa `agy` desde PATH o `~/.gemini/bin/agy(.exe)` (sobrescriba con `POSEIDON_ANTIGRAVITY_BIN`) y acepta `--model` o un `model` de role para IDs de modelos de Antigravity. La ruta API soporta 100+ proveedores vía LiteLLM.

> El directorio `.meta-skills/` contiene las plantillas de fases que Poseidon resuelve contra su proyecto. Están definidas por [Keel Nav](https://github.com/MrErov/keel-nav), y **este repositorio incluye una copia completa**, así que un clone fresco puede ejecutar `poseidon status` y ver las seis fases como `ready`.
