# Arquitectura

[English](../architecture.md) · [Español](architecture.md) · [Português](../pt/architecture.md)

```mermaid
graph LR
    UI["CLI / TUI"] --> Runner["PhaseRunner<br/>(orquestador fino)"]
    Runner --> SM["SpecStateMachine<br/>frontmatter · gates · writes atómicos"]
    Runner --> PB["PromptBuilder<br/>memoria fría · contexto · Graphify"]
    Runner --> EE["ExecutionEngine"]
    EE --> API["LiteLLM / NVIDIA NIM"]
    EE --> CLI["Claude Code · Codex · OpenCode · Antigravity"]
    EE --> HERDR["Herdr (JSON-RPC 2.0)"]
    API --> ART["Artefacts + Spec status"]
    CLI --> ART
    HERDR --> ART
    ART --> SM
```

## Ecosistema

| Componente | Responsabilidad |
|-----------|----------------|
| **[Keel Nav](https://github.com/MrErov/keel-nav)** | Define las fases, templates, gates y convenciones que componen la Memoria Fría. |
| **Poseidon Agent** | Resuelve fases, aísla memoria, delega inferencia, guarda artefactos y fuerza la máquina de estados. |
| **NVIDIA NIM o CLIs locales** | Ejecutan inferencia vía LiteLLM o Claude Code, Codex, OpenCode y Antigravity (`agy`). |
| **Graphify MCP** | Opcionalmente inyecta contexto dinámico de grafo de código en Fases 1a y 1b. |

## Cómo Funciona

### Modelo de memoria

<img src="../assets/diagrams/es/memory-model.svg" alt="Modelo de memoria de tres capas de Poseidon: memoria fría desde .meta-skills, memoria caliente nueva por llamada y contexto opcional con Graphify" width="100%">

- **Memoria Fría:** instrucciones resueltas de `.meta-skills/` usando alias de fase o nombre exacto de archivo; fases pertenecen al proyecto objetivo, no a Poseidon. Las `.meta-skills/02..05` empaquetadas son la variante de estado administrado por el motor de Keel Nav (`00`/`01` se mantienen iguales; `02..05` siguen el protocolo Keel Nav delegando las transiciones de frontmatter exclusivamente a `SpecStateMachine` según `ADR-0001`).
- **Memoria Caliente:** nueva lista de mensajes para cada llamada, sin historial previo.
- **Contexto y pre-carga determinista (US-041):** un `--context` explícito se inyecta verbatim antes de `--spec` en la Memoria Caliente. Si se omite `--context`, la Fase 1b pre-carga `audit_round` y los `docs/context/*.md` confinados encontrados vía `CONTEXT_DOC_PATTERN`, y la Fase 4 pre-carga `drift_round`, `goldfish_audit` y un inventario acotado de `write_scope` con tope `MAX_BOOTSTRAPPED_SCOPE_FILES` (25) rutas/líneas sin volcar contenido de código.
- **Auditoría Goldfish:** cualquier fase resuelta como `02-egm-goldfish-audit` muestra su aviso de aislamiento de memoria y corre sin historial.

### Aliases de fase

| Alias | Archivo en `.meta-skills/` |
|-------|--------------------------|
| `0`, `00`, `context` | `00-context-bootstrap.md` |
| `1a`, `spec` | `01-sdd-spec-writer.md` |
| `1b`, `goldfish` | `02-egm-goldfish-audit.md` |
| `2`, `tdd` | `03-tdd-cycle.md` |
| `3`, `odd` | `04-odd-vertical-slice.md` |
| `4`, `drift` | `05-drift-control.md` |

También puede proveer el nombre exacto del archivo, con o sin `.md`. Si la fase no coincide con un alias, Poseidon busca un archivo Markdown cuyo nombre empieza con o contiene la fase. Si no hay match, para con error controlado.

### Artefacts automáticos

| Fase | Archivo generado |
|-------|----------------|
| `1a` | `specs/<nombre>.spec.md` |
| `1b` | `specs/<nombre>.audit.<N>.md` |
| `2` | `specs/<nombre>.tdd.<N>.md` (más `specs/<nombre>.tdd.<N>.evidence.json` si `evidence_mode` está activo) |
| `3` | `specs/<nombre>.observation.md` |
| `4` | `specs/<nombre>.drift.<N>.md` |

Escrituras son atómicas (temp file + `os.replace`). Veredictos vienen solo del frontmatter del reporte via `yaml.safe_load`; texto libre se ignora.

### Máquina de estados de la spec

Transiciones válidas: `draft → audited`; `audited → {approved, implemented, observed}`; `approved → {implemented, observed, certified}`; `implemented → {observed, certified}`; `observed → certified`. Saltos ilegales levantan `IllegalTransitionError`. Las Fases 2 (`tdd`, US-031), 3 (`odd`, US-034) y 4 (`drift`, US-034) imponen compuertas fail-closed mediante `verify_audit_evidence` antes de cualquier llamada de inferencia, y las escrituras atómicas usan `tempfile.mkstemp` con actualizaciones top-level de frontmatter (US-035).

## Notas internas de arquitectura

- [Resumen general](../context/00-overview.md)
- [Mapa de dependencias](../context/01-dependency-map.md)
- [Registro de riesgos](../context/02-risk-register.md)
- [Motor de ejecución](../context/execution.md)
- [Máquina de estados](../context/state_machine.md)
