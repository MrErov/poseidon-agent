<p align="center">
  <img src="readme/assets/hero.svg" width="100%" alt="Poseidon Agent: conduce Claude Code, Codex, OpenCode o Antigravity por seis fases; TDD permanece bloqueado hasta que una auditoría independiente acepte la spec. Alpha v4.8.0, Python 3.10+, MIT.">
</p>

<p align="center">
  <a href="./README.md">English</a> ·
  <strong>Español</strong> ·
  <a href="./README.pt.md">Português</a>
</p>

<p align="center">
  <a href="https://pypi.org/project/poseidon-agent/">
    <img alt="Versión en PyPI" src="https://img.shields.io/pypi/v/poseidon-agent" />
  </a>
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest">
    <img alt="Última release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver" />
  </a>
  <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml">
    <img alt="Estado de CI" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main&label=CI" />
  </a>
  <a href="LICENSE">
    <img alt="Licencia MIT" src="https://img.shields.io/badge/license-MIT-green.svg" />
  </a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg" />
  <a href="https://poseidon-agent.apposters.com/">
    <img alt="Sitio web" src="https://img.shields.io/badge/website-poseidon--agent.apposters.com-4cc9f0" />
  </a>
</p>

**Estado: Alpha (v4.8.0), en desarrollo activo.** Poseidon Agent es un CLI local en etapa temprana para desarrolladores que usan Claude Code, Codex, OpenCode o Antigravity. Conduce a esos agentes por seis fases fijas, guarda artefactos revisables y **bloquea la fase de TDD antes de que pueda llamar a un modelo hasta que la especificación (spec) pase una auditoría ciega**. Úselo cuando quiera un rastro de revisión para código escrito por agentes; no es un servicio alojado, un sandbox ni un reemplazo de su agente de codificación.

## Vea la compuerta en acción

<p align="center">
  <img src="docs/assets/demo.gif" alt="Grabación de terminal de poseidon demo: se escribe una spec en borrador, la auditoría ciega la rechaza, dos compuertas bloquean la Fase 2 y se escriben 0 líneas de código." width="100%">
</p>

`poseidon demo` ejecuta el runner de fases, la máquina de estados, el parser de veredictos y las compuertas reales contra un proyecto temporal con un modelo stub. No necesita configuración, red ni clave API.

```text
$ poseidon demo
...
1 spec written
1 audit rejected
2 gates blocked
0 lines of code written
```

[Versión SVG estática](docs/assets/demo.svg) de la grabación.

## Cuándo NO usar Poseidon

- **Ediciones rápidas de un solo archivo:** use Claude Code, Codex, OpenCode o Antigravity directamente — el flujo por fases solo lo frenará.
- **Prototipos desechables:** si no va a revisar ni mantener el resultado, una compuerta de auditoría ciega añade fricción sin retorno.
- **Equipos sin revisión humana de la spec:** Poseidon asume un Navigator que revisa hallazgos y aprueba la spec antes de implementar.
- **Necesidad de sandbox de sistema operativo:** Poseidon aísla contexto y verifica el alcance de escritura post-hoc; no es un contenedor ni un sandbox de SO.

## Inicio rápido

