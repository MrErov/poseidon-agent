# Uso

[English](../usage.md) · [Español](../es/usage.md) · [Português](usage.md)

Execute Poseidon na raiz do seu projeto (arquivos locais em `.meta-skills/` têm prioridade por arquivo; quando ausentes, o Poseidon usa suas skills canônicas empacotadas como fallback). Estes exemplos usam sua assinatura existente:

```bash
poseidon run --phase 00-context-bootstrap --executor claude-code
poseidon run --phase 1a --spec specs/US-001.md --context docs/context/api.md --executor claude-code
poseidon run --phase 1b --spec specs/US-001.md --context docs/context/api.md --executor codex
poseidon run --phase 1a --spec specs/US-001.md --executor antigravity --model gemini-4-neon-high
```

Com o executor API, passe um modelo LiteLLM:

```bash
poseidon run --phase 1a --spec specs/US-001.md --model nvidia_nim/<modelo-disponivel>
```

`antigravity` aceita IDs de modelos do `agy` (por exemplo `gemini-4-neon-high` ou `claude-sonnet-5-5-medium`) via `--model` ou um `model` no nível da role; sem modelo, `agy` usa seu default.

## Padrões inteligentes & wizard interativo

`--spec` e `--role` são opcionais:

```bash
poseidon run --phase 1b
```

- Quando `specs/` contém exatamente um `*.spec.md`, Poseidon o usa e imprime `ℹ️ Auto-detected spec: specs/US-002.spec.md`.
- A role é resolvida de `--role`, depois `phase_roles`, depois `default_role` em `config.yaml`, e finalmente `tester`.
- `poseidon run` sem argumentos ou com `-i` abre um wizard para fase, spec e role.
- `poseidon status` mostra as fases, a role padrão, o `status · audits=N/3 · drift=verdict · audit=ok|missing|invalid` de cada spec, e se JSONL, traces e métricas estão habilitados, sem imprimir valores de endpoint. `audit=ok` indica evidência de auditoria histórica válida, `audit=missing` um relatório ausente e `audit=invalid` metadados, caminho, rodada, relatório ou veredicto inválidos. Use `poseidon status --json` (e `--spec PATH` opcional) ou `poseidon run --phase <fase> --json` (estritamente não interativo; JSON canônico schema v1 em `stdout` e progresso Rich em `stderr`; adicione `--verify-only` na Fase `2` para verificar `test_command` e gerar `.tdd.<N>.md` sem invocar um segundo LLM) para harnesses externos (veja [harness-contract.md](../harness-contract.md) e a skill driver canônica [skills/poseidon-harness-driver/SKILL.md](../../skills/poseidon-harness-driver/SKILL.md)).
- Quando `--context` é omitido, a Fase 1b pré-carrega deterministicamente `audit_round` e os `docs/context/*.md` referenciados, e a Fase 4 pré-carrega `drift_round`, o relatório `goldfish_audit` confinado e um inventário limitado de `write_scope`. Passar `--context` explicitamente sempre prevalece. Execute `poseidon audit --preflight --spec <path>` para validar uma spec offline (zero LLM, zero rodadas) antes de auditar.
- Configure timeouts de CLI locais em `config.yaml` com `cli_timeout_seconds` no nível raiz ou `timeout_seconds` por role, e habilite traces CLI brutos sanitizados com `POSEIDON_TRACE=1`.

## Comandos para power-users

```bash
# Health do ambiente: skills, config, binários de executor, dependências,
# sintaxe de URL OTLP, permissões de workspace e resíduo local
poseidon doctor

# Roteamento de modelos: veja qual modelo trata cada fase
poseidon models list

# Valide IDs de modelos de role OpenCode, Herdr e agent (JSON para automação)
poseidon models check
poseidon models check --json

# Reconfigure executor (Claude Code/Codex/OpenCode/Antigravity/API) e modelos interativamente
poseidon config init

# Configuração mínima não interativa (sem bloco herdr) + diretório specs/
poseidon config init --minimal --executor claude-code

# Grave uma configuração global de fallback em ~/.poseidon/config.yaml (adicione --strict para scope_gate: enforce + evidence_mode: enforce)
poseidon config init --global --minimal --executor antigravity --strict

# Registro MCP: veja todo servidor MCP através dos seus agents
poseidon mcp list

# Copie um servidor MCP de um agent para outro (merge seguro, nada deletado)
poseidon mcp sync graphify --from opencode --to claude

# Execute o servidor MCP stdio somente leitura para clientes MCP externos
poseidon mcp serve --workspace .

# Execute o portao offline deterministico para CI/PR (exit 0/1/2)
poseidon ci check --json

# Retome uma fase falhada em vez de pagar de novo (executor API)
poseidon run --phase 1a --spec specs/US-001.md --resume

# Execute uma auditoria cega Goldfish (Fase 1b) sem --context nem --resume (JSON canônico opcional)
poseidon audit --spec specs/US-001.spec.md --json

# Registre aprovação humana do Navigator (audited -> approved) ou observação ODD offline
poseidon approve --spec specs/US-001.spec.md --approved-by "Navigator" --reason "Revisado" --json
poseidon observe --spec specs/US-001.spec.md --verdict approved --observed-by "Navigator" --notes "Smoke ok" --json

# Verificar sidecar declarativo (.checks.yaml) contra manifestos de evidência
poseidon checks verify specs/US-001.spec.md --json

# Imprimir em stdout a skill driver empacotada para harnesses externos (somente leitura)
poseidon skill print

# Retome um terminal Herdr após um crash (Fase 1b não pode ser retomada)
poseidon run --phase 2 --executor herdr --resume t19
```

`poseidon models check` lê `config.yaml` e o diretório de agents OpenCode, roda apenas `opencode models`, e não escreve nada. Sai com `0` quando toda referência é válida, `1` para entradas inválidas ou ilegíveis, e `2` quando o catálogo ou config não podem ser lidos.

Sessões são salvas em `.poseidon/sessions/` após cada chamada API bem-sucedida, então um timeout ou queda de rede não custa nada na retentativa.

## Textual TUI

```bash
poseidon tui
```

<img src="../assets/tui.png" alt="Poseidon Agent TUI: seis fases Keel Nav, configuração de execução e output ao vivo" width="100%">

Selecione uma fase, preencha **Spec Path** / **Context Path**, pressione **Ctrl+R** para rodar em background worker, **Ctrl+X** para cancelar, **Ctrl+Q** para sair. Output é encaminhado para o `RichLog` sem bloquear a interface.

O layout adapta ao tamanho do terminal:

- **72+ colunas:** sidebar de fase e painel de output lado a lado.
- **40–71 colunas:** sidebar colapsa em seletor de fase acima dos inputs.
- **Abaixo de 40 colunas ou 12 linhas:** aviso de tamanho mínimo substitui o workspace.

Um spinner e status simbólico (`● Ready`, `✓ Completed`, `! Cancelled`, `✗ Error`) mostram o que o app está fazendo, e toda cor vem de tokens de tema Textual então temas light e dark ficam legíveis.
