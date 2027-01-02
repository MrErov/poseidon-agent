<a id="top"></a>

<div align="center">

<img src="docs/assets/logo.png" width="180" alt="Poseidon Agent — Poseidón con linterna dorada y tridente sobre el mar oscuro" />

<h1>Poseidon Agent</h1>

<p><strong>El CLI determinista de gobernanza por fases para el agente de codificación que ya usás.</strong></p>

<p>
  <a href="https://pypi.org/project/poseidon-agent/"><img alt="Versión en PyPI" src="https://img.shields.io/pypi/v/poseidon-agent?style=for-the-badge&labelColor=061321&color=E0B354" /></a>
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest"><img alt="Última release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver&style=for-the-badge&labelColor=061321&color=E0B354" /></a>
  <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml"><img alt="Estado de CI" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main&label=CI&style=for-the-badge&labelColor=061321&color=4CC9F0" /></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-2E6E92?style=for-the-badge&labelColor=061321" />
  <a href="LICENSE"><img alt="Licencia MIT" src="https://img.shields.io/badge/license-MIT-2E6E92?style=for-the-badge&labelColor=061321" /></a>
</p>

<p>
  <a href="https://poseidon-agent.apposters.com/"><strong>Sitio web</strong></a> &bull;
  <a href="docs/es/quickstart.md"><strong>Inicio rápido</strong></a> &bull;
  <a href="docs/es/usage.md"><strong>Docs</strong></a> &bull;
  <a href="docs/harness-contract.md"><strong>Contrato de harness</strong></a> &bull;
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest"><strong>Releases</strong></a>
</p>

<p>
  <a href="./README.md">English</a> ·
  <strong>Español</strong> ·
  <a href="./README.pt.md">Português</a>
</p>

<br/>

<p>
  Tu agente escribe código antes de que nadie audite la spec — y no deja evidencia verificable de qué pasó.<br/>
  <strong>Poseidon conduce a Claude Code, Codex, OpenCode o Antigravity por seis fases fijas y bloquea la fase de TDD antes de poder llamar a un modelo hasta que una auditoría ciega acepte la spec.</strong>
</p>

<p>
  <sub><strong>Estado: Alpha (v4.8.0)</strong>, en desarrollo activo · CLI local autohospedado; no es un servicio alojado, un sandbox de SO ni un reemplazo de su agente de codificación.</sub>
</p>

<br/>

<p>
  <strong>Claude Code</strong> &nbsp;·&nbsp;
  <strong>Codex</strong> &nbsp;·&nbsp;
  <strong>OpenCode</strong> &nbsp;·&nbsp;
  <strong>Antigravity</strong> &nbsp;·&nbsp;
  <strong>LiteLLM (API)</strong> &nbsp;·&nbsp;
  <strong>Herdr</strong>
</p>

<sub>Reutiliza el inicio de sesión de tu CLI · Más <code>poseidon mcp serve</code> read-only y <code>poseidon ci check</code> offline en <code>main</code> · <a href="docs/es/executors.md">comparar ejecutores →</a></sub>

</div>

<br/>

## Vea la compuerta en acción

<div align="center">
  <img src="docs/assets/demo.gif" alt="Grabación de terminal de poseidon demo: se escribe una spec en borrador, la auditoría ciega la rechaza, dos compuertas bloquean la Fase 2 y se escriben 0 líneas de código." width="100%" />
  <p><sub><code>poseidon demo</code> ejecuta el runner de fases, la máquina de estados, el parser de veredictos y las compuertas reales offline con un modelo stub — sin config, sin red ni clave API · <a href="docs/assets/demo.svg">Versión SVG estática</a></sub></p>
</div>

```text
$ poseidon demo
...
1 spec written
1 audit rejected
2 gates blocked
0 lines of code written
```

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Cuándo NO usar Poseidon

- **Ediciones rápidas de un solo archivo:** use Claude Code, Codex, OpenCode o Antigravity directamente — el flujo por fases solo lo frenará.
- **Prototipos desechables:** si no va a revisar ni mantener el resultado, una compuerta de auditoría ciega añade fricción sin retorno.
- **Equipos sin revisión humana de la spec:** Poseidon asume un Navigator que revisa hallazgos y aprueba la spec antes de implementar.
- **Necesidad de sandbox de sistema operativo:** Poseidon aísla contexto y verifica el alcance de escritura post-hoc; no es un contenedor ni un sandbox de SO.

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Inicio rápido

