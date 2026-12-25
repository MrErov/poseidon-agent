<p align="center">
  <img src="readme/assets/hero.svg" width="100%" alt="Poseidon Agent: conduz Claude Code, Codex, OpenCode ou Antigravity por seis fases; o TDD permanece bloqueado até que uma auditoria independente aceite a spec. Alpha v4.8.0, Python 3.10+, MIT.">
</p>

<p align="center">
  <a href="./README.md">English</a> ·
  <a href="./README.es.md">Español</a> ·
  <strong>Português</strong>
</p>

<p align="center">
  <a href="https://pypi.org/project/poseidon-agent/">
    <img alt="Versão no PyPI" src="https://img.shields.io/pypi/v/poseidon-agent" />
  </a>
  <a href="https://github.com/MrErov/poseidon-agent/releases/latest">
    <img alt="Última release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver" />
  </a>
  <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml">
    <img alt="Status do CI" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main&label=CI" />
  </a>
  <a href="LICENSE">
    <img alt="Licença MIT" src="https://img.shields.io/badge/license-MIT-green.svg" />
  </a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg" />
  <a href="https://poseidon-agent.apposters.com/">
    <img alt="Site" src="https://img.shields.io/badge/website-poseidon--agent.apposters.com-4cc9f0" />
  </a>
</p>

**Status: Alpha (v4.8.0), em desenvolvimento ativo.** O Poseidon Agent é um CLI local em estágio inicial para desenvolvedores que usam Claude Code, Codex, OpenCode ou Antigravity. Ele conduz esses agentes por seis fases fixas, salva artefatos revisáveis e **bloqueia a fase de TDD antes que ela possa chamar um modelo até que a especificação (spec) passe por uma auditoria cega**. Use-o quando quiser uma trilha de revisão para código escrito por agentes; não é um serviço hospedado, um sandbox nem um substituto para o seu agente de programação.

## Veja o portão em ação

<p align="center">
  <img src="docs/assets/demo.gif" alt="Gravação de terminal do poseidon demo: uma spec em rascunho é escrita, a auditoria cega a rejeita, dois portões bloqueiam a Fase 2 e 0 linhas de código são escritas." width="100%">
</p>

`poseidon demo` executa o runner de fases, a máquina de estados, o parser de vereditos e os portões reais contra um projeto temporário com um modelo stub. Não precisa de configuração, rede nem chave de API.

```text
$ poseidon demo
...
1 spec written
1 audit rejected
2 gates blocked
0 lines of code written
```

[Versão SVG estática](docs/assets/demo.svg) da gravação.

## Quando NÃO usar o Poseidon

- **Edições rápidas de um único arquivo:** use Claude Code, Codex, OpenCode ou Antigravity diretamente — o fluxo por fases só vai atrasar você.
- **Protótipos descartáveis:** se você não vai revisar nem manter o resultado, um portão de auditoria cega adiciona fricção sem retorno.
- **Equipes sem revisão humana da spec:** o Poseidon assume um Navigator que revisa achados e aprova a spec antes da implementação.
- **Necessidade de sandbox de sistema operacional:** o Poseidon isola contexto e verifica o escopo de escrita pós-execução; não é um container nem um sandbox de SO.

## Início rápido

