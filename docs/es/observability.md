# Observabilidad

[English](../observability.md) · [Español](observability.md) · [Português](../pt/observability.md)

JSONL logging, OTLP traces y OTLP métricas son opt-ins independientes:

<img src="../assets/diagrams/es/observability.svg" alt="Destinos de observabilidad: diario JSONL, trazas OTLP, métricas OTLP, políticas solo de auditoría y alertas de terminal" width="100%">

```bash
export POSEIDON_LOG_JSON=1
export POSEIDON_OTLP_ENDPOINT=http://localhost:4318/v1/traces          # opcional
export POSEIDON_OTLP_METRICS_ENDPOINT=http://localhost:4318/v1/metrics # opcional
pip install "poseidon-agent[otlp]"  # solo necesario para export OTLP
```

Los logs van a `.poseidon/logs/poseidon.log.jsonl`. Con endpoint de trace, Poseidon bufferiza los eventos correlacionados de la ejecución y hace flush en el estado terminal con presupuesto de 5s y un reintento. Con endpoint de métricas, exporta duración de fase, contadores de outcome, y uso de tokens/costo LiteLLM una vez, también con presupuesto independiente de 5s. Fallos de export nunca cambian el resultado de la fase. Executores locales no emiten métricas de token o costo. En ejecuciones con Antigravity, `llm_response` incluye un campo aditivo `step_count` calculado desde eventos `step_update`; cuando un CLI local excede el timeout tras escribir un artefacto válido, Poseidon emite `artifact_adopted_after_timeout` una vez superada la validación semántica.

## Trazas CLI crudas opt-in (`POSEIDON_TRACE=1`)

Capture trazas NDJSON redactadas de ejecuciones CLI locales de forma independiente de `POSEIDON_LOG_JSON`:

```bash
export POSEIDON_TRACE=1
```

Las trazas se escriben atómicamente en `.poseidon/traces/<run_id>.jsonl` (incluyendo salida parcial en timeout). El scrubbing de secretos es best-effort (`redact_sensitive` más limpieza por patrones reemplazando claves PEM, tokens Bearer, prefijos comunes de API keys y asignaciones sensibles por `[REDACTED]`), y cada archivo tiene un tope de `256 KiB` (`262144` bytes) con marcador `trace_truncated` al truncar. Un fallo al escribir trazas nunca altera el resultado de la fase.

Una fase 1a exitosa también genera `docs/observability/grafana-dashboard.json` con ocho paneles Prometheus importables. Vea `examples/observability/README.md` para stack local Collector/Prometheus/Grafana e instrucciones de import. Políticas opcionales en `config.yaml` se evalúan una vez contra el evento terminal:

```yaml
version: "1.0.0"
policies:
  - id: deny-herdr
    when: "executor == 'herdr'"
    action: deny       # allow | deny
```

La primera regla que coincide emite un `policy_decision` correlacionado con evidencia a los sinks habilitados. `deny` es solo auditoría: registra la decisión pero nunca bloquea o cambia una fase.

## Notificaciones de terminal (opcional)

Reciba una alerta cuando una ejecución de fase termina en vez de hacer polling:

```bash
export POSEIDON_NOTIFY_DESKTOP=1
export POSEIDON_NOTIFY_WEBHOOK_URL=https://hooks.example/poseidon
```

Cada canal habilitado envía como máximo una alerta por ejecución iniciada, en éxito o fallo; fallos de validación antes del inicio no envían. Notificaciones desktop usan PowerShell en Windows, `osascript` en macOS y `notify-send` en Linux. El webhook recibe un JSON POST con `event`, `status`, `phase`, `phase_id`, `run_id`, `attempt`, `executor`, `model` y `error_type`, con timeout de 5s y sin reintentos.

Notificaciones son best-effort e independientes: fallo de canal se loggea como evento sanitizado y nunca cambia resultado de fase, artifact o código de salida. Corren tras evaluación de política, export de métricas, flush de trace y limpieza de contexto. Configuración es solo vía entorno; `config.yaml` inalterado.
