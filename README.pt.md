<div align="center">
  <img src="docs/assets/logo.png" alt="Poseidon Agent com lanterna e tridente" width="150">
  <h1>🔱 Poseidon Agent</h1>
  <p><strong>Coloque Claude Code, Codex ou OpenCode dentro de um fluxo de trabalho de 6 fases com gates.</strong></p>
  <p>Agentes de IA auditáveis com memória isolada, gates determinísticos, TDD estrito e controle de drift — no plano que você já paga.</p>
  <p>
    <a href="https://github.com/MrErov/poseidon-agent/releases/latest">
      <img alt="Release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml">
      <img alt="Build Status" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main" />
    </a>
    <img alt="Roda no Claude Code, Codex e OpenCode" src="https://img.shields.io/badge/runs%20on-Claude%20Code%20%7C%20Codex%20%7C%20OpenCode-blueviolet.svg" />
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
    <strong>Português</strong> ·
    <a href="./README.es.md">Español</a>
</p>

<img src="docs/assets/demo.gif" alt="Gravação do terminal: poseidon demo executa os gates reais offline e a Fase 2 permanece bloqueada até que a spec seja auditada" width="100%">

Poseidon é o motor de execução determinístico para o protocolo **[Keel Nav](https://github.com/MrErov/keel-nav)**. Ele transforma um mapa guiado em software auditável: isola memória, delega inferência, persiste artefatos e impõe transições de estado — o Navigator mantém o controle de cada passo.

---

## Início Rápido

**Use o plano de IA que você já tem.** Poseidon conduz Claude Code, Codex ou OpenCode através de seis fases com gates; nunca pede sua própria chave de API.

```bash
# 1. Instale (Python 3.10+). Ainda não está no PyPI, então instale do Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"
# Sem Python? Baixe um binário standalone dos Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Adicione os templates de fases ao seu projeto
#    Copie .meta-skills/ deste repositório para a raiz do seu projeto.

# 3. Escolha como as fases rodam
poseidon config init
#   Claude Code → sua assinatura do Claude
#   Codex       → sua assinatura do ChatGPT
#   OpenCode    → seu provedor configurado
#   Chave API   → LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

# 4. Verifique e execute
poseidon doctor
poseidon run -i
# Artefatos vão para specs/.
```

**Veja um gate rejeitar uma spec em segundos** — offline, sem config, sem chave de API:

```bash
poseidon demo
```

**Quer ver funcionando primeiro?** Clone e inspecione as seis fases sem config ou chave de API:

```bash
git clone --depth 1 https://github.com/MrErov/poseidon-agent
cd poseidon-agent
uv sync
uv run poseidon status
```

**Execução única** com qualquer CLI local:

```bash
poseidon run --phase 1a --executor claude-code   # ou codex / opencode
```

**Prefere uma chave API?** Escolha **"API key via LiteLLM"** no wizard, depois defina a chave do provedor no `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` mostra o roteamento; `poseidon models check` valida IDs de modelos do OpenCode contra o catálogo local `opencode models`. O caminho API suporta 100+ provedores via LiteLLM.

> O diretório `.meta-skills/` contém os templates de fases que o Poseidon resolve contra seu projeto. Eles são definidos pelo [Keel Nav](https://github.com/MrErov/keel-nav), e **este repositório envia uma cópia completa**, então um clone fresco pode rodar `poseidon status` e ver todas as seis fases como `ready`.

---

## Por que Poseidon?

Agentes de codificação com IA são rápidos em produzir código e fracos em provar que está correto. Poseidon transforma a sessão em um pipeline controlado:

| Falha comum | O que o Poseidon faz |
|:---|:---|
| Contexto deriva conforme o chat cresce | **Memória de 3 camadas**: memória fria imutável em disco, memória quente fresca por execução, contexto e dados de grafo injetados apenas onde necessário |
| O agente diz "pronto" e você tem que confiar | **Evidência, não auto-relato**: veredictos são parseados do frontmatter de auditoria; texto livre é ignorado |
| Testes são deletados para deixar o build verde | **Gates rígidos**: Fase 2 se recusa a iniciar até que a spec seja `audited` ou `approved` |
| Nada sobrevive à sessão | **Artefatos atômicos + logs JSONL**: cada fase escreve um arquivo que você pode diffar, revisar e retomar |
| Você fica preso a um fornecedor | **Traga seu próprio executor**: Claude Code, Codex, OpenCode, ou 100+ modelos via LiteLLM |

> **Poseidon não substitui o Navigator — ele torna a intenção do Navigator executável e verificável.**

---

## Para quem é isto?

- Engenheiros usando Claude Code, Codex ou OpenCode em código que precisa de rastro de revisão.
- Times que querem TDD forçado pela ferramenta, não por disciplina.
- Qualquer um que precise explicar, semanas depois, por que uma mudança de IA foi aceita.

---

## Quatro Pilares

| Pilar | Descrição |
|--------|-------------|
| **🎯 Motor de 6 Fases Guiado** (Keel Nav Nativo) | Bootstrap de Contexto → Escritor de Spec → Auditoria Goldfish → TDD Estrito → Slice Vertical ODD → Controle de Drift. Cada fase com gates por transições determinísticas. |
| **🧠 Memória Cognitiva de 3 Camadas** | Memória fria em disco, uma memória quente fresca por execução, e contexto injetado apenas onde pertence — sem deriva de contexto entre turnos. |
| **🛡️ Humano no Loop** | O gatekeeper bloqueia trabalho não aprovado; artefatos e veredictos mantêm cada decisão inspecionável. O humano mantém o comando. |
| **🔌 Seu agente, seu plano** | Rode o mesmo fluxo via Claude Code, Codex, OpenCode, LiteLLM ou um terminal Herdr persistente. |

---

## Arquitetura

```mermaid
graph LR
    UI["CLI / TUI"] --> Runner["PhaseRunner<br/>(orquestrador fino)"]
    Runner --> SM["SpecStateMachine<br/>frontmatter · gates · writes atômicos"]
    Runner --> PB["PromptBuilder<br/>memória fria · contexto · Graphify"]
    Runner --> EE["ExecutionEngine"]
    EE --> API["LiteLLM / NVIDIA NIM"]
    EE --> CLI["Claude Code · Codex · OpenCode"]
    EE --> HERDR["Herdr (JSON-RPC 2.0)"]
    API --> ART["Artefatos + Status da Spec"]
    CLI --> ART
    HERDR --> ART
    ART --> SM
```

### Ecossistema

| Componente | Responsabilidade |
|-----------|----------------|
| **[Keel Nav](https://github.com/MrErov/keel-nav)** | Define as fases, templates, gates e convenções que compõem a Memória Fria. |
| **Poseidon Agent** | Resolve fases, isola memória, delega inferência, salva artefatos e força a máquina de estados. |
| **NVIDIA NIM ou CLIs locais** | Executam inferência via LiteLLM ou Claude Code, Codex e OpenCode. |
| **Graphify MCP** | Opcionalmente injeta contexto dinâmico de grafo de código nas Fases 1a e 1b. |

---

## Instalação

### Requisitos

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recomendado) ou `pip`
- Uma assinatura de codificação com IA com um CLI instalado: [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://github.com/openai/codex) ou [OpenCode](https://opencode.ai)
- Ou, se preferir pay-per-token: uma chave API para LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

### Instale do fonte

```bash
uv venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv/Scripts/Activate.ps1
uv pip install -e .
```

### Credenciais

**Executores de assinatura não precisam de chave.** Poseidon faz shell out para `claude`, `codex` ou `opencode`, e cada CLI usa o login e plano que você já tem.

Apenas o executor API precisa de chave. Crie um arquivo `.env` com sua credencial de provedor (Graphify é opcional):

```dotenv
NVIDIA_NIM_API_KEY=...
# GRAPHIFY_MCP_URL=https://api.graphify.com/mcp
```

### Binário standalone

Se você não quiser usar Python, baixe o executável da [página de releases](https://github.com/MrErov/poseidon-agent/releases/latest):

- `poseidon.exe` — Windows (um instalador Inno Setup, `poseidon-agent-setup.exe`, também é publicado)
- `poseidon-linux-amd64` — Linux
- `poseidon-macos-arm64` — macOS

Ou compile localmente com PyInstaller:

```powershell
# Windows
./scripts/build_binary.ps1
```

```bash
# Linux / macOS
./scripts/build_binary.sh
```

Os executáveis de arquivo único são escritos em `dist/`.

---

## Uso

Execute Poseidon na raiz do projeto contendo `.meta-skills/`. Estes exemplos usam sua assinatura existente:

```bash
poseidon run --phase 00-context-bootstrap --executor claude-code
poseidon run --phase 1a --spec specs/US-001.md --context docs/context/api.md --executor claude-code
poseidon run --phase 1b --spec specs/US-001.md --context docs/context/api.md --executor codex
```

Com o executor API, passe um modelo LiteLLM:

```bash
poseidon run --phase 1a --spec specs/US-001.md --model nvidia_nim/<modelo-disponivel>
```

### Padrões inteligentes & wizard interativo

`--spec` e `--role` são opcionais:

```bash
poseidon run --phase 1b
```

- Quando `specs/` contém exatamente um `*.spec.md`, Poseidon o usa e imprime `ℹ️ Auto-detected spec: specs/US-002.spec.md`.
- A role é resolvida de `--role`, depois `phase_roles`, depois `default_role` em `config.yaml`, e finalmente `tester`.
- `poseidon run` sem argumentos ou com `-i` abre um wizard para fase, spec e role.
- `poseidon status` mostra as fases, a role padrão, o `status · audits=N/3 · drift=verdict` de cada spec, e se JSONL, traces e métricas estão habilitados, sem imprimir valores de endpoint.

### Comandos para power-users

```bash
# Health do ambiente: skills, config, binários de executor, dependências,
# sintaxe de URL OTLP, permissões de workspace e resíduo local
poseidon doctor

# Roteamento de modelos: veja qual modelo trata cada fase
poseidon models list

# Valide IDs de modelos de role OpenCode, Herdr e agent (JSON para automação)
poseidon models check
poseidon models check --json

# Reconfigure executor (Claude Code/Codex/OpenCode/API) e modelos interativamente
poseidon config init

# Registro MCP: veja todo servidor MCP através dos seus agents
poseidon mcp list

# Copie um servidor MCP de um agent para outro (merge seguro, nada deletado)
poseidon mcp sync graphify --from opencode --to claude

# Retome uma fase falhada em vez de pagar de novo (executor API)
poseidon run --phase 1a --spec specs/US-001.md --resume

# Retome um terminal Herdr após um crash
poseidon run --phase 1b --executor herdr --resume t19
```

`poseidon models check` lê `config.yaml` e o diretório de agents OpenCode, roda apenas `opencode models`, e não escreve nada. Sai com `0` quando toda referência é válida, `1` para entradas inválidas ou ilegíveis, e `2` quando o catálogo ou config não podem ser lidos.

Sessões são salvas em `.poseidon/sessions/` após cada chamada API bem-sucedida, então um timeout ou queda de rede não custa nada na retentativa.

### Observabilidade e políticas de auditoria

JSONL logging, OTLP traces e OTLP métricas são opt-ins independentes:

```bash
export POSEIDON_LOG_JSON=1
export POSEIDON_OTLP_ENDPOINT=http://localhost:4318/v1/traces          # opcional
export POSEIDON_OTLP_METRICS_ENDPOINT=http://localhost:4318/v1/metrics # opcional
pip install "poseidon-agent[otlp]"  # só necessário para export OTLP
```

Logs vão para `.poseidon/logs/poseidon.log.jsonl`. Com endpoint de trace, Poseidon bufferiza os eventos correlacionados da execução e faz flush no estado terminal com orçamento de 5s e uma retentativa. Com endpoint de métricas, exporta duração da fase, contadores de outcome, e uso de tokens/custo LiteLLM uma vez, também com orçamento independente de 5s. Falhas de export nunca mudam o resultado da fase. Executores locais não emitem métricas de token ou custo.

Uma fase 1a bem-sucedida também gera `docs/observability/grafana-dashboard.json` com oito painéis Prometheus importáveis. Veja `examples/observability/README.md` para stack local Collector/Prometheus/Grafana e instruções de import. Políticas opcionais em `config.yaml` são avaliadas uma vez contra o evento terminal:

```yaml
version: "1.0.0"
policies:
  - id: deny-herdr
    when: "executor == 'herdr'"
    action: deny       # allow | deny
```

A primeira regra que casa emite um `policy_decision` correlacionado com evidência para os sinks habilitados. `deny` é apenas auditoria: registra a decisão mas nunca bloqueia ou muda uma fase.

### Notificações de terminal (opcional)

Receba um alerta quando uma execução de fase termina em vez de ficar fazendo polling:

```bash
export POSEIDON_NOTIFY_DESKTOP=1
export POSEIDON_NOTIFY_WEBHOOK_URL=https://hooks.example/poseidon
```

Cada canal habilitado envia no máximo um alerta por execução iniciada, em sucesso ou falha; falhas de validação antes do início não enviam. Notificações desktop usam PowerShell no Windows, `osascript` no macOS e `notify-send` no Linux. O webhook recebe um JSON POST com `event`, `status`, `phase`, `phase_id`, `run_id`, `attempt`, `executor`, `model` e `error_type`, com timeout de 5s e sem retentativas.

Notificações são best-effort e independentes: falha de canal é logada como evento sanitizado e nunca muda resultado de fase, artefato ou código de saída. Rodam após avaliação de política, export de métricas, flush de trace e limpeza de contexto. Configuração é só via ambiente; `config.yaml` inalterado.

### Espelho de workspace opcional (ICM / Obsidian)

Poseidon pode espelhar os artefatos que já escreve em um workspace ICM file-only fora do repositório. O espelho é opt-in, não-destrutivo e nunca chama modelo, servidor MCP ou rede; arquivos canônicos permanecem byte-identicos.

```yaml
workspace:
  export: icm          # none | icm | obsidian
  root: ~/poseidon-workspace
  auto: false          # true = export após toda fase bem-sucedida
```

```bash
poseidon workspace init     # cria scaffold e índices
poseidon workspace export   # espelha specs, audits, drifts, contexto e templates
poseidon workspace check    # valida links, alcance e manifesto
```

`root` deve ser absoluto (ou prefixado com `~`) e fora do repositório. `export: obsidian` emite wikilinks qualificados por caminho para vaults Obsidian; `icm` usa links Markdown relativos. `export: none` desliga o recurso. Audits e drifts ficam ligados às suas specs, e apenas artefatos que ainda existem no repositório permanecem no espelho.

### Agents & executores

Poseidon roda fases através de cinco executores intercambiáveis. Escolha um por execução com `--executor`, ou vincule a uma role em `config.yaml`.

| Agent | CLI / Flag | O que você obtém |
|-------|-----------|--------------|
| **LiteLLM API** | `--executor api --model <model>` | 100+ provedores (NVIDIA NIM, OpenAI, Anthropic, DeepSeek…), `temperature=0.0` determinístico, **resume de sessão** — falha de rede nunca re-gasta tokens |
| **Claude Code** | `--executor claude-code` | Prompt via stdin, `claude -p --output-format text`, usa sua assinatura existente |
| **Codex** | `--executor codex` | Prompt via stdin, `codex exec -`, usa sua assinatura existente |
| **OpenCode** | `--executor opencode` | Prompt via stdin, `opencode run`, `--auto` aprova permissões |
| **Herdr runtime** | `--executor herdr` | Roda qualquer agent acima dentro de um **terminal persistente**: resume de sessão, posse de artefato, timeouts por fase, `--resume t19` |

```bash
# API — determinístico e resumível
poseidon run --phase 1b --spec specs/US-001.md --model nvidia_nim/nemotron-3-ultra

# CLIs locais — traga sua própria assinatura
poseidon run --phase 1b --spec specs/US-001.md --executor claude-code
poseidon run --phase 2  --spec specs/US-001.md --executor codex
poseidon run --phase 0  --executor opencode

# Herdr — um terminal que sobrevive a crashes e timeouts
poseidon run --phase 1b --spec specs/US-001.md --executor herdr
```

`--model` é obrigatório com `--executor api`; executores locais gerenciam sua própria auth. Subprocessos de fase usam `shell=False`, timeout de 300s e erros controlados; comandos de notificação usam timeout de 5s. Sobrescreva binários com `POSEIDON_CLAUDE_CODE_BIN`, `POSEIDON_CODEX_BIN` ou `POSEIDON_OPENCODE_BIN`.

<details>
<summary><strong>Avançado: Terminais persistentes Herdr</strong> — roles, timeouts, recuperação de crash</summary>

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

**Propriedade de artefato:** Poseidon calcula o caminho exato do relatório antes do lançamento e injeta no prompt para Herdr e executores CLI locais (`claude-code`, `codex`, `opencode`). O agent escreve aquele arquivo; Poseidon lê e valida em vez de sobrescrever com stdout. Se o agent escreveu relatório inválido, Poseidon falha e deixa o arquivo intocado. CLIs locais caem em stdout apenas quando não escreveram artefato nenhum; Herdr requer o relatório.

**Interativo (experimental):** o fluxo TUI existente usa `terminal.send(wait: true)` com o **endereço real do terminal como caller**, caindo em `terminal.wait` com o mesmo endereço. Requer um agent que reporte status ao Herdr. O TUI do OpenCode pode reportar nenhum status e nenhum turno, então um agent interativo que responde e permanece aberto não pode ser aguardado confiavelmente. Use `launch: headless_in_terminal` para conclusão determinística.

**Execução headless de máquina:** `herdr.mode: headless` ainda suporta chamadas one-shot `machine.exec` com stdin base64, limitado a 600s. OpenCode usa `opencode run --format json` com stdin (sem argumento `-`).

### Troubleshooting Herdr

#### Fases longas e espera resumível

Um timeout de `terminal.wait` é apenas um check-in, não prova de que o agent parou. Poseidon retoma a espera até `herdr.total_timeout_seconds` (default 3600), checando a cada `min(wait_timeout_seconds, progress_interval_seconds)` (30s default), pollando `terminal.read` e mostrando a última linha de output significativa. Deadlines por fase podem ser definidos com `phase_timeouts`, ex: `{"0": 14400, "1a": 7200}`.

Cada check-in também escaneia output recente por erros fatais de provedor (quota, auth, modelo faltando). Se um aparece antes de um artefato existir, Poseidon mata o terminal e falha com a causa em vez de esperar o deadline total. Sobrescreva os padrões built-in com `herdr.error_markers`.

Se o deadline total é atingido, o terminal permanece vivo. Reanexe ao mesmo trabalho com `poseidon run --phase 0 --role tester --resume t19`. Uma execução subsequente reusa automaticamente um terminal vivo compatível. `machine.exec` é limitado a 600s; fases longas requerem `headless_in_terminal`.

#### Pré-requisitos de ambiente (B1)

No Windows, o interpretador Python rodando Poseidon deve ter nível de integridade **Medium Mandatory**. Se você vê `os error 5` ao chamar `hc connect`, cheque `icacls <caminho-projeto>` e `whoami /groups`: um projeto marcado `Mandatory Label\Low Mandatory Level` roda Python em Low IL e não pode abrir o named pipe Medium-IL do Herdr. Use Python fora do diretório Low-IL ou rode `icacls ".venv" "/setintegritylevel" "(OI)(CI)M" "/T"` (funciona sem admin).

O modelo OpenCode deve existir no catálogo mostrado por `opencode models`. O default `nvidia/nvidia/moonshotai/kimi-k3.1-pro` não existe; use `nvidia/nvidia/nemotron-3-ultra-550b-a55b` ou passe um `herdr.agent_model` válido. Um `agent_model` vazio deixa a seleção de modelo para a configuração default do OpenCode, então um modelo default inválido ainda pode falhar.

#### Receita verificada headless-in-terminal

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

### Textual TUI

```bash
poseidon tui
```

<img src="docs/assets/tui.png" alt="Poseidon Agent TUI: seis fases Keel Nav, configuração de execução e output ao vivo" width="100%">

Selecione uma fase, preencha **Spec Path** / **Context Path**, pressione **Ctrl+R** para rodar em background worker, **Ctrl+X** para cancelar, **Ctrl+Q** para sair. Output é encaminhado para o `RichLog` sem bloquear a interface.

O layout adapta ao tamanho do terminal:

- **72+ colunas:** sidebar de fase e painel de output lado a lado.
- **40–71 colunas:** sidebar colapsa em seletor de fase acima dos inputs.
- **Abaixo de 40 colunas ou 12 linhas:** aviso de tamanho mínimo substitui o workspace.

Um spinner e status simbólico (`● Ready`, `✓ Completed`, `! Cancelled`, `✗ Error`) mostram o que o app está fazendo, e toda cor vem de tokens de tema Textual então temas light e dark ficam legíveis.

---

## Como Funciona

### Modelo de memória

- **Memória Fria:** instruções resolvidas de `.meta-skills/` usando alias de fase ou nome exato de arquivo; fases pertencem ao projeto alvo, não ao Poseidon.
- **Memória Quente:** nova lista de mensagens para cada chamada, sem histórico anterior.
- **Contexto:** o conteúdo de `--context` é injetado antes de `--spec` na Memória Quente.
- **Auditoria Goldfish:** qualquer fase resolvida como `02-egm-goldfish-audit` exibe seu aviso de isolamento de memória e roda sem histórico.

### Aliases de fase

| Alias | Arquivo em `.meta-skills/` |
|-------|--------------------------|
| `0`, `00`, `context` | `00-context-bootstrap.md` |
| `1a`, `spec` | `01-sdd-spec-writer.md` |
| `1b`, `goldfish` | `02-egm-goldfish-audit.md` |
| `2`, `tdd` | `03-tdd-cycle.md` |
| `3`, `odd` | `04-odd-vertical-slice.md` |
| `4`, `drift` | `05-drift-control.md` |

Você pode também prover o nome exato do arquivo, com ou sem `.md`. Se a fase não casa com um alias, Poseidon busca um arquivo Markdown cujo nome começa com ou contém a fase. Se nenhum match, para com erro controlado.

### Artefatos automáticos

| Fase | Arquivo gerado |
|-------|----------------|
| `1a` | `specs/<nome>.spec.md` |
| `1b` | `specs/<nome>.audit.<N>.md` |
| `2` | Apenas console |
| `3` | `specs/<nome>.observation.md` |
| `4` | `specs/<nome>.drift.<N>.md` |

Escritas são atômicas (temp file + `os.replace`). Veredictos vêm só do frontmatter do relatório via `yaml.safe_load`; texto livre é ignorado.

### Máquina de estados da spec

Transições válidas: `draft → audited → {approved, observed} → certified`. Saltos ilegais levantam `IllegalTransitionError`. Fase 2 requer `audited` ou `approved` antes de qualquer chamada de inferência.

---

## Desenvolvimento

```bash
uv pip install -e ".[dev]"
uv run pytest
uv run ruff check .
```

Este repositório envia um diretório `.meta-skills/` funcional, então um clone fresco pode rodar toda fase sem copiar templates do Keel Nav.

---

## Changelog Destaques

- **v4.7.0 — Provisionamento do OpenCode e Graphify autenticado:** handshake MCP autenticado do Graphify, `provision plan` somente leitura e `provision apply` local com backups, skills canônicas empacotadas nos binários standalone e correção do título do Goldfish.
- **v4.6.0 — Governança auditável e controle do workspace:** eventos versionados, policy enforcement por estágios, manifestos de evidência SHA-256, checks sidecar, proveniência de overrides humanos, security doctor, snapshots e rollback seletivo, Poseidon Lens, gates de integridade de artefatos e CI reproduzível.
- **v4.5.0 — Notificações e CLI checks:** alertas desktop/webhook opt-in em execuções terminais, `poseidon models check`, `status` enriquecido e cobertura extendida do `doctor`.
- **v4.4.0 — Métricas reais de observabilidade:** métricas de run OTLP one-shot, painéis Prometheus live, tokens/custo LiteLLM, e stack Grafana local verificada.
- **v4.3.0 — Observabilidade end-to-end:** export OTLP correlacionado, dashboards Grafana automáticos, e decisões de política YAML auditáveis.

Veja [CHANGELOG.md](CHANGELOG.md) para o histórico completo, incluindo a linha 3.x.

---

## Suporte

- [Contributing](CONTRIBUTING.md) — setup de desenvolvimento, regras básicas, e como mapear uma mudança numa fase Keel Nav.
- [Security policy](SECURITY.md) — versões suportadas, reporte privado de vulnerabilidades, e superfície de ataque local.
- [Issues](https://github.com/MrErov/poseidon-agent/issues) — bugs e pedidos de feature, com formulário para cada um.

**Se Poseidon te salvou de um bad merge, [star o repositório](https://github.com/MrErov/poseidon-agent/stargazers).** Stars ajudam outros engenheiros a encontrá-lo.

---

## Licença

Licença MIT. Veja [LICENSE](LICENSE).