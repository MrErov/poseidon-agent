# Espelho de workspace (ICM / Obsidian)

[English](../workspace.md) · [Español](../es/workspace.md) · [Português](workspace.md)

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
