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

# 2. Inicialize um config.yaml mínimo (sem bloco herdr) + specs/
#    Não é preciso copiar .meta-skills/: o Poseidon usa as skills empacotadas por padrão.
poseidon config init --minimal --executor claude-code
#    Ou use o wizard interativo (`poseidon config init`) para codex / opencode / antigravity / api.

# 3. Verifique e execute
poseidon doctor
poseidon run --phase 1a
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

> O Poseidon inclui os templates canônicos do [Keel Nav](https://github.com/MrErov/keel-nav) empacotados, então qualquer projeto funciona sem copiar `.meta-skills/`. Adicione um diretório local `.meta-skills/` (ou rode `poseidon provision apply --apply`) apenas quando quiser sobrescrever templates por arquivo.
