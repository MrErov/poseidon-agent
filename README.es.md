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
| Nada sobrevive a la sesión | **Artefacts atómicos + logs JSONL**: cada fase escribe un archivo que puede diffear, revisar y retomar |
| Usted queda atrapado en un proveedor | **Traiga su propio executor**: Claude Code, Codex, OpenCode, o 100+ modelos vía LiteLLM |

> **Poseidon no reemplaza al Navigator — hace que la intención del Navigator sea ejecutable y verificable.**

---

## Para quién es esto

- Ingenieros usando Claude Code, Codex u OpenCode en código que necesita rastro de revisión.
- Equipos que quieren TDD forzado por la herramienta, no por disciplina.
- Cualquiera que tenga que explicar, semanas después, por qué un cambio de IA fue aceptado.

---

## Cuatro Pilares

| Pilar | Descripción |
|--------|-------------|
| **🎯 Motor de 6 Fases Guiado** (Keel Nav Nativo) | Bootstrap de Contexto → Escritor de Spec → Auditoria Goldfish → TDD Estricto → Slice Vertical ODD → Control de Drift. Cada fase con gates por transiciones determinísticas. |
| **🧠 Memoria Cognitiva de 3 Capas** | Memoria fría en disco, una memoria caliente fresca por ejecución, y contexto inyectado solo donde pertenece — sin deriva de contexto entre turnos. |
| **🛡️ Humano en el Loop** | El gatekeeper bloquea trabajo no aprobado; artefactos y veredictos mantienen cada decisión inspecionable. El humano mantiene el mando. |
| **🔌 Tu agente, tu plan** | Ejecuta el mismo flujo vía Claude Code, Codex, OpenCode, LiteLLM o un terminal Herdr persistente. |

---

## Arquitectura

```mermaid
graph LR
    UI["CLI / TUI"] --> Runner["PhaseRunner<br/>(orquestador fino)"]
    Runner --> SM["SpecStateMachine<br/>frontmatter · gates · writes atómicos"]
    Runner --> PB["PromptBuilder<br/>memoria fría · contexto · Graphify"]
    Runner --> EE["ExecutionEngine"]
    EE --> API["LiteLLM / NVIDIA NIM"]
    EE --> CLI["Claude Code · Codex · OpenCode"]
    EE --> HERDR["Herdr (JSON-RPC 2.0)"]
    API --> ART["Artefacts + Spec status"]
    CLI --> ART
    HERDR --> ART
    ART --> SM
```

### Ecosistema