Requiere **Python 3.10+** y un CLI local de codificación (Claude Code, Codex, OpenCode o Antigravity) o credenciales de proveedor LiteLLM. Instale desde PyPI con `uv` o descargue un binario independiente en [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

```bash
# 1. Instale (solo CLI local — no necesita extra)
uv tool install poseidon-agent
# O incluya [api] si usa el ejecutor `api` (LiteLLM) / la configuración por defecto de `provision`:
uv tool install "poseidon-agent[api]"

# 2. Pruebe la compuerta offline: sin config, sin red, sin clave API
poseidon demo

# 3a. Configuración mínima para CLI local (crea config.yaml + specs/; agregue --strict para compuertas en enforce o --global para ~/.poseidon/config.yaml)
cd path/to/your-project
poseidon config init --minimal --executor claude-code --strict   # o codex, opencode, antigravity, api
poseidon doctor

# 3b. O configuración completa local para OpenCode / `api` (crea config.yaml, opencode.json, .meta-skills/)
poseidon provision plan
poseidon provision apply --apply
```

Omita `--apply` en `provision apply` para simular, ejecute `poseidon config init` sin `--minimal` para el asistente interactivo o cambie el ejecutor en una corrida puntual con `--executor`. `poseidon doctor` verifica los requisitos del ejecutor configurado. Continúe con la [Guía de inicio rápido](docs/es/quickstart.md) y la [Instalación](docs/es/installation.md).

**Credenciales:** Los ejecutores locales (`claude-code`, `codex`, `opencode`, `antigravity`) reutilizan el inicio de sesión del CLI — Poseidon no pide una clave propia (`antigravity` invoca `agy` desde `PATH`, `~/.gemini/bin/agy(.exe)` o `POSEIDON_ANTIGRAVITY_BIN` con su suscripción Google AI Pro). El ejecutor `api` usa LiteLLM (extra `[api]`) y una clave de proveedor en `.env` (por ejemplo `NVIDIA_NIM_API_KEY`); pase `--model` para sobrescribir la ruta. Vea [Ejecutores](docs/es/executors.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Dónde encaja

| Enfoque | Ideal para | Qué agrega Poseidon |
| :--- | :--- | :--- |
| **CLIs directos de codificación** | Ediciones puntuales y exploración rápida | Fases fijas, artefactos guardados y una compuerta de auditoría ciega cuando necesitás rastro de revisión |
| **Orquestadores de agentes y frameworks LLM** | Construir o alojar runtimes multiagente | Un CLI local de gobernanza alrededor de agentes existentes — no un runtime alojado ni un SDK |
| **Métodos SDD / TDD** | Definir un flujo de equipo en papel | Plantillas de fases + parsing determinista de veredictos en frontmatter y compuertas, dejando [10 brechas metodológicas abiertas](docs/known-limitations.md) (de 11 documentadas) en las skills y a su criterio |

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Características

### Seis fases, una compuerta dura

<div align="center">
  <img src="docs/assets/diagrams/es/phase-gate.svg" alt="Las seis fases de Poseidon: 0 Contexto, 1a Spec, 1b Auditoría Goldfish, 2 TDD estricto, 3 ODD Vertical Slice y 4 Control de drift. Una compuerta destacada bloquea la Fase 2 hasta que la spec esté auditada o aprobada." width="100%" />
</div>

Poseidon implementa el protocolo [Keel Nav](https://github.com/MrErov/keel-nav): `.meta-skills/` contiene los prompts de fase y usted es el **Navigator**, quien aprueba specs y observaciones.

| Fase | Propósito | Compuerta / Artefacto |
| :--- | :--- | :--- |
| **`0` Contexto** | Mapea contextos acotados y convenciones del repo | Docs de contexto en `docs/context/` (no crea artefacto en `specs/`) |
| **`1a` Spec** | Escribe una spec acotada con `write_scope` y plan de tests | `specs/<US>.spec.md` atómico (`status: draft`) |
| **`1b` Auditoría Goldfish** | Revisión ciega de la spec sin historial de chat previo | `specs/<US>.audit.<N>.md` — **debe aprobar antes de Fase 2** |
| **`2` TDD estricto** | Rojo-verde-refactor dentro de `write_scope` | Bloqueada por la máquina de estados hasta `audited` / `approved` (o `implemented` al reingresar) |
| **`3` ODD Vertical Slice** | Conecta un corte vertical real para observación humana | El Navigator observa el comportamiento real antes de aprobar |
| **`4` Control de drift** | Compara código y tests finales contra la spec | `specs/<US>.drift.<N>.md` → `status: certified` |

Solo el frontmatter YAML fija un veredicto; el texto libre que dice `"approved"` se ignora. **La compuerta es determinista; la salida del modelo no lo es.**

---

### Qué impone el motor

- **Veredictos en frontmatter y artefactos atómicos.** Las specs y los reportes de auditoría, TDD, observación y drift se escriben en `specs/` de forma atómica. Los veredictos se leen del frontmatter YAML, no de stdout.
- **Controles opt-in de alcance y evidencia TDD (o `--strict` desde el día uno).** `scope_gate` (`off|observe|enforce`, por defecto `off`) toma una instantánea del workspace alrededor de una fase y puede bloquear cambios fuera de alcance; `evidence_mode` (`off|warn|enforce`, por defecto `off`) ejecuta un comando de test declarado y registra evidencia TDD verificable. Pase `--strict` a `poseidon config init` para activar ambos en `enforce` desde el día uno; `poseidon run --phase 2 --verify-only` siempre impone `evidence_mode` sin levantar un segundo LLM.
- **Memoria de prompt fresca y pre-carga determinista.** Cada ejecución arma una nueva lista de mensajes, y la auditoría ciega se ejecuta sin historial de chat previo. Si se omite `--context`, la Fase 1b pre-carga `audit_round` y los docs de contexto referenciados, y la Fase 4 pre-carga `drift_round`, el reporte de auditoría y un inventario acotado de `write_scope`. Esto es aislamiento de contexto, no un sandbox del sistema operativo.
- **Seis backends de ejecutor y recuperación ante timeouts.** Soporta `claude-code` (`claude`), `codex`, `opencode`, `antigravity` (`agy` con `stream-json` y `--disable-slash-commands`), `api` (LiteLLM) y `herdr` (`hc`). Los timeouts de CLI locales se configuran con `cli_timeout_seconds` / `timeout_seconds` por rol, y los artefactos válidos recién escritos se adoptan fail-closed tras timeout (`artifact_adopted_after_timeout`). Vea [Ejecutores](docs/es/executors.md).
- **Observabilidad y políticas opt-in.** Los logs JSONL, las trazas CLI redactadas (`POSEIDON_TRACE=1`), las trazas/métricas OTLP y las alertas de terminal son opcionales. Las políticas usan `policy_mode: observe` por defecto (aviso); `policy_mode: enforce` bloquea reglas deny coincidentes. La exportación es best-effort y nunca cambia el resultado de la fase.
- **Harnesses externos, compuertas rápidas sin LLM, MCP read-only y compuerta de CI *(en `main`, post-`v4.8.0`)*.** Contratos JSON schema v1 (`poseidon status --json`, `poseidon audit --json`, `poseidon run --json`), probe offline `poseidon audit --preflight` (0 LLM, 0 rondas), compuerta sin LLM `poseidon run --phase 2 --verify-only` (ejecuta `test_command` y pasa a `status: implemented` en sesión sin un LLM anidado), salto automático de Fase 3 a `next_action: "run:4"` cuando una spec `implemented` omite la Sección 6, compuertas humanas offline (`poseidon approve`, `poseidon observe`), skill driver empaquetada (`poseidon skill print`), servidor MCP stdio de solo lectura (`poseidon mcp serve`) y compuerta offline para PRs/CI (`poseidon ci check --json`). Vea el [Contrato de harness](docs/harness-contract.md) (en inglés).
- **El mismo motor en la terminal.** `poseidon tui` abre la interfaz Textual, y un espejo de workspace opcional exporta artefactos a ICM u Obsidian.

Para profundizar, vea la [guía de arquitectura](docs/es/architecture.md), la [guía de observabilidad](docs/es/observability.md) y la [guía del espejo de workspace](docs/es/workspace.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Límites y seguridad

**Límites metodológicos conocidos.** Las skills incluidas de TDD, corte vertical y drift registran [11 brechas documentadas](docs/known-limitations.md) (en inglés; 10 abiertas, brecha #6 resuelta en `main`) que el motor deja a las convenciones del repo o al Navigator:

- **TDD:** no se prescribe un framework de tests, no hay un umbral numérico de cobertura y los tests entre contextos pertenecen a la Fase 3.
- **Corte vertical:** las herramientas de tests UI y las convenciones de migración de base de datos siguen al repositorio (los reportes de observación ya pueden persistirse offline con `poseidon observe` y `templates/observation-report.template.md` en `main`).
- **Drift:** encuentra archivos injustificados pero no funciones sin uso; no tiene umbral de complejidad, auditoría de dependencias ni retiro automático de overrides; se ejecuta por spec sin reauditoría entre contextos.

**Seguridad y soporte.** Software Alpha: las correcciones de seguridad cubren `4.8.x`, y solo la última release etiquetada las recibe. Reporte vulnerabilidades en privado mediante [GitHub security advisories](https://github.com/MrErov/poseidon-agent/security/advisories/new); no abra un issue público. La política prevé un acuse en 72 horas. El aislamiento de memoria **no** es un sandbox: un CLI local puede escribir archivos igualmente, así que ejecute fases sobre código que ya haya guardado en un commit y mantenga `.env` fuera de Git. Política completa: [SECURITY.md](SECURITY.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Documentación

| Guía | Contenido |
| :--- | :--- |
| [Sitio web](https://poseidon-agent.apposters.com/) | Vista general del proyecto, FAQ e inicio rápido |
| [Inicio rápido](docs/es/quickstart.md) | Primera ejecución, demo, compuertas, credenciales |
| [Instalación](docs/es/installation.md) | Requisitos, instalación desde fuente, binarios independientes |
| [Uso](docs/es/usage.md) | Comandos CLI, asistente, TUI, reanudación |
| [Contrato de harness](docs/harness-contract.md) (en inglés) | Envelopes JSON v1, skill driver, servidor MCP stdio, compuerta CI |
| [Ejecutores](docs/es/executors.md) | Seis backends, Herdr, solución de problemas |
| [Observabilidad](docs/es/observability.md) | Logs JSONL, OTLP, políticas, alertas |
| [Espejo de workspace](docs/es/workspace.md) | Exportación opcional a ICM / Obsidian |
| [Arquitectura](docs/es/architecture.md) | Fases, modelo de memoria, artefactos, máquina de estados |
| [Protocolo Keel Nav](https://github.com/MrErov/keel-nav) | Metodología detrás de las plantillas |
| [Idea Gatekeeper](https://github.com/MrErov/idea-gatekeeper) | Skill Markdown opcional e independiente previa a Fase 0/1a para validar una idea antes de escribir specs (sin acoplamiento al runtime de Poseidon) |
| [Changelog](CHANGELOG.md) | Historial de versiones |

<div align="right"><sub><a href="#top">Volver arriba ↑</a></sub></div>

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Gobernado con Poseidon

¿Usás Poseidon Agent en tu repositorio? Sumá el badge a tu README para mostrar que tus specs pasan auditoría ciega y control de drift:

<div align="center">

<a href="https://github.com/MrErov/poseidon-agent">
  <img src="https://img.shields.io/badge/governed%20with-Poseidon%20Agent-E0B354?style=for-the-badge&labelColor=061321" alt="Gobernado con Poseidon Agent" />
</a>

</div>

```markdown
[![Governed with Poseidon](https://img.shields.io/badge/governed%20with-Poseidon%20Agent-E0B354?style=for-the-badge&labelColor=061321)](https://github.com/MrErov/poseidon-agent)
```

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Contribución

Las contribuciones siguen el protocolo que la herramienta impone: specs antes del código, primero un test que falle y un lint limpio. La configuración, las comprobaciones y las reglas están en [CONTRIBUTING.md](CONTRIBUTING.md). Use [Issues](https://github.com/MrErov/poseidon-agent/issues) para errores y solicitudes de funciones, y siga [SECURITY.md](SECURITY.md) para vulnerabilidades en lugar de abrir un issue público.

## Licencia

MIT. Vea [LICENSE](LICENSE).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

<div align="center">

<img src="docs/assets/logo.png" width="64" alt="Poseidon Agent" />

<h3>Poseidon Agent se construye y certifica con Poseidon Agent</h3>

<p>Explorá <a href="specs/"><code>specs/</code></a> para ver 54 specs reales certificadas con auditorías ciegas Goldfish, registros de observación y reportes de drift commiteados en este mismo repositorio.</p>

<sub>Si Poseidon te evitó mergear una spec sin auditar, una ⭐ ayuda a que más desarrolladores lo encuentren.</sub>

</div>
