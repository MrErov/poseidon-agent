# Início Rápido

[English](../quickstart.md) · [Español](../es/quickstart.md) · [Português](quickstart.md)

**Use o plano de IA que você já tem.** Poseidon conduz Claude Code, Codex, OpenCode ou Antigravity através de seis fases com gates; nunca pede sua própria chave de API.

```bash
# 1. Instale do PyPI (Python 3.10+)
#    Apenas CLI local (Claude Code, Codex, OpenCode, Antigravity):
uv tool install poseidon-agent
#    Se usar o executor `api` padrão (LiteLLM):
#    uv tool install "poseidon-agent[api]"
# Sem Python? Baixe um binário standalone dos Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Adicione os templates de fases ao seu projeto
#    Copie .meta-skills/ deste repositório para a raiz do seu projeto.

# 3. Escolha como as fases rodam
poseidon config init
#   Claude Code → sua assinatura do Claude
#   Codex       → sua assinatura do ChatGPT
#   OpenCode    → seu provedor configurado
#   Antigravity → sua assinatura Google AI Pro (agy)
#   Chave API   → LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

# 4. Verifique e execute
poseidon doctor
poseidon run -i
# Artefatos vão para specs/.
```

**Veja um gate rejeitar uma spec em segundos** — offline, sem config, sem chave de API:

```bash
poseidon demo
```

**Quer ver funcionando primeiro?** Clone e inspecione as seis fases sem config ou chave de API:

```bash
git clone --depth 1 https://github.com/MrErov/poseidon-agent
cd poseidon-agent
uv sync
uv run poseidon status
```

**Execução única** com qualquer CLI local:

```bash
poseidon run --phase 1a --executor claude-code   # ou codex / opencode / antigravity
```

**Prefere uma chave API?** Escolha **"API key via LiteLLM"** no wizard, depois defina a chave do provedor no `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` mostra o roteamento; `poseidon models check` valida IDs de modelos do OpenCode contra o catálogo local `opencode models`. `antigravity` usa `agy` do PATH ou `~/.gemini/bin/agy(.exe)` (sobrescreva com `POSEIDON_ANTIGRAVITY_BIN`) e aceita `--model` ou um `model` de role para IDs de modelos do Antigravity. O caminho API suporta 100+ provedores via LiteLLM.

> O diretório `.meta-skills/` contém os templates de fases que o Poseidon resolve contra seu projeto. Eles são definidos pelo [Keel Nav](https://github.com/MrErov/keel-nav), e **este repositório envia uma cópia completa**, então um clone fresco pode rodar `poseidon status` e ver todas as seis fases como `ready`.