| Componente | Responsabilidad |
|-----------|----------------|
| **[Keel Nav](https://github.com/MrErov/keel-nav)** | Define las fases, templates, gates y convenciones que componen la Memoria Fría. |
| **Poseidon Agent** | Resuelve fases, aísla memoria, delega inferencia, guarda artefactos y fuerza la máquina de estados. |
| **NVIDIA NIM o CLIs locales** | Ejecutan inferencia vía LiteLLM o Claude Code, Codex y OpenCode. |
| **Graphify MCP** | Opcionalmente inyecta contexto dinámico de grafo de código en Fases 1a y 1b. |

---

## Instalación

### Requisitos

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recomendado) o `pip`
- Una suscripción de codificación con IA con un CLI instalado: [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://github.com/openai/codex) u [OpenCode](https://opencode.ai)
- O, si prefiere pay-per-token: una clave API para LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

### Instale desde fuente

```bash
uv venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv/Scripts/Activate.ps1
uv pip install -e .
```

### Credenciales

**Los ejecutores de suscripción no necesitan clave.** Poseidon hace shell out a `claude`, `codex` u `opencode`, y cada CLI usa el login y plan que ya tiene.

Solo el executor API necesita clave. Cree un archivo `.env` con su credencial de proveedor (Graphify es opcional):

```dotenv
NVIDIA_NIM_API_KEY=...
# GRAPHIFY_MCP_URL=https://api.graphify.com/mcp
```

### Binario standalone

Si no quiere usar Python, descargue el ejecutable de la [página de releases](https://github.com/MrErov/poseidon-agent/releases/latest):

- `poseidon.exe` — Windows (un instalador Inno Setup, `poseidon-agent-setup.exe`, también se publica)
- `poseidon-linux-amd64` — Linux
- `poseidon-macos-arm64` — macOS

O compile localmente con PyInstaller:

```powershell
# Windows
./scripts/build_binary.ps1
```

```bash
# Linux / macOS
./scripts/build_binary.sh
```

Los ejecutables de archivo único se escriben en `dist/`.

---

## Uso

Ejecute Poseidon desde la raíz del proyecto conteniendo `.meta-skills/`. Estos ejemplos usan su suscripción existente:

```bash
poseidon run --phase 00-context-bootstrap --executor claude-code
poseidon run --phase 1a --spec specs/US-001.md --context docs/context/api.md --executor claude-code
poseidon run --phase 1b --spec specs/US-001.md --context docs/context/api.md --executor codex
```

Con el executor API, pase un modelo LiteLLM:

```bash
poseidon run --phase 1a --spec specs/US-001.md --model nvidia_nim/<modelo-disponible>
```

### Padrões inteligentes & wizard interactivo

`--spec` y `--role` son opcionales:

```bash
poseidon run --phase 1b
```

- Cuando `specs/` contiene exactamente un `*.spec.md`, Poseidon lo usa e imprime `ℹ️ Auto-detected spec: specs/US-002.spec.md`.
- El role se resuelve de `--role`, luego `phase_roles`, luego `default_role` en `config.yaml`, y finalmente `tester`.
- `poseidon run` sin argumentos o con `-i` abre un wizard para fase, spec y role.
- `poseidon status` muestra las fases, el role por defecto, el `status · audits=N/3 · drift=verdict` de cada spec, y si JSONL, traces y métricas están habilitados, sin imprimir valores de endpoint.

### Comandos para power-users

```bash
# Health del entorno: skills, config, binarios de executor, dependencias,
# sintaxis de URL OTLP, permisos de workspace y residuo local
poseidon doctor

# Enrutamiento de modelos: vea qué modelo maneja cada fase
poseidon models list

# Valide IDs de modelos de role OpenCode, Herdr y agent (JSON para automatización)
poseidon models check
poseidon models check --json

# Reconfigure executor (Claude Code/Codex/OpenCode/API) y modelos interactivamente
poseidon config init

# Registro MCP: vea todo servidor MCP a través de sus agents
poseidon mcp list

# Copie un servidor MCP de un agent a otro (merge seguro, nada borrado)
poseidon mcp sync graphify --from opencode --to claude

# Retome una fase fallada en vez de pagar de nuevo (executor API)
poseidon run --phase 1a --spec specs/US-001.md --resume

# Retome un terminal Herdr tras un crash
poseidon run --phase 1b --executor herdr --resume t19
```

`poseidon models check` lee `config.yaml` y el directorio de agents OpenCode, ejecuta solo `opencode models`, y no escribe nada. Sale con `0` cuando toda referencia es válida, `1` para entradas inválidas o ilegibles, y `2` cuando el catálogo o config no pueden leerse.

Las sesiones se guardan en `.poseidon/sessions/` tras cada llamada API exitosa, así que un timeout o caída de red no cuesta nada en el reintento.

### Observabilidad y políticas de auditoría

JSONL logging, OTLP traces y OTLP métricas son opt-ins independientes:

```bash
export POSEIDON_LOG_JSON=1
export POSEIDON_OTLP_ENDPOINT=http://localhost:4318/v1/traces          # opcional
export POSEIDON_OTLP_METRICS_ENDPOINT=http://localhost:4318/v1/metrics # opcional
pip install "poseidon-agent[otlp]"  # solo necesario para export OTLP
```

Los logs van a `.poseidon/logs/poseidon.log.jsonl`. Con endpoint de trace, Poseidon bufferiza los eventos correlacionados de la ejecución y hace flush en el estado terminal con presupuesto de 5s y un reintento. Con endpoint de métricas, exporta duración de fase, contadores de outcome, y uso de tokens/costo LiteLLM una vez, también con presupuesto independiente de 5s. Fallos de export nunca cambian el resultado de la fase. Executores locales no emiten métricas de token o costo.

Una fase 1a exitosa también genera `docs/observability/grafana-dashboard.json` con ocho paneles Prometheus importables. Vea `examples/observability/README.md` para stack local Collector/Prometheus/Grafana e instrucciones de import. Políticas opcionales en `config.yaml` se evalúan una vez contra el evento terminal:

```yaml
version: "1.0.0"
policies:
  - id: deny-herdr
    when: "executor == 'herdr'"
    action: deny       # allow | deny
```

La primera regla que coincide emite un `policy_decision` correlacionado con evidencia a los sinks habilitados. `deny` es solo auditoría: registra la decisión pero nunca bloquea o cambia una fase.

### Notificaciones de terminal (opcional)

Reciba una alerta cuando una ejecución de fase termina en vez de hacer polling:

```bash
export POSEIDON_NOTIFY_DESKTOP=1
export POSEIDON_NOTIFY_WEBHOOK_URL=https://hooks.example/poseidon
```

Cada canal habilitado envía como máximo una alerta por ejecución iniciada, en éxito o fallo; fallos de validación antes del inicio no envían. Notificaciones desktop usan PowerShell en Windows, `osascript` en macOS y `notify-send` en Linux. El webhook recibe un JSON POST con `event`, `status`, `phase`, `phase_id`, `run_id`, `attempt`, `executor`, `model` y `error_type`, con timeout de 5s y sin reintentos.

Notificaciones son best-effort e independientes: fallo de canal se loggea como evento sanitizado y nunca cambia resultado de fase, artifact o código de salida. Corren tras evaluación de política, export de métricas, flush de trace y limpieza de contexto. Configuración es solo vía entorno; `config.yaml` inalterado.

### Espejo de workspace opcional (ICM / Obsidian)

Poseidon puede espejar los artefactos que ya escribe en un workspace ICM file-only fuera del repositorio. El espejo es opt-in, no-destructivo y nunca llama modelo, servidor MCP o red; archivos canónicos permanecen byte-identicos.

```yaml
workspace:
  export: icm          # none | icm | obsidian
  root: ~/poseidon-workspace
  auto: false          # true = export tras cada fase exitosa
```

```bash
poseidon workspace init     # crea scaffold e índices
poseidon workspace export   # espeja specs, audits, drifts, contexto y templates
poseidon workspace check    # valida links, alcance y manifiesto
```

`root` debe ser absoluto (o con `~`) y fuera del repositorio. `export: obsidian` emite wikilinks calificados por ruta para vaults Obsidian; `icm` usa links Markdown relativos. `export: none` apaga la feature. Audits y drifts quedan ligados a sus specs, y solo artefactos que aún existen en el repositorio permanecen en el espejo.

### Agents & executores

Poseidon ejecuta fases a través de cinco executores intercambiables. Elija uno por run con `--executor`, o vincúlelo a un role en `config.yaml`.

| Agent | CLI / Flag | Qué obtiene |
|-------|-----------|--------------|
| **LiteLLM API** | `--executor api --model <model>` | 100+ proveedores (NVIDIA NIM, OpenAI, Anthropic, DeepSeek…), `temperature=0.0` determinístico, **resume de sesión** — fallo de red nunca re-gasta tokens |
| **Claude Code** | `--executor claude-code` | Prompt via stdin, `claude -p --output-format text`, usa su suscripción existente |
| **Codex** | `--executor codex` | Prompt via stdin, `codex exec -`, usa su suscripción existente |
| **OpenCode** | `--executor opencode` | Prompt via stdin, `opencode run`, `--auto` aprueba permisos |
| **Herdr runtime** | `--executor herdr` | Ejecuta cualquier agent arriba dentro de un **terminal persistente**: resume de sesión, posesión de artefacto, timeouts por fase, `--resume t19` |

```bash
# API — determinístico y resumible
poseidon run --phase 1b --spec specs/US-001.md --model nvidia_nim/nemotron-3-ultra

# CLIs locales — traiga su propia suscripción
poseidon run --phase 1b --spec specs/US-001.md --executor claude-code
poseidon run --phase 2  --spec specs/US-001.md --executor codex
poseidon run --phase 0  --executor opencode

# Herdr — un terminal que sobrevive a crashes y timeouts
poseidon run --phase 1b --spec specs/US-001.md --executor herdr
```

`--model` es obligatorio con `--executor api`; executores locales gestionan su propia auth. Subprocessos de fase usan `shell=False`, timeout de 300s y errores controlados; comandos de notificación usan timeout de 5s. Sobrescriba binarios con `POSEIDON_CLAUDE_CODE_BIN`, `POSEIDON_CODEX_BIN` o `POSEIDON_OPENCODE_BIN`.

<details>
<summary><strong>Avanzado: Terminales persistentes Herdr</strong> — roles, timeouts, recuperación de crash</summary>

### Roles de agent & Herdr

```yaml
version: 2
default_role: tester
roles:
  architect: { executor: api, model: nvidia_nim/moonshotai/kimi-k2-instruct }
  tester:    { executor: opencode, model: nvidia/nvidia/nemotron-3-ultra-550b-a55b, runtime: herdr, name_prefix: poseidon-tester }
phase_roles:
  0: architect
  1a: architect
  1b: tester
  2: tester
  3: tester
  4: architect
herdr:
  executable: hc
  wait_timeout_seconds: 900
  read_lines: 1000
  keep: true
  outlive_parent: true
  mode: persistent  # persistent | headless
  launch: headless_in_terminal  # interactive | headless_in_terminal
  agent_model: ""  # opcional; añade --model "<model>" cuando definido
  agent_args: []   # argumentos CLI extra anexados al comando del agent
  auto_approve: true  # añade --auto a OpenCode; false para prompts manuales
  total_timeout_seconds: 3600  # deadline total; wait es check-in resumible
  progress_interval_seconds: 30  # polling de progreso cada 30s
  phase_timeouts: {}  # deadlines por fase opcionales, ej: {'0': 14400}
  # error_markers: ["AI_APICallError", "Free usage limit"]  # override opcional
```

Precedencia: flags CLI → role → `phase_roles` → defaults de API. Herdr usa una sesión JSON-RPC 2.0 por run sobre `hc connect`, con identidad de caller estable y validación estricta de respuesta.

**Headless-in-terminal (default):** Poseidon escribe el prompt en `.poseidon/tmp/<uuid>.prompt.md`, inicia comando no-interactivo con `terminal.run`, espera a que salga con `terminal.wait`, y recupera la respuesta con `terminal.read`. Archivos de prompt siempre borrados en `finally`; `.poseidon/tmp/` es gitignored. Redirección de shell mantiene contenido de prompt fuera del límite de 8191 chars de command-line de Windows. Defina `herdr.agent_model` para añadir `--model "<model>"`; `agent_args` anexa argumentos extra. Rutas con espacios se quotean. OpenCode también recibe `--auto` por defecto, auto-aprobando permisos no explícitamente negados (peligroso). Defina `auto_approve: false` para requerir prompts manuales de permiso.

**Selección de modelo:** `herdr.agent_model` tiene precedencia. Si vacío, Poseidon usa la `model` del role, luego un `--model` CLI explícito. Esto previene modelo vacío de caer silenciosamente en default inválido de OpenCode.

**Debug logging:** añada `--debug` para imprimir comando exacto enviado a `hc connect`, respuestas JSON-RPC, ID del terminal, y comando para anexar con `hc attach <id>`. Terminales debug permanecen vivos para inspección; ningún `hc kill` o `hc rm` emitido por debug mode. Logs pueden incluir contenido de prompt y respuesta, así que habilite solo para troubleshooting local.

**Propiedad de artefacto:** Poseidon calcula la ruta exacta del reporte antes del lanzamiento e inyecta en el prompt para Herdr y executores CLI locales (`claude-code`, `codex`, `opencode`). El agent escribe ese archivo; Poseidon lee y valida en vez de sobrescribir con stdout. Si el agent escribió reporte inválido, Poseidon falla y deja el archivo intacto. CLIs locales caen a stdout solo cuando no escribieron artefacto alguno; Herdr requiere el reporte.

**Interactivo (experimental):** el flujo TUI existente usa `terminal.send(wait: true)` con la **dirección real del terminal como caller**, cayendo a `terminal.wait` con la misma dirección. Requiere un agent que reporte status a Herdr. El TUI de OpenCode puede reportar ningún status y ningún turno, así que un agent interactivo que responde y permanece abierto no puede ser aguardado confiablemente. Use `launch: headless_in_terminal` para completación determinística.

**Ejecución headless de máquina:** `herdr.mode: headless` aún soporta llamadas one-shot `machine.exec` con stdin base64, limitadas a 600s. OpenCode usa `opencode run --format json` con stdin (sin argumento `-`).

### Troubleshooting Herdr

#### Fases largas y espera resumible

Un timeout de `terminal.wait` es solo un check-in, no prueba de que el agent paró. Poseidon retoma la espera hasta `herdr.total_timeout_seconds` (default 3600), chequeando cada `min(wait_timeout_seconds, progress_interval_seconds)` (30s default), poleando `terminal.read` y mostrando la última línea de output significativa. Deadlines por fase pueden definirse con `phase_timeouts`, ej: `{"0": 14400, "1a": 7200}`.

Cada check-in también escanea output reciente por errores fatales de proveedor (cuota, auth, modelo faltante). Si uno aparece antes de que exista un artefacto, Poseidon mata el terminal y falla con la causa en vez de esperar el deadline total. Sobrescriba los patrones built-in con `herdr.error_markers`.

Si se alcanza el deadline total, el terminal permanece vivo. Reanexe al mismo trabajo con `poseidon run --phase 0 --role tester --resume t19`. Una ejecución subsiguiente reusa automáticamente un terminal vivo compatible. `machine.exec` está limitado a 600s; fases largas requieren `headless_in_terminal`.

#### Pré-requisitos de entorno (B1)

En Windows, el intérprete Python corriendo Poseidon debe tener nivel de integridad **Medium Mandatory**. Si ve `os error 5` al llamar `hc connect`, chequee `icacls <ruta-proyecto>` y `whoami /groups`: un proyecto marcado `Mandatory Label\Low Mandatory Level` corre Python en Low IL y no puede abrir el named pipe Medium-IL de Herdr. Use Python fuera del directorio Low-IL o ejecute `icacls ".venv" "/setintegritylevel" "(OI)(CI)M" "/T"` (funciona sin admin).

El modelo OpenCode debe existir en el catálogo mostrado por `opencode models`. El default `nvidia/nvidia/moonshotai/kimi-k3.1-pro` no existe; use `nvidia/nvidia/nemotron-3-ultra-550b-a55b` o pase un `herdr.agent_model` válido. Un `agent_model` vacío deja la selección de modelo a la configuración default de OpenCode, así que un modelo default inválido aún puede fallar.

#### Receta verificada headless-in-terminal

```text
terminal.run  line='opencode run --model "<model>" < "<prompt_file>"'
terminal.wait timeout=300  → {"ended":true,"exit_code":0,"reason":"exit"}
terminal.read lines=300    → how=history complete=True → agent output
```

Herdr entrega input pegado tras ~3s de terminal quieto (o hasta 60s mientras draft activo). Una interfaz interactiva corriendo no es evidencia de fallo; Herdr distingue el **turno del agent** de la **vida del proceso**.

- `hc ls --all` — lista terminales vivos y terminados, incluyendo códigos de salida.
- `hc attach tN` — anexa a terminal vivo para inspeccionar prompts o diálogos de permiso.
- `hc read tN` — lee output actual sin anexar.
- `hc get tN` — muestra estado del terminal y último status reportado.
- `hc kill tN` — para terminal preservando su registro para inspección.
- `hc rm tN` — elimina registro de terminal cuando ya no lo necesita.

Cuando OpenCode pausa para permisos de lectura de archivo o comando, anexe con `hc attach tN`, revise la acción exacta, y responda en ese terminal. Poseidon no auto-aprueba esas peticiones.

**Ctrl+C no mata un terminal Herdr.** Solo cierra el cliente. El agent permanece vivo en `herdr-core` y puede recuperarse con `hc attach`. Un timeout es check-in, no prueba de que el agent paró; inspeccione `reason` y `status` antes de asumir fallo.

Errores de timeout en modo persistente incluyen dirección del terminal y pistas de `attach`/`read`/`kill`. `reason: message` significa otro terminal envió mensaje a su agent; `reason: not_started` significa ningún turno de agent empezó. Un `read` completado con `how: stitched` es normal para TUI full-screen.

</details>

### Textual TUI

```bash
poseidon tui
```

<img src="docs/assets/tui.png" alt="Poseidon Agent TUI: seis fases Keel Nav, configuración de ejecución y output en vivo" width="100%">

Seleccione una fase, rellene **Spec Path** / **Context Path**, pulse **Ctrl+R** para correr en background worker, **Ctrl+X** para cancelar, **Ctrl+Q** para salir. Output se reenvía al `RichLog` sin bloquear la interfaz.

El layout se adapta al tamaño del terminal:

- **72+ columnas:** sidebar de fase y panel de output lado a lado.
- **40–71 columnas:** la sidebar colapsa en selector de fase sobre los inputs.
- **Por debajo de 40 columnas o 12 filas:** aviso de tamaño mínimo reemplaza el workspace.

Un spinner y status simbólico (`● Ready`, `✓ Completed`, `! Cancelled`, `✗ Error`) muestran lo que la app está haciendo, y todo color viene de tokens de tema Textual así que temas light y dark se mantienen legibles.

---

## Cómo Funciona

### Modelo de memoria

- **Memoria Fría:** instrucciones resueltas de `.meta-skills/` usando alias de fase o nombre exacto de archivo; fases pertenecen al proyecto objetivo, no a Poseidon.
- **Memoria Caliente:** nueva lista de mensajes para cada llamada, sin historial previo.
- **Contexto:** el contenido de `--context` se inyecta antes de `--spec` en la Memoria Caliente.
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
| `2` | Solo consola |
| `3` | `specs/<nombre>.observation.md` |
| `4` | `specs/<nombre>.drift.<N>.md` |

Escrituras son atómicas (temp file + `os.replace`). Veredictos vienen solo del frontmatter del reporte via `yaml.safe_load`; texto libre se ignora.

### Máquina de estados de la spec

Transiciones válidas: `draft → audited → {approved, observed} → certified`. Saltos ilegales levantan `IllegalTransitionError`. Fase 2 requiere `audited` o `approved` antes de cualquier llamada de inferencia.

---

## Desarrollo

```bash
uv pip install -e ".[dev]"
uv run pytest
uv run ruff check .
```

Este repositorio incluye un directorio `.meta-skills/` funcional, así que un clone fresco puede correr cada fase sin copiar templates de Keel Nav.

---

## Changelog Destacados

- **v4.7.0 — Provisioning de OpenCode y Graphify autenticado:** handshake MCP autenticado de Graphify, `provision plan` de solo lectura y `provision apply` local con backups, skills canónicas empaquetadas en los binarios standalone y corrección del título de Goldfish.
- **v4.6.0 — Gobernanza auditable y control del workspace:** eventos versionados, policy enforcement por etapas, manifiestos de evidencia SHA-256, checks sidecar, procedencia de overrides humanos, security doctor, snapshots y rollback selectivo, Poseidon Lens, gates de integridad de artefactos y CI reproducible.
- **v4.5.0 — Notificaciones y CLI checks:** alertas desktop/webhook opt-in en ejecuciones terminales, `poseidon models check`, `status` enriquecido y cobertura extendida de `doctor`.
- **v4.4.0 — Métricas reales de observabilidad:** métricas de run OTLP one-shot, paneles Prometheus live, tokens/costo LiteLLM, y stack Grafana local verificada.
- **v4.3.0 — Observabilidad end-to-end:** export OTLP correlacionado, dashboards Grafana automáticos, y decisiones de política YAML auditables.

Vea [CHANGELOG.md](CHANGELOG.md) para el historial completo, incluyendo la línea 3.x.

---

## Soporte

- [Contributing](CONTRIBUTING.md) — setup de desarrollo, reglas básicas, y cómo mapear un cambio a una fase Keel Nav.
- [Security policy](SECURITY.md) — versiones soportadas, reporte privado de vulnerabilidades, y superficie de ataque local.
- [Issues](https://github.com/MrErov/poseidon-agent/issues) — bugs y pedidos de feature, con formulario para cada uno.

**Si Poseidon le salvó de un bad merge, [star el repositorio](https://github.com/MrErov/poseidon-agent/stargazers).** Stars ayudan a otros ingenieros a encontrarlo.

---

## Licencia

Licencia MIT. Vea [LICENSE](LICENSE).