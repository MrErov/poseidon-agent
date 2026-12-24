# Executores

[English](../executors.md) · [Español](executors.md) · [Português](../pt/executors.md)

Poseidon ejecuta fases a través de seis executores intercambiables. Elija uno por run con `--executor`, o vincúlelo a un role en `config.yaml`.

<img src="../assets/diagrams/es/executor-architecture.svg" alt="El motor de ejecución de Poseidon conectado a LiteLLM API, Claude Code, Codex, OpenCode y Herdr" width="100%">

| Agent | CLI / Flag | Qué obtiene |
|-------|-----------|--------------|
| **LiteLLM API** | `--executor api --model <model>` | 100+ proveedores (NVIDIA NIM, OpenAI, Anthropic, DeepSeek…), `temperature=0.0` determinístico, **resume de sesión** — fallo de red nunca re-gasta tokens |
| **Claude Code** | `--executor claude-code` | Prompt via stdin, `claude -p --output-format text`, usa su suscripción existente |
| **Codex** | `--executor codex` | Prompt via stdin, `codex exec -`, usa su suscripción existente |
| **OpenCode** | `--executor opencode` | Prompt via stdin, `opencode run`, `--auto` aprueba permisos |
| **Antigravity** | `--executor antigravity [--model <model>]` | Prompt via stdin como `stream-json`, `agy --input-format stream-json --output-format stream-json --disable-slash-commands`, usa su suscripción Google AI Pro; modelo opcional por role o `--model` |
| **Herdr runtime** | `--executor herdr` | Ejecuta cualquier agent arriba dentro de un **terminal persistente**: resume de sesión, posesión de artefacto, timeouts por fase, `--resume t19` |

```bash
# API — determinístico y resumible
poseidon run --phase 1b --spec specs/US-001.md --model nvidia_nim/nemotron-3-ultra

# CLIs locales — traiga su propia suscripción
poseidon run --phase 1b --spec specs/US-001.md --executor claude-code
poseidon run --phase 2  --spec specs/US-001.md --executor codex
poseidon run --phase 0  --executor opencode
poseidon run --phase 1b --spec specs/US-001.md --executor antigravity --model gemini-4-neon-high

# Herdr — un terminal que sobrevive a crashes y timeouts
poseidon run --phase 1b --spec specs/US-001.md --executor herdr
```

`--model` es obligatorio con `--executor api`; executores locales gestionan su propia auth. Los subprocesos de fase usan `shell=False`, errores controlados y timeouts configurables con precedencia `roles.<r>.timeout_seconds > cli_timeout_seconds > 300.0` segundos; los comandos de notificación usan timeout de 5s. Si un CLI local excede el timeout, Poseidon mata primero el árbol de procesos y adopta fail-closed un artefacto recién escrito y válido (emitiendo `artifact_adopted_after_timeout` tras validar semánticamente) sin reintentar; si falta, es antiguo o inválido, lanza error de timeout. Sobrescriba binarios con `POSEIDON_CLAUDE_CODE_BIN`, `POSEIDON_CODEX_BIN`, `POSEIDON_OPENCODE_BIN` o `POSEIDON_ANTIGRAVITY_BIN`.

**Antigravity (`antigravity` / `agy`):** Poseidon resuelve `agy` desde un mapping explícito, `POSEIDON_ANTIGRAVITY_BIN`, `PATH` o `~/.gemini/bin/agy` (`agy.exe` en Windows) y pasa siempre `--disable-slash-commands` para mantener prompts deterministas. Los prompts se escriben en stdin como una línea NDJSON `{"event":"user","message":{"content":...}}`, así que nunca entran en argv. `agy` emite eventos NDJSON; Poseidon lee el último evento `result` y exige `status: SUCCESS` con un `response` string. Añada `--model` (o un `model` de role como `gemini-4-neon-high` o `claude-sonnet-5-5-medium`, única fuente de verdad del nivel de effort) para elegir un modelo de Antigravity; sin modelo, `agy` usa su default. No se añaden flags de aprobación: aplican los permisos nativos de Antigravity.

<details>
<summary><strong>Avanzado: Terminales persistentes Herdr</strong> — roles, timeouts, recuperación de crash</summary>

## Roles de agent & Herdr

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

**Propiedad de artefacto:** Poseidon calcula la ruta exacta del reporte antes del lanzamiento e inyecta en el prompt para Herdr y executores CLI locales (`claude-code`, `codex`, `opencode`, `antigravity`). El agent escribe ese archivo; Poseidon lee y valida en vez de sobrescribir con stdout. Si el agent escribió reporte inválido, Poseidon falla y deja el archivo intacto. CLIs locales caen a stdout solo cuando no escribieron artefacto alguno; Herdr requiere el reporte.

**Interactivo (experimental):** el flujo TUI existente usa `terminal.send(wait: true)` con la **dirección real del terminal como caller**, cayendo a `terminal.wait` con la misma dirección. Requiere un agent que reporte status a Herdr. El TUI de OpenCode puede reportar ningún status y ningún turno, así que un agent interactivo que responde y permanece abierto no puede ser aguardado confiablemente. Use `launch: headless_in_terminal` para completación determinística.

**Ejecución headless de máquina:** `herdr.mode: headless` aún soporta llamadas one-shot `machine.exec` con stdin base64, limitadas a 600s. OpenCode usa `opencode run --format json` con stdin (sin argumento `-`).

## Troubleshooting Herdr

### Fases largas y espera resumible

Un timeout de `terminal.wait` es solo un check-in, no prueba de que el agent paró. Poseidon retoma la espera hasta `herdr.total_timeout_seconds` (default 3600), chequeando cada `min(wait_timeout_seconds, progress_interval_seconds)` (30s default), poleando `terminal.read` y mostrando la última línea de output significativa. Deadlines por fase pueden definirse con `phase_timeouts`, ej: `{"0": 14400, "1a": 7200}`.

Cada check-in también escanea output reciente por errores fatales de proveedor (cuota, auth, modelo faltante). Si uno aparece antes de que exista un artefacto, Poseidon mata el terminal y falla con la causa en vez de esperar el deadline total. Sobrescriba los patrones built-in con `herdr.error_markers`.

Si se alcanza el deadline total, el terminal permanece vivo. Reanexe al mismo trabajo con `poseidon run --phase 0 --role tester --resume t19`. Una ejecución subsiguiente reusa automáticamente un terminal vivo compatible. `machine.exec` está limitado a 600s; fases largas requieren `headless_in_terminal`.

### Pré-requisitos de entorno (B1)

En Windows, el intérprete Python corriendo Poseidon debe tener nivel de integridad **Medium Mandatory**. Si ve `os error 5` al llamar `hc connect`, chequee `icacls <ruta-proyecto>` y `whoami /groups`: un proyecto marcado `Mandatory Label\Low Mandatory Level` corre Python en Low IL y no puede abrir el named pipe Medium-IL de Herdr. Use Python fuera del directorio Low-IL o ejecute `icacls ".venv" "/setintegritylevel" "(OI)(CI)M" "/T"` (funciona sin admin).

El modelo OpenCode debe existir en el catálogo mostrado por `opencode models`. El default `nvidia/nvidia/moonshotai/kimi-k3.1-pro` no existe; use `nvidia/nvidia/nemotron-3-ultra-550b-a55b` o pase un `herdr.agent_model` válido. Un `agent_model` vacío deja la selección de modelo a la configuración default de OpenCode, así que un modelo default inválido aún puede fallar.

### Receta verificada headless-in-terminal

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
