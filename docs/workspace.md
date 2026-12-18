# Workspace mirror (ICM / Obsidian)

[English](workspace.md) · [Español](es/workspace.md) · [Português](pt/workspace.md)

Poseidon can mirror the artifacts it already writes into a file-only ICM workspace outside the repository. The mirror is opt-in, non-destructive and never calls a model, MCP server or the network; canonical files stay byte-identical.

```yaml
workspace:
  export: icm          # none | icm | obsidian
  root: ~/poseidon-workspace
  auto: false          # true = export after every successful phase
```

```bash
poseidon workspace init     # create the scaffold and indexes
poseidon workspace export   # mirror specs, audits, drifts, context and templates
poseidon workspace check    # validate links, reachability and the manifest
```

`root` must be absolute (or `~`-prefixed) and outside the repository. `export: obsidian` emits path-qualified wikilinks for Obsidian vaults; `icm` uses relative Markdown links. `export: none` turns the feature off. Audits and drifts stay linked to their specs, and only artifacts that still exist in the repository remain in the mirror.