Requiere **Python 3.10+** y un CLI local de codificación (Claude Code, Codex, OpenCode o Antigravity) o credenciales de proveedor LiteLLM. Instale desde PyPI con `uv` o descargue un binario independiente en [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

```bash
# 1. Instale (solo CLI local — no necesita extra)
uv tool install poseidon-agent
# O incluya [api] si usa el ejecutor `api` (LiteLLM) / la configuración por defecto de `provision`:
uv tool install "poseidon-agent[api]"

# 2. Pruebe la compuerta offline: sin config, sin red, sin clave API
poseidon demo

# 3a. Configuración mínima para CLI local (crea config.yaml + specs/; usa skills empaquetadas)
cd path/to/your-project
poseidon config init --minimal --executor claude-code   # o codex, opencode, antigravity, api
poseidon doctor

# 3b. O configuración completa local para OpenCode / `api` (crea config.yaml, opencode.json, .meta-skills/)
poseidon provision plan
poseidon provision apply --apply
```

Omita `--apply` en `provision apply` para simular, ejecute `poseidon config init` sin `--minimal` para el asistente interactivo o cambie el ejecutor en una corrida puntual con `--executor`. `poseidon doctor` verifica los requisitos del ejecutor configurado. Continúe con la [Guía de inicio rápido](docs/es/quickstart.md) y la [Instalación](docs/es/installation.md).

**Credenciales:** Los ejecutores locales (`claude-code`, `codex`, `opencode`, `antigravity`) reutilizan el inicio de sesión del CLI — Poseidon no pide una clave propia (`antigravity` invoca `agy` desde `PATH`, `~/.gemini/bin/agy(.exe)` o `POSEIDON_ANTIGRAVITY_BIN` con su suscripción Google AI Pro). El ejecutor `api` usa LiteLLM (extra `[api]`) y una clave de proveedor en `.env` (por ejemplo `NVIDIA_NIM_API_KEY`); pase `--model` para sobrescribir la ruta. Vea [Ejecutores](docs/es/executors.md).

## Dónde encaja

- **CLIs directos de codificación** son más rápidos para ediciones puntuales. Poseidon añade fases fijas, artefactos guardados y una compuerta de auditoría dura cuando necesita un rastro de revisión.
- **Orquestadores de agentes y frameworks de LLM** sirven para ejecutar o construir sistemas multiagente. Poseidon es un CLI local de gobernanza alrededor de agentes de codificación existentes, no un runtime alojado ni un SDK.
- **Métodos SDD/TDD** aportan un proceso. Poseidon incluye plantillas de fases e impone veredictos y compuertas de forma determinista, dejando [10 brechas metodológicas abiertas](docs/known-limitations.md) (de 11 documentadas) en el texto de las skills y a su criterio.

## Características

### Seis fases, una compuerta dura

<p align="center">
  <img src="docs/assets/diagrams/es/phase-gate.svg" alt="Las seis fases de Poseidon: 0 Contexto, 1a Spec, 1b Auditoría Goldfish, 2 TDD estricto, 3 ODD Vertical Slice y 4 Control de drift. Una compuerta destacada bloquea la Fase 2 hasta que la spec esté auditada o aprobada." width="100%">
</p>

Poseidon implementa el protocolo [Keel Nav](https://github.com/MrErov/keel-nav): `.meta-skills/` contiene los prompts de fase y usted es el **Navigator**, quien aprueba specs y observaciones.

`0 Contexto` mapea el repositorio · `1a Spec` escribe una spec acotada · `1b Auditoría Goldfish` es una revisión ciega de la spec sin historial de chat previo · `2 TDD estricto` ejecuta rojo-verde-refactor · `3 ODD Vertical Slice` significa Observation-Driven Development (desarrollo guiado por observación): el agente conecta un corte vertical de extremo a extremo y usted lo ejecuta antes de aprobar · `4 Control de drift` compara el resultado con la spec.

Antes de que la Fase 2 envíe cualquier prompt a un modelo, la máquina de estados exige que la spec tenga estado `audited` o `approved` (o `implemented` al reingresar a la Fase 2 después de que ya se ejecutó). Solo el frontmatter YAML fija el veredicto; el texto libre que dice «approved» se ignora. La compuerta es determinista; la salida del modelo no lo es.

**Qué impone el motor**

- **Veredictos en frontmatter y artefactos atómicos.** Las specs y los reportes de auditoría, TDD, observación y drift se escriben en `specs/` de forma atómica. Los veredictos se leen del frontmatter YAML, no de stdout. La Fase 0 no crea un artefacto en `specs/`.
- **Controles opt-in de alcance y evidencia TDD.** `scope_gate` (`off|observe|enforce`, por defecto `off`) toma una instantánea del workspace alrededor de una fase y puede bloquear cambios fuera de alcance; `evidence_mode` (`off|warn|enforce`, por defecto `off`) puede ejecutar un comando de test declarado y registrar evidencia TDD verificable. Ambos son opt-in y no cambian las configuraciones existentes.
- **Memoria de prompt fresca y pre-carga determinista.** Cada ejecución arma una nueva lista de mensajes, y la auditoría ciega se ejecuta sin historial de chat previo. Si se omite `--context`, la Fase 1b pre-carga `audit_round` y los docs de contexto referenciados, y la Fase 4 pre-carga `drift_round`, el reporte de auditoría y un inventario acotado de `write_scope`. Esto es aislamiento de contexto, no un sandbox del sistema operativo.
- **Seis backends de ejecutor y recuperación ante timeouts.** Soporta `claude-code` (`claude`), `codex`, `opencode`, `antigravity` (`agy` con `stream-json` y `--disable-slash-commands`), `api` (LiteLLM) y `herdr` (`hc`). Los timeouts de CLI locales se configuran con `cli_timeout_seconds` / `timeout_seconds` por rol, y los artefactos válidos recién escritos se adoptan fail-closed tras timeout (`artifact_adopted_after_timeout`). Vea [Ejecutores](docs/es/executors.md).
- **Observabilidad y políticas opt-in.** Los logs JSONL, las trazas CLI redactadas (`POSEIDON_TRACE=1`), las trazas/métricas OTLP y las alertas de terminal son opcionales. Las políticas usan `policy_mode: observe` por defecto (aviso); `policy_mode: enforce` bloquea reglas deny coincidentes. La exportación es best-effort y nunca cambia el resultado de la fase.
- **Harnesses externos, MCP read-only y compuerta de CI *(en `main`, post-`v4.8.0`)*.** Contratos JSON schema v1 (`poseidon status --json`, `poseidon audit --json`, `poseidon run --json`), compuertas humanas offline (`poseidon approve`, `poseidon observe`), skill de driver empaquetada (`poseidon skill print`), servidor MCP stdio de solo lectura sin dependencias nuevas (`poseidon mcp serve`, sin exponer `approve`/`observe`) y compuerta offline para PRs/CI (`poseidon ci check --json`). Vea el [Contrato de harness](docs/harness-contract.md) (en inglés).
- **El mismo motor en la terminal.** `poseidon tui` abre la interfaz Textual, y un espejo de workspace opcional exporta artefactos a ICM u Obsidian.

Para profundizar, vea la [guía de arquitectura](docs/es/architecture.md), la [guía de observabilidad](docs/es/observability.md) y la [guía del espejo de workspace](docs/es/workspace.md).

## Límites y seguridad

**Límites metodológicos conocidos.** Las skills incluidas de TDD, corte vertical y drift registran [11 brechas documentadas](docs/known-limitations.md) (en inglés; 10 abiertas, brecha #6 resuelta en `main`) que el motor deja a las convenciones del repo o al Navigator:

- **TDD:** no se prescribe un framework de tests, no hay un umbral numérico de cobertura y los tests entre contextos pertenecen a la Fase 3.
- **Corte vertical:** las herramientas de tests UI y las convenciones de migración de base de datos siguen al repositorio (los reportes de observación ya pueden persistirse offline con `poseidon observe` y `templates/observation-report.template.md` en `main`).
- **Drift:** encuentra archivos injustificados pero no funciones sin uso; no tiene umbral de complejidad, auditoría de dependencias ni retiro automático de overrides; se ejecuta por spec sin reauditoría entre contextos.

**Seguridad y soporte.** Software Alpha: las correcciones de seguridad cubren `4.8.x`, y solo la última release etiquetada las recibe. Reporte vulnerabilidades en privado mediante [GitHub security advisories](https://github.com/MrErov/poseidon-agent/security/advisories/new); no abra un issue público. La política prevé un acuse en 72 horas. El aislamiento de memoria **no** es un sandbox: un CLI local puede escribir archivos igualmente, así que ejecute fases sobre código que ya haya guardado en un commit y mantenga `.env` fuera de Git. Política completa: [SECURITY.md](SECURITY.md).

## Documentación

- [Sitio web](https://poseidon-agent.apposters.com/) — vista general del proyecto, FAQ e inicio rápido
- [Inicio rápido](docs/es/quickstart.md) — primera ejecución, demo, comprobaciones de compuertas, credenciales
- [Instalación](docs/es/installation.md) — requisitos, instalación desde fuente, binarios independientes
- [Uso](docs/es/usage.md) — comandos CLI, asistente, TUI, reanudación
- [Contrato de harness](docs/harness-contract.md) (en inglés) — envelopes JSON v1, skill driver, servidor MCP stdio, compuerta CI
- [Ejecutores](docs/es/executors.md) — seis backends, Herdr, solución de problemas
- [Observabilidad](docs/es/observability.md) — logs JSONL, OTLP, políticas, alertas
- [Espejo de workspace](docs/es/workspace.md) — exportación opcional a ICM / Obsidian
- [Arquitectura](docs/es/architecture.md) — fases, modelo de memoria, artefactos, máquina de estados
- [Protocolo Keel Nav](https://github.com/MrErov/keel-nav) — metodología detrás de las plantillas
- [Changelog](CHANGELOG.md) — historial de versiones

## Contribución

Las contribuciones siguen el protocolo que la herramienta impone: specs antes del código, primero un test que falle y un lint limpio. La configuración, las comprobaciones y las reglas están en [CONTRIBUTING.md](CONTRIBUTING.md). Use [Issues](https://github.com/MrErov/poseidon-agent/issues) para errores y solicitudes de funciones, y siga [SECURITY.md](SECURITY.md) para vulnerabilidades en lugar de abrir un issue público.

## Licencia

MIT. Vea [LICENSE](LICENSE).
