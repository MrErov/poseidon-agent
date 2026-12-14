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
    <img alt="Runs on Claude Code, Codex and OpenCode" src="https://img.shields.io/badge/runs%20on-Claude%20Code%20%7C%20Codex%20%7C%20OpenCode-blueviolet.svg" />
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
    <a href="./README.pt.md">Português</a> ·
    <strong>Español</strong>
</p>

<img src="docs/assets/demo.gif" alt="Grabación de terminal: poseidon demo ejecuta los gates reales offline y la Fase 2 queda bloqueada hasta que la spec sea auditada" width="100%">

Poseidon es el motor de ejecución determinista para el protocolo **[Keel Nav](https://github.com/MrErov/keel-nav)**. Convierte un mapa guiado en software auditable: aísla memoria, delega inferencia, persiste artefactos y fuerza transiciones de estado — el Navigator mantiene el control en cada paso.

---

## Inicio Rápido

**Use el plan de IA que ya tiene.** Poseidon conduce Claude Code, Codex u OpenCode a través de seis fases con gates; nunca pide su propia clave API.

```bash
# 1. Instale (Python 3.10+). Aún no está en PyPI, así que instale desde Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"
# ¿Sin Python? Descargue un binario standalone de Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Añada las plantillas de fases a su proyecto
#    Copie .meta-skills/ de este repositorio a la raíz de su proyecto.

# 3. Elija cómo se ejecutan las fases
poseidon config init
#   Claude Code → su suscripción de Claude
#   Codex       → su suscripción de ChatGPT
#   OpenCode    → su proveedor configurado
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
poseidon run --phase 1a --executor claude-code   # o codex / opencode
```

**¿Prefiere una clave API?** Elija **"API key via LiteLLM"** en el wizard, luego defina la clave del proveedor en `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` muestra el enrutamiento; `poseidon models check` valida IDs de modelos de OpenCode contra el catálogo local `opencode models`. La ruta API soporta 100+ proveedores vía LiteLLM.

> El directorio `.meta-skills/` contiene las plantillas de fases que Poseidon resuelve contra su proyecto. Están definidas por [Keel Nav](https://github.com/MrErov/keel-nav), y **este repositorio incluye una copia completa**, así que un clone fresco puede ejecutar `poseidon status` y ver las seis fases como `ready`.

---

## Por qué Poseidon

Los agentes de codificación con IA son rápidos produciendo código y débiles probando que es correcto. Poseidon transforma la sesión en un pipeline controlado:

| Fallo habitual | Qué hace Poseidon |
|:---|:---|
| El contexto deriva conforme crece el chat | **Memoria de 3 capas**: memoria fría inmutable en disco, memoria caliente fresca por ejecución, contexto y datos de grafo inyectados solo donde se necesitan |
| El agente dice "listo" y usted debe confiar | **Evidencia, no auto-reportes**: los veredictos se parsean del frontmatter de auditoría; el texto libre se ignora |
| Tests se borran para poner el build en verde | **Gates duros**: Fase 2 se niega a iniciar hasta que la spec esté `audited` o `approved` |
| Cambios rompen comportamiento silenciosamente | **Certificación de drift**: comparación línea a línea del código implementado vs. spec auditada antes del release |
| No hay rastro de quién aprobó qué | **Proveniencia de decisión humana**: todo bypass de límite de auditoría registra actor, motivo, hash de la spec y SHA del commit |

---

## Fases (el flujo de 6 pasos)

| Fase | Comando | Propósito | Gate |
|:---|:---|:---|:---|
| 0 | `poseidon run --phase 0` | Bootstrap de contexto (carga `.meta-skills/`) | — |
| 1a | `poseidon run --phase 1a` | Escribe la spec (plantilla → `specs/US-XXX.spec.md`) | Auto-check ≤120 líneas, 3–7 ACs, contratos, plan de tests |
| 1b | `poseidon run --phase 1b` | Auditoría Goldfish (LLM adversario rechaza o aprueba) | `effective_verdict: audited` o `rejected` |
| 2  | `poseidon run --phase 2`  | Ciclo TDD (tests RED → implementación GREEN) | 100% tests pasan, sin regresiones |
| 3  | `poseidon run --phase 3`  | Slice vertical ODD (Navigator observa ejecución real) | Aprobación humana obligatoria |
| 4  | `poseidon run --phase 4`  | Control de drift (certifica `no-drift` vs `drifted`) | `status: certified` |

El Navigator (usted) aprueba cada transición. El agente nunca se auto-aprueba.

---

## Qué obtiene

- **Specs auditables** — cada User Story tiene ACs, contratos, plan de tests, fuera de alcance
- **Rastro de evidencia** — manifiestos de ejecución inmutables (23 campos), overrides de auditoría, hashes encadenados
- **TDD real** — tests escritos *antes* del código; RED → GREEN verificado por fase
- **Control de drift** — certificación final de que el código coincide con la spec auditada, sin scope creep
- **Ejecución offline** — `doctor`, `status`, `clean`, `snapshot`, `workspace` funcionan sin red/LLM
- **Multi-ejecutor** — Claude Code, Codex, OpenCode, API (LiteLLM) vía misma CLI
- **Extensible** — añada skills de fase personalizadas en `.meta-skills/`

---

## User Stories certificadas (v0.16+)

| ID | Título | Estado |
|:---|:---|:---|
| US-001 | Observabilidad OTLP | ✅ certified |
| US-002 | Métricas de observabilidad | ✅ certified |
| US-003 | Dashboard y política | ✅ certified |
| US-004 | Workspace ICM | ✅ certified |
| US-005 | Métricas de dashboard | ✅ certified |
| US-006 | Status enriquecido | ✅ certified |
| US-007 | Doctor extendido | ✅ certified |
| US-008 | Catálogo de modelos OpenCode | ✅ certified |
| US-009 | Hooks de notificación | ✅ certified |
| US-010 | Contrato de eventos | ✅ certified |
| US-011 | Ejecución de política | ✅ certified |
| US-012 | Manifiesto de evidencias | ✅ certified |
| US-013 | Sidecar de checks declarativo | ✅ certified |
| US-014 | Proveniencia de decisión humana | ✅ certified |
| US-015 | Doctor de postura de seguridad | ✅ certified |
| US-016 | Snapshots/Diff de workspace | ✅ certified |

---

## Comandos

```bash
poseidon run --phase 1a --spec specs/US-XXX.spec.md   # Escribe spec
poseidon run --phase 1b --spec specs/US-XXX.spec.md   # Audita spec
poseidon run --phase 2 --spec specs/US-XXX.spec.md    # Ciclo TDD
poseidon run --phase 4 --spec specs/US-XXX.spec.md    # Certifica drift

poseidon doctor [--strict] [--security]               # Health check del entorno
poseidon status                                       # Status de specs, audits, drifts
poseidon snapshot create <paths>                      # Snapshot local content-addressed
poseidon snapshot list                                # Lista snapshots
poseidon snapshot diff <id> [--content]               # Diff offline
poseidon workspace init|export|check                  # Espejo ICM/Obsidian
poseidon clean [--apply]                              # Archiva audits/scratch antiguos
poseidon config init                                  # Wizard de config.yaml
poseidon models list|check                            # Catálogo de modelos
poseidon checks verify <spec>                         # Verifica sidecar .checks.yaml
```

---

## Arquitectura

```
src/poseidon/
├── main.py              # CLI Typer (1500+ líneas)
├── core.py              # Orquestador PhaseRunner
├── doctor.py            # Health checks offline (US-007, US-015)
├── snapshots.py         # Snapshots locales (US-016)
├── workspace.py         # Espejo ICM/Obsidian (US-004)
├── evidence.py          # Manifestos de ejecución, overrides (US-010, US-012, US-014)
├── checks.py            # Sidecar declarativo (US-013)
├── config_manager.py    # Config v2, roles, policies
├── status.py            # Status read-only (US-006)
├── model_catalog.py     # Validación de modelos (US-008)
├── delegator.py         # Ejecución delegada
├── metrics.py           # Métricas OTel (US-005)
└── shared_kernel/       # Tipos, utils, exceptions, console
```

---

## Requisitos

- Python 3.10+
- [uv](https://github.com/astral-sh/uv) (recomendado) o pip
- Un ejecutor de IA: Claude Code, Codex, OpenCode, o clave API LiteLLM

---

## Licencia

MIT — vea [LICENSE](LICENSE).

---

## Contribuyendo

Issues y PRs bienvenidos. Vea [CONTRIBUTING.md](CONTRIBUTING.md) para guías de desarrollo, convenciones de commit y el flujo Keel Nav.