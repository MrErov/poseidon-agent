<div align="center">
  <img src="docs/assets/logo.png" alt="Poseidon Agent com lanterna e tridente" width="150">
  <h1>🔱 Poseidon Agent</h1>
  <p><strong>Coloque Claude Code, Codex ou OpenCode dentro de um fluxo de trabalho de 6 fases com gates.</strong></p>
  <p>Agentes de IA auditáveis com memória isolada, gates determinísticos, TDD estrito e controle de drift — no plano que você já paga.</p>
  <p>
    <a href="https://github.com/MrErov/poseidon-agent/releases/latest">
      <img alt="Release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml">
      <img alt="Build Status" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main" />
    </a>
    <img alt="Roda no Claude Code, Codex e OpenCode" src="https://img.shields.io/badge/runs%20on-Claude%20Code%20%7C%20Codex%20%7C%20OpenCode-blueviolet.svg" />
    <a href="https://github.com/MrErov/poseidon-agent/blob/main/LICENSE">
      <img alt="License" src="https://img.shields.io/badge/license-MIT-green.svg" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/tree/main/tests">
      <img alt="Tests" src="https://img.shields.io/badge/tests-734%20passing-brightgreen.svg" />
    </a>
    <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg" />
    <a href="https://github.com/MrErov/poseidon-agent/stargazers">
      <img alt="Stars" src="https://img.shields.io/github/stars/MrErov/poseidon-agent?style=social" />
    </a>
  </p>
</div>

<p align="center">
    <a href="./README.md">English</a> ·
    <strong>Português</strong> ·
    <a href="./README.es.md">Español</a>
</p>

<img src="docs/assets/demo.gif" alt="Gravação do terminal: poseidon demo executa os gates reais offline e a Fase 2 permanece bloqueada até que a spec seja auditada" width="100%">

