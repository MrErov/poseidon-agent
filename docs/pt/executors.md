# Executores

[English](../executors.md) · [Español](../es/executors.md) · [Português](executors.md)

Poseidon roda fases através de seis executores intercambiáveis. Escolha um por execução com `--executor`, ou vincule a uma role em `config.yaml`.

<img src="../assets/diagrams/pt/executor-architecture.svg" alt="O motor de execução do Poseidon conectado a LiteLLM API, Claude Code, Codex, OpenCode e Herdr" width="100%">

| Agent | CLI / Flag | O que você obtém |
|-------|-----------|--------------|
| **LiteLLM API** | `--executor api --model <model>` | 100+ provedores (NVIDIA NIM, OpenAI, Anthropic, DeepSeek…), `temperature=0.0` determinístico, **resume de sessão** — falha de rede nunca re-gasta tokens |
| **Claude Code** | `--executor claude-code` | Prompt via stdin, `claude -p --output-format text`, usa sua assinatura existente |
| **Codex** | `--executor codex` | Prompt via stdin, `codex exec -`, usa sua assinatura existente |
| **OpenCode** | `--executor opencode` | Prompt via stdin, `opencode run`, `--auto` aprova permissões |
| **Antigravity** | `--executor antigravity [--model <model>]` | Prompt via stdin como `stream-json`, `agy --input-format stream-json --output-format stream-json --disable-slash-commands`, usa sua assinatura Google AI Pro; modelo opcional por role ou `--model` |
| **Herdr runtime** | `--executor herdr` | Roda qualquer agent acima dentro de um **terminal persistente**: resume de sessão, posse de artefato, timeouts por fase, `--resume t19` |

```bash
# API — determinístico e resumível
poseidon run --phase 1b --spec specs/US-001.md --model nvidia_nim/nemotron-3-ultra

# CLIs locais — traga sua própria assinatura
poseidon run --phase 1b --spec specs/US-001.md --executor claude-code
poseidon run --phase 2  --spec specs/US-001.md --executor codex
poseidon run --phase 0  --executor opencode
poseidon run --phase 1b --spec specs/US-001.md --executor antigravity --model gemini-4-neon-high

# Herdr — um terminal que sobrevive a crashes e timeouts
poseidon run --phase 1b --spec specs/US-001.md --executor herdr
```

`--model` é obrigatório com `--executor api`; executores locais gerenciam sua própria auth. Subprocessos de fase usam `shell=False`, erros controlados e timeouts configuráveis com precedência `roles.<r>.timeout_seconds > cli_timeout_seconds > 300.0` segundos; comandos de notificação usam timeout de 5s. Se uma CLI local exceder o timeout, o Poseidon encerra primeiro a árvore de processos e adota fail-closed um artefato recém-gravado e válido (emitindo `artifact_adopted_after_timeout` após validação semântica) sem retentar; artefatos ausentes, antigos ou inválidos continuam gerando erro de timeout. Sobrescreva binários com `POSEIDON_CLAUDE_CODE_BIN`, `POSEIDON_CODEX_BIN`, `POSEIDON_OPENCODE_BIN` ou `POSEIDON_ANTIGRAVITY_BIN`.

**Antigravity (`antigravity` / `agy`):** Poseidon resolve `agy` de um mapping explícito, `POSEIDON_ANTIGRAVITY_BIN`, `PATH` ou `~/.gemini/bin/agy` (`agy.exe` no Windows) e passa sempre `--disable-slash-commands` para prompts determinísticos. Prompts são escritos no stdin como uma linha NDJSON `{"event":"user","message":{"content":...}}`, então nunca entram no argv. `agy` emite eventos NDJSON; Poseidon lê o último evento `result` e exige `status: SUCCESS` com um `response` string. Adicione `--model` (ou um `model` de role como `gemini-4-neon-high` ou `claude-sonnet-5-5-medium`, fonte única de verdade do nível de effort) para escolher um modelo Antigravity; sem modelo, `agy` usa seu default. Nenhum flag de aprovação é adicionado: valem as permissões nativas do Antigravity.

<details>
<summary><strong>Avançado: Terminais persistentes Herdr</strong> — roles, timeouts, recuperação de crash</summary>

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
  agent_model: ""  # opcional; adiciona --model "<model>" quando definido
  agent_args: []   # argumentos CLI extras anexados ao comando do agent
  auto_approve: true  # adiciona --auto ao OpenCode; false para prompts manuais
  total_timeout_seconds: 3600  # deadline total; wait é check-in resumível
  progress_interval_seconds: 30  # polling de progresso a cada 30s
  phase_timeouts: {}  # deadlines por fase opcionais, ex: {'0': 14400}
  # error_markers: ["AI_APICallError", "Free usage limit"]  # override opcional
