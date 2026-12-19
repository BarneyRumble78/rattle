# AnTT for VS Code (community)

Unofficial. Syntax colours for `.antt` files from upstream's own TextMate grammar
(`antt/editors/antt.tmLanguage.json`), and AnTT's language server, `antt lsp`. The server gives
diagnostics, hover with types, go to definition, formatting and semantic colours.

## Install

1. Build AnTT (see `community/mac/QUICKSTART.md`): `cargo build --release -p antt` in `antt/`.
2. Get `antt-community.vsix`, either from this fork's CI artifacts or by building it:
   ```sh
   cd community/editors/vscode && npm install && npm run package
   ```
3. In VS Code run **Extensions: Install from VSIX…** and choose the file.
4. If `antt` is not on your `PATH`, set **antt.path** to the executable, for example
   `/Users/you/rattle/antt/target/release/antt`.

Open a folder that holds an `antt-project.json`. The server finds a document's project from the
nearest one above it.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `antt.path` | `antt` | the executable |
| `antt.server.enabled` | `true` | off: colours only |
| `antt.server.extraEnv` | `{}` | environment for the server, such as `ANTT_CACHE_DIR` |

Run **AnTT: Restart the language server** after rebuilding `antt`.

## Notes

- The server keeps what a document imports loaded between edits. Over a large library, such as
  the Mathlib translation, that is some gigabytes.
- The server trusts AnTT's cache as `antt check` does. Its diagnostics are not a verdict for
  someone else's file: use `antt check --no-cache` for that.
