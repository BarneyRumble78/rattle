# Editors

Upstream already has the pieces: a TextMate grammar (`antt/editors/antt.tmLanguage.json`), a
tree-sitter grammar with highlight queries (`antt/editors/tree-sitter`), and a language server in
the `antt` binary (`antt lsp`). This folder makes them usable without reading the source.

| Editor | Colours | Language server | How |
|---|---|---|---|
| VS Code, Cursor, VSCodium | upstream's TextMate grammar | `antt lsp` | [`vscode/`](vscode/README.md): install the `.vsix` |
| Neovim 0.12+ | upstream's tree-sitter grammar | `antt lsp` | below |
| Helix 25.07+ | upstream's tree-sitter grammar | `antt lsp` | below |
| Any LSP client | your editor's | `antt lsp --stdio` | point it at that command for `*.antt` |

`lsp_smoke.py` talks to `antt lsp --stdio` as an editor does and checks that it answers: it gets
an error on a bad declaration and none on a good one, and a hover with a type. CI runs it on
Linux and macOS.

## Neovim

Build the parser as `antt/editors/tree-sitter/README.md` says, then:

```lua
vim.filetype.add({ extension = { antt = "antt" } })
vim.api.nvim_create_autocmd("FileType", {
  pattern = "antt",
  callback = function(args)
    vim.treesitter.start(args.buf, "antt")
    vim.lsp.start({
      name = "antt",
      cmd = { "antt", "lsp", "--stdio" },          -- or the full path to antt
      root_dir = vim.fs.root(args.buf, { "antt-project.json" }),
    })
  end,
})
```

## Helix

In `~/.config/helix/languages.toml`, with `PATH/TO` replaced by your checkout:

```toml
[language-server.antt]
command = "antt"                     # or the full path to antt
args = ["lsp", "--stdio"]

[[language]]
name = "antt"
scope = "source.antt"
file-types = ["antt"]
roots = ["antt-project.json"]
comment-token = "--"
block-comment-tokens = { start = "{-", end = "-}" }
language-servers = ["antt"]

[[grammar]]
name = "antt"
source = { path = "PATH/TO/rattle/antt/editors/tree-sitter" }
```

Then `hx --grammar build`, and copy `antt/editors/tree-sitter/queries/highlights.scm` into
`~/.config/helix/runtime/queries/antt/`. The queries use Neovim's capture names; most of them
match Helix's, and the rest fall back to no colour.

Not tested in either editor here: the settings follow each editor's documentation and upstream's
tree-sitter README.
