# Arquitetura

[English](../architecture.md) · [Español](../es/architecture.md) · [Português](architecture.md)

```mermaid
graph LR
    UI["CLI / TUI"] --> Runner["PhaseRunner<br/>(orquestrador fino)"]
    Runner --> SM["SpecStateMachine<br/>frontmatter · gates · writes atômicos"]
    Runner --> PB["PromptBuilder<br/>memória fria · contexto · Graphify"]
    Runner --> EE["ExecutionEngine"]
    EE --> API["LiteLLM / NVIDIA NIM"]
    EE --> CLI["Claude Code · Codex · OpenCode · Antigravity"]
    EE --> HERDR["Herdr (JSON-RPC 2.0)"]
    API --> ART["Artefatos + Status da Spec"]
    CLI --> ART
    HERDR --> ART
    ART --> SM
```

## Ecossistema

| Componente | Responsabilidade |
|-----------|----------------|
| **[Keel Nav](https://github.com/MrErov/keel-nav)** | Define as fases, templates, gates e convenções que compõem a Memória Fria. |
| **Poseidon Agent** | Resolve fases, isola memória, delega inferência, salva artefatos e força a máquina de estados. |
| **NVIDIA NIM ou CLIs locais** | Executam inferência via LiteLLM ou Claude Code, Codex, OpenCode e Antigravity (`agy`). |
| **Graphify MCP** | Opcionalmente injeta contexto dinâmico de grafo de código nas Fases 1a e 1b. |

## Como Funciona

### Modelo de memória

<img src="../assets/diagrams/pt/memory-model.svg" alt="Modelo de memória de três camadas do Poseidon: memória fria de .meta-skills, memória quente nova por chamada e contexto opcional com Graphify" width="100%">

- **Memória Fria:** instruções resolvidas de `.meta-skills/` usando alias de fase ou nome exato de arquivo; fases pertencem ao projeto alvo, não ao Poseidon. As `.meta-skills/02..05` empacotadas são a variante de estado gerenciado pelo motor do Keel Nav (`00`/`01` permanecem iguais; `02..05` seguem o protocolo Keel Nav delegando as transições de frontmatter exclusivamente ao `SpecStateMachine` conforme `ADR-0001`).
- **Memória Quente:** nova lista de mensagens para cada chamada, sem histórico anterior.
- **Contexto e pré-carregamento determinístico (US-041):** um `--context` explícito é injetado verbatim antes de `--spec` na Memória Quente. Quando `--context` é omitido, a Fase 1b pré-carrega `audit_round` e os `docs/context/*.md` confinados encontrados via `CONTEXT_DOC_PATTERN`, e a Fase 4 pré-carrega `drift_round`, `goldfish_audit` e um inventário limitado de `write_scope` com limite `MAX_BOOTSTRAPPED_SCOPE_FILES` (25) caminhos/linhas sem despejar código-fonte.
- **Auditoria Goldfish:** qualquer fase resolvida como `02-egm-goldfish-audit` exibe seu aviso de isolamento de memória e roda sem histórico.

### Aliases de fase

| Alias | Arquivo em `.meta-skills/` |
|-------|--------------------------|
| `0`, `00`, `context` | `00-context-bootstrap.md` |
| `1a`, `spec` | `01-sdd-spec-writer.md` |
| `1b`, `goldfish` | `02-egm-goldfish-audit.md` |
| `2`, `tdd` | `03-tdd-cycle.md` |
| `3`, `odd` | `04-odd-vertical-slice.md` |
| `4`, `drift` | `05-drift-control.md` |

Você pode também prover o nome exato do arquivo, com ou sem `.md`. Se a fase não casa com um alias, Poseidon busca um arquivo Markdown cujo nome começa com ou contém a fase. Se nenhum match, para com erro controlado.

### Artefatos automáticos

| Fase | Arquivo gerado |
|-------|----------------|
| `1a` | `specs/<nome>.spec.md` |
| `1b` | `specs/<nome>.audit.<N>.md` |
| `2` | `specs/<nome>.tdd.<N>.md` (mais `specs/<nome>.tdd.<N>.evidence.json` quando `evidence_mode` está ativo) |
| `3` | `specs/<nome>.observation.md` |
| `4` | `specs/<nome>.drift.<N>.md` |

Escritas são atômicas (temp file + `os.replace`). Veredictos vêm só do frontmatter do relatório via `yaml.safe_load`; texto livre é ignorado.

### Máquina de estados da spec

Transições válidas: `draft → audited`; `audited → {approved, implemented, observed}`; `approved → {implemented, observed, certified}`; `implemented → {observed, certified}`; `observed → certified`. Saltos ilegais levantam `IllegalTransitionError`. As Fases 2 (`tdd`, US-031), 3 (`odd`, US-034) e 4 (`drift`, US-034) impõem portões fail-closed via `verify_audit_evidence` antes de qualquer chamada de inferência, e escritas atômicas usam `tempfile.mkstemp` com atualizações top-level de frontmatter (US-035).

## Notas internas de arquitetura

- [Visão geral](../context/00-overview.md)
- [Mapa de dependências](../context/01-dependency-map.md)
- [Registro de riscos](../context/02-risk-register.md)
- [Motor de execução](../context/execution.md)
- [Máquina de estados](../context/state_machine.md)