Requer **Python 3.10+** e um CLI local de programação (Claude Code, Codex, OpenCode ou Antigravity) ou credenciais de provedor LiteLLM. Instale do PyPI com `uv` ou baixe um binário independente dos [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

```bash
# 1. Instale do PyPI com [api] se usar a configuração padrão gerada (`api`)
uv tool install "poseidon-agent[api]"
# Usa apenas um CLI local (Claude Code, Codex, OpenCode, Antigravity)? Sem extra:
# uv tool install poseidon-agent

# 2. Teste o portão offline: sem config, sem rede, sem chave de API
poseidon demo

# 3. No seu projeto: visualize e depois grave a configuração local
cd path/to/your-project
poseidon provision plan
poseidon provision apply --apply
poseidon doctor
```

`poseidon provision apply --apply` grava `config.yaml`, `opencode.json` e `.meta-skills/` no projeto atual. O `config.yaml` gerado usa o executor `api`, por isso o passo 1 instala o extra `api`. Para um onboarding mínimo e não interativo com CLI local (sem copiar `.meta-skills/` nem bloco `herdr` — o Poseidon usa automaticamente suas skills canônicas empacotadas como fallback), instale sem `[api]` e execute `poseidon config init --minimal --executor claude-code` (ou `codex`, `opencode`, `antigravity`, `api`), que cria `config.yaml` e `specs/`; você também pode rodar `poseidon config init` interativamente ou passar `--executor` em uma execução pontual. Visualize primeiro com `poseidon provision plan` ou omita `--apply` para uma simulação. O `poseidon doctor` verifica os pré-requisitos do executor configurado. Depois continue com o [Guia de início rápido](docs/pt/quickstart.md) e a [Instalação](docs/pt/installation.md).

**Credenciais:** Os executores locais (`claude-code`, `codex`, `opencode`, `antigravity`) usam o login ou a configuração de provedor que o CLI já tem, então o Poseidon não pede uma chave própria nesse caminho. `antigravity` chama `agy` (resolvido de `PATH`, `~/.gemini/bin/agy(.exe)` ou `POSEIDON_ANTIGRAVITY_BIN`) e usa sua assinatura Google AI Pro. O executor `api` chama provedores via LiteLLM, então precisa do extra opcional `api` e de uma chave de provedor no `.env` (por exemplo `NVIDIA_NIM_API_KEY`); passe `--model` para sobrescrever a rota configurada. Veja [Executores](docs/pt/executors.md).

Sem Python? Há binários independentes para Windows, Linux e macOS nos [Releases](https://github.com/MrErov/poseidon-agent/releases/latest).

## Onde ele se encaixa

- **CLIs diretos de programação** são mais rápidos para edições pontuais. O Poseidon acrescenta fases fixas, artefatos salvos e um portão de auditoria rígido quando você precisa de uma trilha de revisão.
- **Orquestradores de agentes e frameworks de LLM** servem para executar ou construir sistemas multiagente. O Poseidon é um CLI local em volta de agentes de programação existentes, não um runtime hospedado nem um SDK.
- **Métodos SDD/TDD** oferecem um processo. O Poseidon inclui templates de fases e transforma vereditos e portões em checagens determinísticas, deixando 11 lacunas metodológicas documentadas no texto das skills e ao seu critério.

## Funcionalidades

### Seis fases, um portão rígido

<p align="center">
  <img src="docs/assets/diagrams/pt/phase-gate.svg" alt="As seis fases do Poseidon: 0 Contexto, 1a Spec, 1b Auditoria Goldfish, 2 TDD estrito, 3 ODD Vertical Slice e 4 Controle de drift. Um portão destacado bloqueia a Fase 2 até que a spec seja auditada ou aprovada." width="100%">
</p>

O Poseidon implementa o protocolo [Keel Nav](https://github.com/MrErov/keel-nav): `.meta-skills/` guarda os prompts das fases, e você é o **Navigator**, que aprova specs e observações.

`0 Contexto` mapeia o repositório · `1a Spec` escreve uma spec delimitada · `1b Auditoria Goldfish` é uma revisão cega da spec sem histórico de chat anterior · `2 TDD estrito` executa vermelho-verde-refatoração · `3 ODD Vertical Slice` significa Observation-Driven Development (desenvolvimento guiado por observação): o agente conecta uma fatia vertical de ponta a ponta e você a executa antes de aprovar · `4 Controle de drift` compara o resultado com a spec.

Antes de a Fase 2 enviar qualquer prompt a um modelo, a máquina de estados exige que a spec tenha status `audited` ou `approved` (ou `implemented` ao reentrar na Fase 2 depois que ela já foi executada). Apenas o frontmatter YAML define o veredito; texto livre dizendo "approved" é ignorado. O portão é determinístico; a saída do modelo não é.

**O que o motor impõe**

- **Vereditos em frontmatter e artefatos atômicos.** Specs e relatórios de auditoria, TDD, observação e drift são gravados em `specs/` de forma atômica. Os vereditos são lidos do frontmatter YAML, não do stdout. A Fase 0 não cria artefato em `specs/`.
- **Controles opt-in de escopo e evidência TDD.** `scope_gate` (`off|observe|enforce`, padrão `off`) tira um snapshot do workspace ao redor de uma fase e pode bloquear mudanças fora do escopo; `evidence_mode` (`off|warn|enforce`, padrão `off`) pode executar um comando de teste declarado e gravar evidência TDD verificável. Ambos são opt-in e não alteram configurações existentes.
- **Memória de prompt nova e pré-carregamento determinístico.** Cada execução monta uma nova lista de mensagens, e a auditoria cega é executada sem histórico de chat anterior. Quando `--context` é omitido, a Fase 1b pré-carrega `audit_round` e os docs de contexto referenciados, e a Fase 4 pré-carrega `drift_round`, o relatório de auditoria e um inventário limitado de `write_scope`. Isso é isolamento de contexto, não um sandbox do sistema operacional.
- **Seis backends de executor com pré-requisitos diferentes.** `claude-code` usa o CLI local `claude`; `codex` usa `codex`; `opencode` usa `opencode`; `antigravity` usa `agy` com `stream-json`, `--disable-slash-commands` e sua assinatura Google AI Pro; `api` chama o LiteLLM e precisa do extra opcional `api` mais credenciais de provedor; `herdr` executa agentes em terminais persistentes do Herdr e exige `hc`. Timeouts de CLI locais são configuráveis via `cli_timeout_seconds` / `timeout_seconds` por role, e artefatos válidos recém-gravados são adotados fail-closed após timeout (`artifact_adopted_after_timeout`). Veja [Executores](docs/pt/executors.md).
- **Observabilidade e políticas opt-in.** Logs JSONL, traces CLI brutos sanitizados (`POSEIDON_TRACE=1`), traces/métricas OTLP e alertas de terminal são opcionais. As políticas usam `policy_mode: observe` por padrão (só aviso); `policy_mode: enforce` pode bloquear regras deny correspondentes. A exportação é best-effort e nunca altera o resultado da fase.
- **O mesmo motor no terminal.** `poseidon tui` abre a interface Textual, e um espelho de workspace opcional pode exportar artefatos para ICM ou Obsidian.

Para aprofundar, veja o [guia de arquitetura](docs/pt/architecture.md), o [guia de observabilidade](docs/pt/observability.md) e o [guia do espelho de workspace](docs/pt/workspace.md).

## Limites e segurança

**Limites metodológicos conhecidos.** As skills incluídas de TDD, fatia vertical e drift têm [11 lacunas documentadas](docs/known-limitations.md) (em inglês) que o motor não impõe:

- **TDD:** o framework de testes não é prescrito, não há limite numérico de cobertura e testes entre contextos pertencem à Fase 3.
- **Fatia vertical:** ferramentas de teste de UI e convenções de migração de banco seguem o repositório; a lista de observação é texto de chat em vez de um template salvo.
- **Drift:** encontra arquivos injustificados mas não funções não usadas; não tem limite de complexidade, auditoria de dependências nem retirada automática de overrides; é executado por spec sem reauditoria entre contextos.

**Segurança e suporte.** Software Alpha: correções de segurança cobrem `4.8.x`, e apenas a última release marcada as recebe. Relate vulnerabilidades em particular pelos [GitHub security advisories](https://github.com/MrErov/poseidon-agent/security/advisories/new); não abra uma issue pública. A política prevê um retorno em até 72 horas. O isolamento de memória **não** é um sandbox: um CLI local ainda pode gravar arquivos, então execute fases sobre código que você já commitou e mantenha o `.env` fora do Git. Política completa: [SECURITY.md](SECURITY.md).

## Documentação

- [Site](https://poseidon-agent.apposters.com/) — visão geral do projeto, FAQ e início rápido
- [Início rápido](docs/pt/quickstart.md) — primeira execução, demo, verificações de portões, credenciais
- [Instalação](docs/pt/installation.md) — requisitos, instalação do fonte, binários independentes
- [Uso](docs/pt/usage.md) — comandos CLI, assistente, TUI, retomada
- [Executores](docs/pt/executors.md) — seis backends, Herdr, solução de problemas
- [Observabilidade](docs/pt/observability.md) — logs JSONL, OTLP, políticas, alertas
- [Espelho de workspace](docs/pt/workspace.md) — exportação opcional para ICM / Obsidian
- [Arquitetura](docs/pt/architecture.md) — fases, modelo de memória, artefatos, máquina de estados
- [Protocolo Keel Nav](https://github.com/MrErov/keel-nav) — metodologia por trás dos templates
- [Changelog](CHANGELOG.md) — histórico de lançamentos

## Contribuição

As contribuições seguem o protocolo que a ferramenta impõe: specs antes do código, um teste que falha primeiro e um lint limpo. A configuração, as checagens e as regras estão em [CONTRIBUTING.md](CONTRIBUTING.md). Use [Issues](https://github.com/MrErov/poseidon-agent/issues) para bugs e solicitações de recursos, e siga [SECURITY.md](SECURITY.md) para vulnerabilidades em vez de abrir uma issue pública.

## Licença

MIT. Veja [LICENSE](LICENSE).
