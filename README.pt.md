<a id="top"></a>

<div align="center">

<img src="docs/assets/logo.png" width="180" alt="Poseidon Agent — Poseidon segurando uma lanterna dourada e um tridente sobre o mar escuro" />

<h1>Poseidon Agent</h1>

<p><strong>O CLI determinístico de governança por fases para o agente de programação que você já usa.</strong></p>

<p>
  <a href="https://pypi.org/project/poseidon-agent/"><img alt="Versão no PyPI" src="https://img.shields.io/pypi/v/poseidon-agent?style=for-the-badge&labelColor=061321&color=E0B354" /></a>
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest"><img alt="Última release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver&style=for-the-badge&labelColor=061321&color=E0B354" /></a>
  <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml"><img alt="Status do CI" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main&label=CI&style=for-the-badge&labelColor=061321&color=4CC9F0" /></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-2E6E92?style=for-the-badge&labelColor=061321" />
  <a href="LICENSE"><img alt="Licença MIT" src="https://img.shields.io/badge/license-MIT-2E6E92?style=for-the-badge&labelColor=061321" /></a>
</p>

<p>
  <a href="https://poseidon-agent.apposters.com/"><strong>Site</strong></a> &bull;
  <a href="docs/pt/quickstart.md"><strong>Início rápido</strong></a> &bull;
  <a href="docs/pt/usage.md"><strong>Docs</strong></a> &bull;
  <a href="docs/harness-contract.md"><strong>Contrato de harness</strong></a> &bull;
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest"><strong>Releases</strong></a>
</p>

<p>
  <a href="./README.md">English</a> ·
  <a href="./README.es.md">Español</a> ·
  <strong>Português</strong>
</p>

<br/>

<p>
  Seu agente escreve código antes que alguém audite a spec — e não deixa trilha verificável do que passou.<br/>
  <strong>O Poseidon conduz Claude Code, Codex, OpenCode ou Antigravity por seis fases fixas e bloqueia o TDD antes de chamar um modelo até que uma auditoria cega aceite a spec.</strong>
</p>

<p>
  <sub><strong>Status: Alpha (v4.8.0)</strong>, em desenvolvimento ativo · CLI local auto-hospedado; não é um serviço hospedado, um sandbox de SO nem um substituto para o seu agente de programação.</sub>
</p>

<br/>

<p>
  <strong>Claude Code</strong> &nbsp;·&nbsp;
  <strong>Codex</strong> &nbsp;·&nbsp;
  <strong>OpenCode</strong> &nbsp;·&nbsp;
  <strong>Antigravity</strong> &nbsp;·&nbsp;
  <strong>LiteLLM (API)</strong> &nbsp;·&nbsp;
  <strong>Herdr</strong>
</p>

<sub>Reutiliza o login do seu CLI · Mais <code>poseidon mcp serve</code> somente leitura e <code>poseidon ci check</code> offline em <code>main</code> · <a href="docs/pt/executors.md">comparar executores →</a></sub>

</div>

<br/>

## Veja o portão em ação

<div align="center">
  <img src="docs/assets/demo.gif" alt="Gravação de terminal do poseidon demo: uma spec em rascunho é escrita, a auditoria cega a rejeita, dois portões bloqueiam a Fase 2 e 0 linhas de código são escritas." width="100%" />
  <p><sub><code>poseidon demo</code> executa o runner de fases, a máquina de estados, o parser de vereditos e os portões reais offline com um modelo stub — sem config, sem rede nem chave de API · <a href="docs/assets/demo.svg">Versão SVG estática</a></sub></p>
</div>

```text
$ poseidon demo
...
1 spec written
1 audit rejected
2 gates blocked
0 lines of code written
```

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Quando NÃO usar o Poseidon

- **Edições rápidas de um único arquivo:** use Claude Code, Codex, OpenCode ou Antigravity diretamente — o fluxo por fases só vai atrasar você.
- **Protótipos descartáveis:** se você não vai revisar nem manter o resultado, um portão de auditoria cega adiciona fricção sem retorno.
- **Equipes sem revisão humana da spec:** o Poseidon assume um Navigator que revisa achados e aprova a spec antes da implementação.
- **Necessidade de sandbox de sistema operacional:** o Poseidon isola contexto e verifica o escopo de escrita pós-execução; não é um container nem um sandbox de SO.

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Início rápido

