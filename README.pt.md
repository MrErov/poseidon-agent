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
    <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/codeql.yml">
      <img alt="CodeQL" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/codeql.yml?branch=main&label=CodeQL" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/blob/main/LICENSE">
      <img alt="License" src="https://img.shields.io/badge/license-MIT-green.svg" />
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

<p align="center"><em>Veja <code>poseidon demo</code> rejeitar uma spec não conforme offline — sem config, sem chave de API.</em></p>

Poseidon é o motor de execução determinístico para o protocolo **[Keel Nav](https://github.com/MrErov/keel-nav)**. Ele transforma um mapa guiado em software auditável: isola memória, delega inferência, persiste artefatos e impõe transições de estado — o Navigator mantém o controle de cada passo.

<p align="center"><strong>Funciona com o executor que você já usa</strong><br>
Claude Code · Codex · OpenCode · LiteLLM (100+ modelos) · Herdr</p>

---

## Início Rápido

**Use o plano de IA que você já tem.** Poseidon conduz Claude Code, Codex ou OpenCode através de seis fases com gates; nunca pede sua própria chave de API.

```bash
# 1. Instale (Python 3.10+). Ainda não está no PyPI, então instale do Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"

# 2. No seu projeto, copie .meta-skills/ deste repositório e execute:
poseidon config init
poseidon doctor
poseidon run -i

# 3. Veja um gate rejeitar uma spec em segundos — offline, sem config, sem chave de API
poseidon demo
```

Sem Python? Baixe um binário standalone dos [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

**Configuração completa, credenciais e opções de executor:** [Guia de início rápido](docs/pt/quickstart.md) · [Instalação](docs/pt/installation.md)

---

## Por que Poseidon?

Agentes de codificação com IA são rápidos em produzir código e fracos em provar que está correto. Poseidon transforma a sessão em um pipeline controlado:

| Falha comum | O que o Poseidon faz |
|:---|:---|
| Contexto deriva conforme o chat cresce | **Memória de 3 camadas**: memória fria imutável em disco, memória quente fresca por execução, contexto e dados de grafo injetados apenas onde necessário |
| O agente diz "pronto" e você tem que confiar | **Evidência, não auto-relato**: veredictos são parseados do frontmatter de auditoria; texto livre é ignorado |
| Testes são deletados para deixar o build verde | **Gates rígidos**: Fase 2 se recusa a iniciar até que a spec seja `audited` ou `approved` |
| Nada sobrevive à sessão | **Artefatos atômicos + logs JSONL**: cada fase escreve um arquivo que você pode diffar, revisar e retomar |
| Você fica preso a um fornecedor | **Traga seu próprio executor**: Claude Code, Codex, OpenCode, ou 100+ modelos via LiteLLM |
| Você precisa manter o comando | **Gates com humano no loop**: o gatekeeper bloqueia trabalho não aprovado; artefatos e veredictos mantêm cada decisão inspecionável |

> **Poseidon não substitui o Navigator — ele torna a intenção do Navigator executável e verificável.**

**Para quem é isto?**
- Engenheiros usando Claude Code, Codex ou OpenCode em código que precisa de rastro de revisão.
- Times que querem TDD forçado pela ferramenta, não por disciplina.
- Qualquer um que precise explicar, semanas depois, por que uma mudança de IA foi aceita.

## Funcionalidades

### Seis fases, um gate rígido

<img src="docs/assets/diagrams/pt/phase-gate.svg" alt="As seis fases do Poseidon: a Fase 2 permanece bloqueada até que a spec seja auditada ou aprovada" width="100%">

`0 Contexto` → `1a Spec` → `1b Auditoria Goldfish` → `2 TDD estrito` → `3 ODD Vertical Slice` → `4 Controle de drift`. A Fase 2 se recusa a iniciar até que a spec esteja `audited` ou `approved`, e os vereditos vêm do frontmatter da auditoria — nunca de texto livre. [Arquitetura →](docs/pt/architecture.md)

**Mais detalhes nas guias:** [memória de três camadas](docs/pt/architecture.md#modelo-de-memória) que roda a auditoria Goldfish sem histórico anterior · [cinco executores intercambiáveis](docs/pt/executors.md) com as assinaturas que você já paga · [observabilidade JSONL/OTLP](docs/pt/observability.md) opt-in com políticas de auditoria e alertas · a [TUI de terminal](docs/pt/usage.md#textual-tui) para os mesmos gates.

---

## Documentação

| Documento | O que cobre |
|---|---|
| [Início Rápido](docs/pt/quickstart.md) | Primeiro run, demo, checks de gates e credenciais de API |
| [Instalação](docs/pt/installation.md) | Requisitos, instalação do fonte, credenciais e binários standalone |
| [Uso](docs/pt/usage.md) | Comandos CLI, smart defaults, wizard, TUI e retomada |
| [Executores](docs/pt/executors.md) | Claude Code, Codex, OpenCode, LiteLLM, roles Herdr e troubleshooting |
| [Observabilidade](docs/pt/observability.md) | Logs JSONL, traces/métricas OTLP, políticas e notificações de terminal |
| [Espelho de workspace](docs/pt/workspace.md) | Exportação opcional para ICM / Obsidian |
| [Arquitetura](docs/pt/architecture.md) | Fases, modelo de memória, artefatos e máquina de estados |
| [Protocolo Keel Nav](https://github.com/MrErov/keel-nav) | Metodologia e templates de fases por trás do Poseidon |
| [Limitações conhecidas](docs/known-limitations.md) | Limites atuais e non-goals |

---

## Desenvolvimento

Veja [CONTRIBUTING.md](CONTRIBUTING.md) para setup, testes, lint e o fluxo de trabalho Keel Nav.

```bash
uv pip install -e ".[dev]"
uv run pytest
uv run ruff check .
```

Este repositório inclui um diretório `.meta-skills/` funcional, então um clone novo pode executar cada fase sem copiar os templates do Keel Nav.

---

## Changelog

Veja [CHANGELOG.md](CHANGELOG.md) para o histórico completo. Última release: **v4.7.0** — provisionamento OpenCode e Graphify autenticado.

---

## Suporte

- [Contributing](CONTRIBUTING.md) — setup de desenvolvimento, regras básicas e como mapear uma mudança para uma fase Keel Nav.
- [Security policy](SECURITY.md) — versões suportadas, reporte privado de vulnerabilidades e superfície de ataque local.
- [Issues](https://github.com/MrErov/poseidon-agent/issues) — bugs e pedidos de features, com formulário para cada um.

**Se Poseidon salvou você de um bad merge, [dê uma estrela ao repositório](https://github.com/MrErov/poseidon-agent/stargazers).** Estrelas ajudam outros engenheiros a encontrá-lo.

---

## Licença

Licença MIT. Veja [LICENSE](LICENSE).
