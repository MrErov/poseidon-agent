# Observabilidade

[English](../observability.md) · [Español](../es/observability.md) · [Português](observability.md)

JSONL logging, OTLP traces e OTLP métricas são opt-ins independentes:

<img src="../assets/diagrams/pt/observability.svg" alt="Destinos de observabilidade: diário JSONL, traces OTLP, métricas OTLP, políticas só de auditoria e alertas de terminal" width="100%">

```bash
export POSEIDON_LOG_JSON=1
export POSEIDON_OTLP_ENDPOINT=http://localhost:4318/v1/traces          # opcional
export POSEIDON_OTLP_METRICS_ENDPOINT=http://localhost:4318/v1/metrics # opcional
pip install "poseidon-agent[otlp]"  # só necessário para export OTLP
```

Logs vão para `.poseidon/logs/poseidon.log.jsonl`. Com endpoint de trace, Poseidon bufferiza os eventos correlacionados da execução e faz flush no estado terminal com orçamento de 5s e uma retentativa. Com endpoint de métricas, exporta duração da fase, contadores de outcome, e uso de tokens/custo LiteLLM uma vez, também com orçamento independente de 5s. Falhas de export nunca mudam o resultado da fase. Executores locais não emitem métricas de token ou custo. Em execuções com Antigravity, `llm_response` inclui um campo aditivo `step_count` calculado a partir de eventos `step_update`; quando uma CLI local atinge o timeout após gravar um artefato válido, o Poseidon emite `artifact_adopted_after_timeout` depois que a validação semântica passa.

## Traces CLI brutos opt-in (`POSEIDON_TRACE=1`)

Capture traces NDJSON sanitizados de execuções CLI locais independentemente de `POSEIDON_LOG_JSON`:

```bash
export POSEIDON_TRACE=1
```

Os traces são gravados atomicamente em `.poseidon/traces/<run_id>.jsonl` (incluindo saída parcial em timeout). O scrubbing de segredos é best-effort (`redact_sensitive` mais limpeza por padrões substituindo chaves PEM, tokens Bearer, prefixos comuns de API keys e atribuições sensíveis por `[REDACTED]`), e cada arquivo tem limite de `256 KiB` (`262144` bytes) com marcador `trace_truncated` quando truncado. Falhas ao gravar traces nunca alteram o resultado da fase.

Uma fase 1a bem-sucedida também gera `docs/observability/grafana-dashboard.json` com oito painéis Prometheus importáveis. Veja `examples/observability/README.md` para stack local Collector/Prometheus/Grafana e instruções de import. Políticas opcionais em `config.yaml` são avaliadas uma vez contra o evento terminal:

```yaml
version: "1.0.0"
policies:
  - id: deny-herdr
    when: "executor == 'herdr'"
    action: deny       # allow | deny
```

A primeira regra que casa emite um `policy_decision` correlacionado com evidência para os sinks habilitados. `deny` é apenas auditoria: registra a decisão mas nunca bloqueia ou muda uma fase.

## Notificações de terminal (opcional)

Receba um alerta quando uma execução de fase termina em vez de ficar fazendo polling:

```bash
export POSEIDON_NOTIFY_DESKTOP=1
export POSEIDON_NOTIFY_WEBHOOK_URL=https://hooks.example/poseidon
```

Cada canal habilitado envia no máximo um alerta por execução iniciada, em sucesso ou falha; falhas de validação antes do início não enviam. Notificações desktop usam PowerShell no Windows, `osascript` no macOS e `notify-send` no Linux. O webhook recebe um JSON POST com `event`, `status`, `phase`, `phase_id`, `run_id`, `attempt`, `executor`, `model` e `error_type`, com timeout de 5s e sem retentativas.

Notificações são best-effort e independentes: falha de canal é logada como evento sanitizado e nunca muda resultado de fase, artefato ou código de saída. Rodam após avaliação de política, export de métricas, flush de trace e limpeza de contexto. Configuração é só via ambiente; `config.yaml` inalterado.