Requer **Python 3.10+** e um CLI local de programação (Claude Code, Codex, OpenCode ou Antigravity) ou credenciais de provedor LiteLLM. Instale do PyPI com `uv` ou baixe um binário independente em [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

```bash
# 1. Instale (somente CLI local — sem extra)
uv tool install poseidon-agent
# Ou inclua [api] se usar o executor `api` (LiteLLM) / configuração padrão do `provision`:
uv tool install "poseidon-agent[api]"

# 2. Teste o portão offline: sem config, sem rede, sem chave de API
poseidon demo

# 3a. Configuração mínima para CLI local (cria config.yaml + specs/; adicione --strict para portões em enforce ou --global para ~/.poseidon/config.yaml)
cd path/to/your-project
poseidon config init --minimal --executor claude-code --strict   # ou codex, opencode, antigravity, api
poseidon doctor

# 3b. Ou configuração completa local para OpenCode / `api` (cria config.yaml, opencode.json, .meta-skills/)
poseidon provision plan
poseidon provision apply --apply
```

Omita `--apply` em `provision apply` para simular, execute `poseidon config init` sem `--minimal` para o assistente interativo ou sobrescreva o executor em uma execução com `--executor`. O `poseidon doctor` verifica os pré-requisitos do executor configurado. Continue com o [Guia de início rápido](docs/pt/quickstart.md) e a [Instalação](docs/pt/installation.md).

**Credenciais:** Os executores locais (`claude-code`, `codex`, `opencode`, `antigravity`) reutilizam o login do próprio CLI — o Poseidon não pede chave própria (`antigravity` chama `agy` de `PATH`, `~/.gemini/bin/agy(.exe)` ou `POSEIDON_ANTIGRAVITY_BIN` com sua assinatura Google AI Pro). O executor `api` usa LiteLLM (extra `[api]`) e uma chave de provedor no `.env` (por exemplo `NVIDIA_NIM_API_KEY`); passe `--model` para sobrescrever a rota. Veja [Executores](docs/pt/executors.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Onde ele se encaixa

| Abordagem | Ideal para | O que o Poseidon adiciona |
| :--- | :--- | :--- |
| **CLIs diretos de programação** | Edições pontuais e exploração rápida | Fases fixas, artefatos salvos e um portão de auditoria cega quando você precisa de trilha de revisão |
| **Orquestradores de agentes e frameworks LLM** | Construir ou hospedar runtimes multiagente | Um CLI local de governança em volta de agentes existentes — não um runtime hospedado nem um SDK |
| **Métodos SDD / TDD** | Definir um fluxo de equipe no papel | Templates de fases + parsing determinístico de vereditos no frontmatter e portões, deixando [10 lacunas metodológicas abertas](docs/known-limitations.md) (de 11 documentadas) nas skills e ao seu critério |

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Funcionalidades

### Seis fases, um portão rígido

<div align="center">
  <img src="docs/assets/diagrams/pt/phase-gate.svg" alt="As seis fases do Poseidon: 0 Contexto, 1a Spec, 1b Auditoria Goldfish, 2 TDD estrito, 3 ODD Vertical Slice e 4 Controle de drift. Um portão destacado bloqueia a Fase 2 até que a spec seja auditada ou aprovada." width="100%" />
</div>

O Poseidon implementa o protocolo [Keel Nav](https://github.com/MrErov/keel-nav): `.meta-skills/` guarda os prompts das fases, e você é o **Navigator**, que aprova specs e observações.

| Fase | Propósito | Portão / Artefato |
| :--- | :--- | :--- |
| **`0` Contexto** | Mapeia contextos delimitados e convenções do repo | Docs de contexto em `docs/context/` (não cria artefato em `specs/`) |
| **`1a` Spec** | Escreve uma spec delimitada com `write_scope` e plano de testes | `specs/<US>.spec.md` atômico (`status: draft`) |
| **`1b` Auditoria Goldfish** | Revisão cega da spec sem histórico de chat anterior | `specs/<US>.audit.<N>.md` — **deve passar antes da Fase 2** |
| **`2` TDD estrito** | Vermelho-verde-refatoração dentro de `write_scope` | Bloqueada pela máquina de estados até `audited` / `approved` (ou `implemented` na reentrada) |
| **`3` ODD Vertical Slice** | Conecta uma fatia vertical real para observação humana | O Navigator observa o comportamento real antes de aprovar |
| **`4` Controle de drift** | Compara código e testes finais com a spec | `specs/<US>.drift.<N>.md` → `status: certified` |

Apenas o frontmatter YAML define um veredito; texto livre dizendo `"approved"` é ignorado. **O portão é determinístico; a saída do modelo não é.**

---

### O que o motor impõe

- **Vereditos em frontmatter e artefatos atômicos.** Specs e relatórios de auditoria, TDD, observação e drift são gravados em `specs/` de forma atômica. Os vereditos são lidos do frontmatter YAML, não do stdout.
- **Controles opt-in de escopo e evidência TDD (ou `--strict` desde o dia um).** `scope_gate` (`off|observe|enforce`, padrão `off`) tira um snapshot do workspace ao redor de uma fase e pode bloquear mudanças fora do escopo; `evidence_mode` (`off|warn|enforce`, padrão `off`) executa um comando de teste declarado e grava evidência TDD verificável. Passe `--strict` ao `poseidon config init` para ativar ambos em `enforce` desde o dia um; `poseidon run --phase 2 --verify-only` sempre impõe `evidence_mode` sem iniciar um segundo LLM.
- **Memória de prompt nova e pré-carregamento determinístico.** Cada execução monta uma nova lista de mensagens, e a auditoria cega é executada sem histórico de chat anterior. Quando `--context` é omitido, a Fase 1b pré-carrega `audit_round` e os docs de contexto referenciados, e a Fase 4 pré-carrega `drift_round`, o relatório de auditoria e um inventário limitado de `write_scope`. Isso é isolamento de contexto, não um sandbox do sistema operacional.
- **Seis backends de executor e recuperação em timeouts.** Suporta `claude-code` (`claude`), `codex`, `opencode`, `antigravity` (`agy` com `stream-json` e `--disable-slash-commands`), `api` (LiteLLM) e `herdr` (`hc`). Timeouts de CLI locais são configuráveis via `cli_timeout_seconds` / `timeout_seconds` por role, e artefatos válidos recém-gravados são adotados fail-closed após timeout (`artifact_adopted_after_timeout`). Veja [Executores](docs/pt/executors.md).
- **Observabilidade e políticas opt-in.** Logs JSONL, traces CLI sanitizados (`POSEIDON_TRACE=1`), traces/métricas OTLP e alertas de terminal são opcionais. As políticas usam `policy_mode: observe` por padrão (aviso); `policy_mode: enforce` bloqueia regras deny correspondentes. A exportação é best-effort e nunca altera o resultado da fase.
- **Harnesses externos, portões rápidos sem LLM, MCP somente leitura e portão de CI *(em `main`, pós-`v4.8.0`)*.** Contratos JSON schema v1 (`poseidon status --json`, `poseidon audit --json`, `poseidon run --json`), probe offline `poseidon audit --preflight` (0 LLM, 0 rodadas), portão sem LLM `poseidon run --phase 2 --verify-only` (executa `test_command` e transita para `status: implemented` na sessão sem LLM aninhado), pulo automático da Fase 3 para `next_action: "run:4"` quando uma spec `implemented` omite a Seção 6, portões humanos offline (`poseidon approve`, `poseidon observe`), skill driver empacotada (`poseidon skill print`), servidor MCP stdio somente leitura (`poseidon mcp serve`) e portão offline para PRs/CI (`poseidon ci check --json`). Veja o [Contrato de harness](docs/harness-contract.md) (em inglês).
- **O mesmo motor no terminal.** `poseidon tui` abre a interface Textual, e um espelho de workspace opcional exporta artefatos para ICM ou Obsidian.

Para aprofundar, veja o [guia de arquitetura](docs/pt/architecture.md), o [guia de observabilidade](docs/pt/observability.md) e o [guia do espelho de workspace](docs/pt/workspace.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Limites e segurança

**Limites metodológicos conhecidos.** As skills incluídas de TDD, fatia vertical e drift registram [11 lacunas documentadas](docs/known-limitations.md) (em inglês; 10 abertas, lacuna #6 resolvida em `main`) que o motor deixa às convenções do repositório ou ao Navigator:

- **TDD:** o framework de testes não é prescrito, não há limite numérico de cobertura e testes entre contextos pertencem à Fase 3.
- **Fatia vertical:** ferramentas de teste de UI e convenções de migração de banco seguem o repositório (relatórios de observação agora podem ser persistidos offline via `poseidon observe` e `templates/observation-report.template.md` em `main`).
- **Drift:** encontra arquivos injustificados mas não funções não usadas; não tem limite de complexidade, auditoria de dependências nem retirada automática de overrides; é executado por spec sem reauditoria entre contextos.

**Segurança e suporte.** Software Alpha: correções de segurança cobrem `4.8.x`, e apenas a última release marcada as recebe. Relate vulnerabilidades em particular pelos [GitHub security advisories](https://github.com/MrErov/poseidon-agent/security/advisories/new); não abra uma issue pública. A política prevê um retorno em até 72 horas. O isolamento de memória **não** é um sandbox: um CLI local ainda pode gravar arquivos, então execute fases sobre código que você já commitou e mantenha o `.env` fora do Git. Política completa: [SECURITY.md](SECURITY.md).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Documentação

| Guia | Conteúdo |
| :--- | :--- |
| [Site](https://poseidon-agent.apposters.com/) | Visão geral do projeto, FAQ e início rápido |
| [Início rápido](docs/pt/quickstart.md) | Primeira execução, demo, portões, credenciais |
| [Instalação](docs/pt/installation.md) | Requisitos, instalação do fonte, binários independentes |
| [Uso](docs/pt/usage.md) | Comandos CLI, assistente, TUI, retomada |
| [Contrato de harness](docs/harness-contract.md) (em inglês) | Envelopes JSON v1, skill driver, servidor MCP stdio, portão CI |
| [Executores](docs/pt/executors.md) | Seis backends, Herdr, solução de problemas |
| [Observabilidade](docs/pt/observability.md) | Logs JSONL, OTLP, políticas, alertas |
| [Espelho de workspace](docs/pt/workspace.md) | Exportação opcional para ICM / Obsidian |
| [Arquitetura](docs/pt/architecture.md) | Fases, modelo de memória, artefatos, máquina de estados |
| [Protocolo Keel Nav](https://github.com/MrErov/keel-nav) | Metodologia por trás dos templates |
| [Idea Gatekeeper](https://github.com/MrErov/idea-gatekeeper) | Skill Markdown opcional e independente anterior à Fase 0/1a para validar uma ideia antes de escrever specs (sem acoplamento ao runtime do Poseidon) |
| [Changelog](CHANGELOG.md) | Histórico de lançamentos |

<div align="right"><sub><a href="#top">Voltar ao topo ↑</a></sub></div>

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Governado com Poseidon

Usa o Poseidon Agent no seu repositório? Adicione o badge ao seu README para mostrar que suas specs passam por auditoria cega e controle de drift:

<div align="center">

<a href="https://github.com/MrErov/poseidon-agent">
  <img src="https://img.shields.io/badge/governed%20with-Poseidon%20Agent-E0B354?style=for-the-badge&labelColor=061321" alt="Governado com Poseidon Agent" />
</a>

</div>

```markdown
[![Governed with Poseidon](https://img.shields.io/badge/governed%20with-Poseidon%20Agent-E0B354?style=for-the-badge&labelColor=061321)](https://github.com/MrErov/poseidon-agent)
```

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

## Contribuição

As contribuições seguem o protocolo que a ferramenta impõe: specs antes do código, um teste que falha primeiro e um lint limpo. A configuração, as checagens e as regras estão em [CONTRIBUTING.md](CONTRIBUTING.md). Use [Issues](https://github.com/MrErov/poseidon-agent/issues) para bugs e solicitações de recursos, e siga [SECURITY.md](SECURITY.md) para vulnerabilidades em vez de abrir uma issue pública.

## Licença

MIT. Veja [LICENSE](LICENSE).

<div align="center"><img src="docs/assets/trident-divider.svg" width="320" alt="" /></div>

<div align="center">

<img src="docs/assets/logo.png" width="64" alt="Poseidon Agent" />

<h3>Poseidon Agent é construído e certificado com Poseidon Agent</h3>

<p>Explore <a href="specs/"><code>specs/</code></a> para ver 54 specs reais certificadas com auditorias cegas Goldfish, registros de observação e relatórios de drift commitados neste repositório.</p>

<sub>Se o Poseidon evitou que você fizesse merge de uma spec sem auditoria, uma ⭐ ajuda outros desenvolvedores a encontrá-lo.</sub>

</div>
