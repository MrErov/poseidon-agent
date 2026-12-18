# Espejo de workspace (ICM / Obsidian)

[English](../workspace.md) · [Español](workspace.md) · [Português](../pt/workspace.md)

Poseidon puede espejar los artefactos que ya escribe en un workspace ICM file-only fuera del repositorio. El espejo es opt-in, no-destructivo y nunca llama modelo, servidor MCP o red; archivos canónicos permanecen byte-identicos.

```yaml
workspace:
  export: icm          # none | icm | obsidian
  root: ~/poseidon-workspace
  auto: false          # true = export tras cada fase exitosa
```

```bash
poseidon workspace init     # crea scaffold e índices
poseidon workspace export   # espeja specs, audits, drifts, contexto y templates
poseidon workspace check    # valida links, alcance y manifiesto
```

`root` debe ser absoluto (o con `~`) y fuera del repositorio. `export: obsidian` emite wikilinks calificados por ruta para vaults Obsidian; `icm` usa links Markdown relativos. `export: none` apaga la feature. Audits y drifts quedan ligados a sus specs, y solo artefactos que aún existen en el repositorio permanecen en el espejo.
