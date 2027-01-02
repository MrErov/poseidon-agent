# Uso

[English](../usage.md) · [Español](usage.md) · [Português](../pt/usage.md)

Ejecute Poseidon desde la raíz de su proyecto (los archivos locales en `.meta-skills/` tienen prioridad por archivo; si faltan, Poseidon usa sus skills canónicas empaquetadas como fallback). Estos ejemplos usan su suscripción existente:

```bash
poseidon run --phase 00-context-bootstrap --executor claude-code
poseidon run --phase 1a --spec specs/US-001.md --context docs/context/api.md --executor claude-code
poseidon run --phase 1b --spec specs/US-001.md --context docs/context/api.md --executor codex
poseidon run --phase 1a --spec specs/US-001.md --executor antigravity --model gemini-4-neon-high
```

Con el executor API, pase un modelo LiteLLM:

```bash
poseidon run --phase 1a --spec specs/US-001.md --model nvidia_nim/<modelo-disponible>
```

`antigravity` acepta IDs de modelos de `agy` (por ejemplo `gemini-4-neon-high` o `claude-sonnet-5-5-medium`) mediante `--model` o un `model` a nivel de role; sin modelo, `agy` usa su default.

## Padrões inteligentes & wizard interactivo

`--spec` y `--role` son opcionales:

```bash
poseidon run --phase 1b
```

- Cuando `specs/` contiene exactamente un `*.spec.md`, Poseidon lo usa e imprime `ℹ️ Auto-detected spec: specs/US-002.spec.md`.
- El role se resuelve de `--role`, luego `phase_roles`, luego `default_role` en `config.yaml`, y finalmente `tester`.
- `poseidon run` sin argumentos o con `-i` abre un wizard para fase, spec y role.
- `poseidon status` muestra las fases, el role por defecto, el `status · audits=N/3 · drift=verdict · audit=ok|missing|invalid` de cada spec, y si JSONL, traces y métricas están habilitados, sin imprimir valores de endpoint. `audit=ok` indica evidencia de auditoría histórica válida, `audit=missing` un reporte ausente y `audit=invalid` metadatos, ruta, ronda, reporte o veredicto inválidos. Use `poseidon status --json` (y `--spec PATH` opcional) o `poseidon run --phase <fase> --json` (estrictamente no interactivo; JSON canónico schema v1 en `stdout` y progreso Rich en `stderr`; agregue `--verify-only` en Fase `2` para verificar `test_command` y generar `.tdd.<N>.md` sin invocar un segundo LLM) para harnesses externos (ver [harness-contract.md](../harness-contract.md) y la skill driver canónica [skills/poseidon-harness-driver/SKILL.md](../../skills/poseidon-harness-driver/SKILL.md)).
- Cuando se omite `--context`, la Fase 1b pre-carga determinísticamente `audit_round` y los `docs/context/*.md` referenciados, y la Fase 4 pre-carga `drift_round`, el reporte `goldfish_audit` confinado y un inventario acotado de `write_scope`. Pasar `--context` explícitamente siempre tiene prioridad. Ejecute `poseidon audit --preflight --spec <path>` para validar una spec offline (cero LLM, cero rondas) antes de auditar.
- Configure timeouts de CLI locales en `config.yaml` con `cli_timeout_seconds` a nivel raíz o `timeout_seconds` por rol, y habilite trazas CLI crudas redactadas con `POSEIDON_TRACE=1`.

## Comandos para power-users

```bash
# Health del entorno: skills, config, binarios de executor, dependencias,
# sintaxis de URL OTLP, permisos de workspace y residuo local
poseidon doctor

# Enrutamiento de modelos: vea qué modelo maneja cada fase
poseidon models list

# Valide IDs de modelos de role OpenCode, Herdr y agent (JSON para automatización)
poseidon models check
poseidon models check --json

# Reconfigure executor (Claude Code/Codex/OpenCode/Antigravity/API) y modelos interactivamente
poseidon config init

# Configuración mínima no interactiva (sin bloque herdr) + directorio specs/
poseidon config init --minimal --executor claude-code

# Escriba una configuración global de fallback en ~/.poseidon/config.yaml (agregue --strict para scope_gate: enforce + evidence_mode: enforce)
poseidon config init --global --minimal --executor antigravity --strict

# Registro MCP: vea todo servidor MCP a través de sus agents
poseidon mcp list

# Copie un servidor MCP de un agent a otro (merge seguro, nada borrado)
poseidon mcp sync graphify --from opencode --to claude

# Ejecute el servidor MCP stdio de solo lectura para clientes MCP externos
poseidon mcp serve --workspace .

# Ejecute la compuerta offline determinista para CI/PR (exit 0/1/2)
poseidon ci check --json

# Retome una fase fallada en vez de pagar de nuevo (executor API)
poseidon run --phase 1a --spec specs/US-001.md --resume

# Ejecute una auditoría ciega Goldfish (Fase 1b) sin --context ni --resume (JSON canónico opcional)
poseidon audit --spec specs/US-001.spec.md --json

# Registre aprobación humana del Navigator (audited -> approved) u observación ODD offline
poseidon approve --spec specs/US-001.spec.md --approved-by "Navigator" --reason "Revisado" --json
poseidon observe --spec specs/US-001.spec.md --verdict approved --observed-by "Navigator" --notes "Smoke ok" --json

# Verificar sidecar declarativo (.checks.yaml) contra manifiestos de evidencia
poseidon checks verify specs/US-001.spec.md --json

# Imprimir en stdout la skill driver empaquetada para harnesses externos (solo lectura)
poseidon skill print

# Retome un terminal Herdr tras un crash (Fase 1b no se puede retomar)
poseidon run --phase 2 --executor herdr --resume t19
```

`poseidon models check` lee `config.yaml` y el directorio de agents OpenCode, ejecuta solo `opencode models`, y no escribe nada. Sale con `0` cuando toda referencia es válida, `1` para entradas inválidas o ilegibles, y `2` cuando el catálogo o config no pueden leerse.

Las sesiones se guardan en `.poseidon/sessions/` tras cada llamada API exitosa, así que un timeout o caída de red no cuesta nada en el reintento.

## Textual TUI

```bash
poseidon tui
```

<img src="../assets/tui.png" alt="Poseidon Agent TUI: seis fases Keel Nav, configuración de ejecución y output en vivo" width="100%">

Seleccione una fase, rellene **Spec Path** / **Context Path**, pulse **Ctrl+R** para correr en background worker, **Ctrl+X** para cancelar, **Ctrl+Q** para salir. Output se reenvía al `RichLog` sin bloquear la interfaz.

El layout se adapta al tamaño del terminal:

- **72+ columnas:** sidebar de fase y panel de output lado a lado.
- **40–71 columnas:** la sidebar colapsa en selector de fase sobre los inputs.
- **Por debajo de 40 columnas o 12 filas:** aviso de tamaño mínimo reemplaza el workspace.

Un spinner y status simbólico (`● Ready`, `✓ Completed`, `! Cancelled`, `✗ Error`) muestran lo que la app está haciendo, y todo color viene de tokens de tema Textual así que temas light y dark se mantienen legibles.