```

Precedência: flags CLI → role → `phase_roles` → defaults da API. Herdr usa uma sessão JSON-RPC 2.0 por execução sobre `hc connect`, com identidade de caller estável e validação estrita de resposta.

**Headless-in-terminal (default):** Poseidon escreve o prompt em `.poseidon/tmp/<uuid>.prompt.md`, inicia comando não-interativo com `terminal.run`, espera sair com `terminal.wait`, e recupera resposta com `terminal.read`. Arquivos de prompt sempre deletados em `finally`; `.poseidon/tmp/` é gitignored. Redirecionamento de shell mantém conteúdo de prompt fora do limite de 8191 chars de command-line do Windows. Defina `herdr.agent_model` para adicionar `--model "<model>"`; `agent_args` anexa argumentos extras. Caminhos com espaços são quotados. OpenCode também recebe `--auto` por padrão, auto-aprovando permissões não explicitamente negadas (perigoso). Defina `auto_approve: false` para requerer prompts manuais de permissão.

**Seleção de modelo:** `herdr.agent_model` tem precedência. Se vazio, Poseidon usa a `model` da role, depois um `--model` CLI explícito. Isso previne modelo vazio de cair silenciosamente em default inválido do OpenCode.

**Debug logging:** adicione `--debug` para imprimir comando exato enviado a `hc connect`, respostas JSON-RPC, ID do terminal, e comando para anexar com `hc attach <id>`. Terminais debug permanecem vivos para inspeção; nenhum `hc kill` ou `hc rm` é emitido por debug mode. Logs podem incluir conteúdo de prompt e resposta, então habilite só para troubleshooting local.

**Propriedade de artefato:** Poseidon calcula o caminho exato do relatório antes do lançamento e injeta no prompt para Herdr e executores CLI locais (`claude-code`, `codex`, `opencode`, `antigravity`). O agent escreve aquele arquivo; Poseidon lê e valida em vez de sobrescrever com stdout. Se o agent escreveu relatório inválido, Poseidon falha e deixa o arquivo intocado. CLIs locais caem em stdout apenas quando não escreveram artefato nenhum; Herdr requer o relatório.

**Interativo (experimental):** o fluxo TUI existente usa `terminal.send(wait: true)` com o **endereço real do terminal como caller**, caindo em `terminal.wait` com o mesmo endereço. Requer um agent que reporte status ao Herdr. O TUI do OpenCode pode reportar nenhum status e nenhum turno, então um agent interativo que responde e permanece aberto não pode ser aguardado confiavelmente. Use `launch: headless_in_terminal` para conclusão determinística.

**Execução headless de máquina:** `herdr.mode: headless` ainda suporta chamadas one-shot `machine.exec` com stdin base64, limitado a 600s. OpenCode usa `opencode run --format json` com stdin (sem argumento `-`).

## Troubleshooting Herdr

### Fases longas e espera resumível

Um timeout de `terminal.wait` é apenas um check-in, não prova de que o agent parou. Poseidon retoma a espera até `herdr.total_timeout_seconds` (default 3600), checando a cada `min(wait_timeout_seconds, progress_interval_seconds)` (30s default), pollando `terminal.read` e mostrando a última linha de output significativa. Deadlines por fase podem ser definidos com `phase_timeouts`, ex: `{"0": 14400, "1a": 7200}`.

Cada check-in também escaneia output recente por erros fatais de provedor (quota, auth, modelo faltando). Se um aparece antes de um artefato existir, Poseidon mata o terminal e falha com a causa em vez de esperar o deadline total. Sobrescreva os padrões built-in com `herdr.error_markers`.

Se o deadline total é atingido, o terminal permanece vivo. Reanexe ao mesmo trabalho com `poseidon run --phase 0 --role tester --resume t19`. Uma execução subsequente reusa automaticamente um terminal vivo compatível. `machine.exec` é limitado a 600s; fases longas requerem `headless_in_terminal`.

### Pré-requisitos de ambiente (B1)

No Windows, o interpretador Python rodando Poseidon deve ter nível de integridade **Medium Mandatory**. Se você vê `os error 5` ao chamar `hc connect`, cheque `icacls <caminho-projeto>` e `whoami /groups`: um projeto marcado `Mandatory Label\Low Mandatory Level` roda Python em Low IL e não pode abrir o named pipe Medium-IL do Herdr. Use Python fora do diretório Low-IL ou rode `icacls ".venv" "/setintegritylevel" "(OI)(CI)M" "/T"` (funciona sem admin).

O modelo OpenCode deve existir no catálogo mostrado por `opencode models`. O default `nvidia/nvidia/moonshotai/kimi-k3.1-pro` não existe; use `nvidia/nvidia/nemotron-3-ultra-550b-a55b` ou passe um `herdr.agent_model` válido. Um `agent_model` vazio deixa a seleção de modelo para a configuração default do OpenCode, então um modelo default inválido ainda pode falhar.

### Receita verificada headless-in-terminal

```text
terminal.run  line='opencode run --model "<model>" < "<prompt_file>"'
terminal.wait timeout=300  → {"ended":true,"exit_code":0,"reason":"exit"}
terminal.read lines=300    → how=history complete=True → agent output
```

Herdr entrega input colado após ~3s de terminal quieto (ou até 60s enquanto draft ativo). Uma interface interativa rodando não é evidência de falha; Herdr distingue o **turno do agent** do **tempo de vida do processo**.

- `hc ls --all` — lista terminais vivos e finalizados, incluindo códigos de saída.
- `hc attach tN` — anexa a terminal vivo para inspecionar prompts ou diálogos de permissão.
- `hc read tN` — lê output atual sem anexar.
- `hc get tN` — mostra estado do terminal e último status reportado.
- `hc kill tN` — para terminal preservando seu registro para inspeção.
- `hc rm tN` — remove registro de terminal depois que não precisa mais.

Quando OpenCode pausa para permissões de leitura de arquivo ou comando, anexe com `hc attach tN`, revise a ação exata, e responda naquele terminal. Poseidon não auto-aprova essas requisições.

**Ctrl+C não mata um terminal Herdr.** Só fecha o cliente. O agent permanece vivo no `herdr-core` e pode ser recuperado com `hc attach`. Um timeout é check-in, não prova de que o agent parou; inspecione `reason` e `status` antes de assumir falha.

Erros de timeout no modo persistente incluem endereço do terminal e dicas de `attach`/`read`/`kill`. `reason: message` significa outro terminal enviou mensagem ao seu agent; `reason: not_started` significa nenhum turno de agent começou. Um `read` completado com `how: stitched` é normal para TUI full-screen.

</details>