Poseidon é o motor de execução determinístico para o protocolo **[Keel Nav](https://github.com/MrErov/keel-nav)**. Ele transforma um mapa guiado em software auditável: isola memória, delega inferência, persiste artefatos e impõe transições de estado — o Navigator mantém o controle de cada passo.

---

## Início Rápido

**Use o plano de IA que você já tem.** Poseidon conduz Claude Code, Codex ou OpenCode através de seis fases com gates; nunca pede sua própria chave de API.

```bash
# 1. Instale (Python 3.10+). Ainda não está no PyPI, então instale do Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"
# Sem Python? Baixe um binário standalone dos Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Adicione os templates de fases ao seu projeto
#    Copie .meta-skills/ deste repositório para a raiz do seu projeto.

# 3. Escolha como as fases rodam
poseidon config init
#   Claude Code → sua assinatura do Claude
#   Codex       → sua assinatura do ChatGPT
#   OpenCode    → seu provedor configurado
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
poseidon run --phase 1a --executor claude-code   # ou codex / opencode
```

**Prefere uma chave API?** Escolha **"API key via LiteLLM"** no wizard, depois defina a chave do provedor no `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` mostra o roteamento; `poseidon models check` valida IDs de modelos do OpenCode contra o catálogo local `opencode models`. O caminho API suporta 100+ provedores via LiteLLM.

> O diretório `.meta-skills/` contém os templates de fases que o Poseidon resolve contra seu projeto. Eles são definidos pelo [Keel Nav](https://github.com/MrErov/keel-nav), e **este repositório envia uma cópia completa**, então um clone fresco pode rodar `poseidon status` e ver todas as seis fases como `ready`.

---

## Por que Poseidon?

Agentes de codificação com IA são rápidos em produzir código e fracos em provar que está correto. Poseidon transforma a sessão em um pipeline controlado:

| Falha comum | O que o Poseidon faz |
|:---|:---|
| Contexto deriva conforme o chat cresce | **Memória de 3 camadas**: memória fria imutável em disco, memória quente fresca por execução, contexto e dados de grafo injetados apenas onde necessário |
| O agente diz "pronto" e você tem que confiar | **Evidência, não auto-relato**: veredictos são parseados do frontmatter de auditoria; texto livre é ignorado |
| Testes são deletados para deixar o build verde | **Gates rígidos**: Fase 2 se recusa a iniciar até que a spec seja `audited` ou `approved` |
| Mudanças quebram comportamento silenciosamente | **Certificação de drift**: comparação linha a linha do código implementado vs. spec auditada antes do release |
| Não há trilha de quem aprovou o quê | **Proveniência de decisão humana**: todo bypass de limite de auditoria registra ator, motivo, hash da spec e SHA do commit |

---

## Fases (o fluxo de 6 passos)

| Fase | Comando | Propósito | Gate |
|:---|:---|:---|:---|
| 0 | `poseidon run --phase 0` | Bootstrap de contexto (carrega `.meta-skills/`) | — |
| 1a | `poseidon run --phase 1a` | Escreve a spec (template → `specs/US-XXX.spec.md`) | Auto-check ≤120 linhas, 3–7 ACs, contratos, plano de testes |
| 1b | `poseidon run --phase 1b` | Auditoria Goldfish (LLM adversário rejeita ou aprova) | `effective_verdict: audited` ou `rejected` |
| 2  | `poseidon run --phase 2`  | Ciclo TDD (testes RED → implementação GREEN) | 100% testes passam, sem regressões |
| 3  | `poseidon run --phase 3`  | Slice vertical ODD (Navigator observa execução real) | Aprovação humana obrigatória |
| 4  | `poseidon run --phase 4`  | Controle de drift (certifica `no-drift` vs `drifted`) | `status: certified` |

O Navigator (você) aprova cada transição. O agente nunca faz auto-aprovação.

---

## O que você obtém

- **Specs auditáveis** — cada User Story tem ACs, contratos, plano de testes, fora de escopo
- **Trilha de evidências** — manifestos de execução imutáveis (23 campos), overrides de auditoria, hashes encadeados
- **TDD real** — testes escritos *antes* do código; RED → GREEN verificado por fase
- **Controle de drift** — certificação final de que o código corresponde à spec auditada, sem scope creep
- **Execução offline** — `doctor`, `status`, `clean`, `snapshot`, `workspace` funcionam sem rede/LLM
- **Multi-executor** — Claude Code, Codex, OpenCode, API (LiteLLM) via mesma CLI
- **Extensível** — adicione skills de fase personalizadas em `.meta-skills/`

---

## User Stories certificadas (v0.16+)

| ID | Título | Status |
|:---|:---|:---|
| US-001 | Observabilidade OTLP | ✅ certified |
| US-002 | Métricas de observabilidade | ✅ certified |
| US-003 | Dashboard e política | ✅ certified |
| US-004 | Workspace ICM | ✅ certified |
| US-005 | Métricas de dashboard | ✅ certified |
| US-006 | Status enriquecido | ✅ certified |
| US-007 | Doctor estendido | ✅ certified |
| US-008 | Catálogo de modelos OpenCode | ✅ certified |
| US-009 | Hooks de notificação | ✅ certified |
| US-010 | Contrato de eventos | ✅ certified |
| US-011 | Execução de política | ✅ certified |
| US-012 | Manifesto de evidências | ✅ certified |
| US-013 | Sidecar de checks declarativo | ✅ certified |
| US-014 | Proveniência de decisão humana | ✅ certified |
| US-015 | Doctor de postura de segurança | ✅ certified |
| US-016 | Snapshots/Diff de workspace | ✅ certified |

---

## Comandos

```bash
poseidon run --phase 1a --spec specs/US-XXX.spec.md   # Escreve spec
poseidon run --phase 1b --spec specs/US-XXX.spec.md   # Audita spec
poseidon run --phase 2 --spec specs/US-XXX.spec.md    # Ciclo TDD
poseidon run --phase 4 --spec specs/US-XXX.spec.md    # Certifica drift

poseidon doctor [--strict] [--security]               # Health check do ambiente
poseidon status                                       # Status de specs, audits, drifts
poseidon snapshot create <paths>                      # Snapshot local content-addressed
poseidon snapshot list                                # Lista snapshots
poseidon snapshot diff <id> [--content]               # Diff offline
poseidon workspace init\|export\|check                # Espelho ICM/Obsidian
poseidon clean [--apply]                              # Arquiva audits/scratch antigos
poseidon config init                                  # Wizard de config.yaml
poseidon models list\|check                           # Catálogo de modelos
poseidon checks verify <spec>                         # Verifica sidecar .checks.yaml
```

---

## Arquitetura

```
src/poseidon/
├── main.py              # CLI Typer (1500+ linhas)
├── core.py              # Orquestrador PhaseRunner
├── doctor.py            # Health checks offline (US-007, US-015)
├── snapshots.py         # Snapshots locais (US-016)
├── workspace.py         # Espelho ICM/Obsidian (US-004)
├── evidence.py          # Manifestos de execução, overrides (US-010, US-012, US-014)
├── checks.py            # Sidecar declarativo (US-013)
├── config_manager.py    # Config v2, roles, policies
├── status.py            # Status read-only (US-006)
├── model_catalog.py     # Validação de modelos (US-008)
├── delegator.py         # Execução delegada
├── metrics.py           # Métricas OTel (US-005)
└── shared_kernel/       # Tipos, utils, exceptions, console
```

---

## Requisitos

- Python 3.10+
- [uv](https://github.com/astral-sh/uv) (recomendado) ou pip
- Um executor de IA: Claude Code, Codex, OpenCode, ou chave API LiteLLM

---

## Licença

MIT — veja [LICENSE](LICENSE).

---

## Contribuindo

Issues e PRs bem-vindos. Veja [CONTRIBUTING.md](CONTRIBUTING.md) para guias de desenvolvimento, convenções de commit e o fluxo Keel Nav.