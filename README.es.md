<div align="center">
  <img src="docs/assets/logo.png" alt="Poseidon Agent con linterna y tridente" width="150">
  <h1>🔱 Poseidon Agent</h1>
  <p><strong>Ponga Claude Code, Codex u OpenCode dentro de un flujo de trabajo de 6 fases con gates.</strong></p>
  <p>Agentes de IA auditables con memoria aislada, gates determinísticos, TDD estricto y control de drift — en el plan que ya paga.</p>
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
    <a href="./README.pt.md">Português</a> ·
    <strong>Español</strong>
</p>

<img src="docs/assets/demo.gif" alt="Grabación de terminal: poseidon demo ejecuta los gates reales offline y la Fase 2 queda bloqueada hasta que la spec sea auditada" width="100%">

<p align="center"><em>Vea <code>poseidon demo</code> rechazar una spec no conforme offline — sin config, sin clave API.</em></p>

Poseidon es el motor de ejecución determinista para el protocolo **[Keel Nav](https://github.com/MrErov/keel-nav)**. Convierte un mapa guiado en software auditable: aísla memoria, delega inferencia, persiste artefactos y fuerza transiciones de estado — el Navigator mantiene el control en cada paso.

<p align="center"><strong>Funciona con el executor que ya usa</strong><br>
Claude Code · Codex · OpenCode · LiteLLM (100+ modelos) · Herdr</p>

---

## Inicio Rápido

**Use el plan de IA que ya tiene.** Poseidon conduce Claude Code, Codex u OpenCode a través de seis fases con gates; nunca pide su propia clave API.

```bash
# 1. Instale (Python 3.10+). Aún no está en PyPI, así que instale desde Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"

# 2. En su proyecto, copie .meta-skills/ de este repositorio y ejecute:
poseidon config init
poseidon doctor
poseidon run -i

# 3. Vea un gate rechazar una spec en segundos — offline, sin config, sin clave API
poseidon demo
```

¿Sin Python? Descargue un binario standalone de [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

**Configuración completa, credenciales y opciones de executor:** [Guía de inicio rápido](docs/es/quickstart.md) · [Instalación](docs/es/installation.md)

---

## Por qué Poseidon

Los agentes de codificación con IA son rápidos produciendo código y débiles probando que es correcto. Poseidon transforma la sesión en un pipeline controlado:

| Fallo habitual | Qué hace Poseidon |
|:---|:---|
| El contexto deriva conforme crece el chat | **Memoria de 3 capas**: memoria fría inmutable en disco, memoria caliente fresca por ejecución, contexto y datos de grafo inyectados solo donde se necesitan |
| El agente dice "listo" y usted debe confiar | **Evidencia, no auto-reportes**: los veredictos se parsean del frontmatter de auditoría; el texto libre se ignora |
| Tests se borran para poner el build en verde | **Gates duros**: Fase 2 se niega a iniciar hasta que la spec esté `audited` o `approved` |
| Nada sobrevive a la sesión | **Artefactos atómicos + logs JSONL**: cada fase escribe un archivo que puede comparar, revisar y retomar |
| Usted queda atrapado en un proveedor | **Traiga su propio executor**: Claude Code, Codex, OpenCode, o 100+ modelos vía LiteLLM |
| Usted necesita mantener el mando | **Gates con humano en el loop**: el gatekeeper bloquea trabajo no aprobado; artefactos y veredictos mantienen cada decisión inspeccionable |

> **Poseidon no reemplaza al Navigator — hace que la intención del Navigator sea ejecutable y verificable.**

**¿Para quién es esto?**
- Ingenieros usando Claude Code, Codex u OpenCode en código que necesita rastro de revisión.
- Equipos que quieren TDD forzado por la herramienta, no por disciplina.
- Cualquiera que tenga que explicar, semanas después, por qué un cambio de IA fue aceptado.

## Características

### Seis fases, un gate duro

<img src="docs/assets/diagrams/es/phase-gate.svg" alt="Las seis fases de Poseidon: la Fase 2 sigue bloqueada hasta que la spec sea auditada o aprobada" width="100%">

`0 Contexto` → `1a Spec` → `1b Auditoría Goldfish` → `2 TDD estricto` → `3 ODD Vertical Slice` → `4 Control de drift`. La Fase 2 se niega a iniciar hasta que la spec esté `audited` o `approved`, y los veredictos salen del frontmatter de auditoría — nunca del texto libre. [Arquitectura →](docs/es/architecture.md)

**Más detalles en las guías:** [memoria de tres capas](docs/es/architecture.md#modelo-de-memoria) que ejecuta la auditoría Goldfish sin historial previo · [cinco ejecutores intercambiables](docs/es/executors.md) con las suscripciones que ya paga · [observabilidad JSONL/OTLP](docs/es/observability.md) opt-in con políticas de auditoría y alertas · la [TUI de terminal](docs/es/usage.md#textual-tui) para los mismos gates.

---

## Documentación

| Documento | Qué cubre |
|---|---|
| [Inicio Rápido](docs/es/quickstart.md) | Primer run, demo, checks de gates y credenciales API |
| [Instalación](docs/es/installation.md) | Requisitos, instalación desde fuente, credenciales y binarios standalone |
| [Uso](docs/es/usage.md) | Comandos CLI, smart defaults, wizard, TUI y reanudación |
| [Executores](docs/es/executors.md) | Claude Code, Codex, OpenCode, LiteLLM, roles Herdr y troubleshooting |
| [Observabilidad](docs/es/observability.md) | Logs JSONL, trazas/métricas OTLP, políticas y notificaciones de terminal |
| [Espejo de workspace](docs/es/workspace.md) | Exportación opcional a ICM / Obsidian |
| [Arquitectura](docs/es/architecture.md) | Fases, modelo de memoria, artefactos y máquina de estados |
| [Protocolo Keel Nav](https://github.com/MrErov/keel-nav) | Metodología y plantillas de fases detrás de Poseidon |
| [Limitaciones conocidas](docs/known-limitations.md) | Límites actuales y non-goals |

---

## Desarrollo

Vea [CONTRIBUTING.md](CONTRIBUTING.md) para setup, tests, lint y el flujo de trabajo Keel Nav.

```bash
uv pip install -e ".[dev]"
uv run pytest
uv run ruff check .
```

Este repositorio incluye un directorio `.meta-skills/` funcional, así que un clon nuevo puede ejecutar cada fase sin copiar las plantillas de Keel Nav.

---

## Changelog

Vea [CHANGELOG.md](CHANGELOG.md) para el historial completo. Última release: **v4.7.0** — aprovisionamiento OpenCode y Graphify autenticado.

---

## Soporte

- [Contributing](CONTRIBUTING.md) — setup de desarrollo, reglas básicas y cómo mapear un cambio a una fase Keel Nav.
- [Security policy](SECURITY.md) — versiones soportadas, reporte privado de vulnerabilidades y superficie de ataque local.
- [Issues](https://github.com/MrErov/poseidon-agent/issues) — bugs y pedidos de features, con formulario para cada uno.

**Si Poseidon le salvó de un mal merge, [dele una estrella al repositorio](https://github.com/MrErov/poseidon-agent/stargazers).** Las estrellas ayudan a otros ingenieros a encontrarlo.

---

## Licencia

Licencia MIT. Vea [LICENSE](LICENSE).
