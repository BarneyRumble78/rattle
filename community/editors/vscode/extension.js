// SPDX-License-Identifier: Apache-2.0
// Starts `antt lsp` for .antt files. The server does the work: diagnostics, hover, definitions, goals.
"use strict";

const vscode = require("vscode");
const { LanguageClient, TransportKind } = require("vscode-languageclient/node");

let client = null;

function serverOptions() {
  const config = vscode.workspace.getConfiguration("antt");
  const command = config.get("path") || "antt";
  const env = { ...process.env, ...(config.get("server.extraEnv") || {}) };
  return {
    run: { command, args: ["lsp", "--stdio"], transport: TransportKind.stdio, options: { env } },
    debug: { command, args: ["lsp", "--stdio"], transport: TransportKind.stdio, options: { env } },
  };
}

async function start(context) {
  if (!vscode.workspace.getConfiguration("antt").get("server.enabled")) return;
  client = new LanguageClient("antt", "AnTT", serverOptions(), {
    documentSelector: [{ scheme: "file", language: "antt" }],
    // The server reads the project file and imports itself; nothing to synchronise.
  });
  try {
    await client.start();
  } catch (e) {
    client = null;
    const path = vscode.workspace.getConfiguration("antt").get("path");
    vscode.window.showErrorMessage(
      `AnTT: could not start \`${path} lsp\` (${e.message}). Set "antt.path" to the antt executable, ` +
      "or build it with `cargo build --release -p antt` in AnTT's folder.");
  }
}

async function stop() {
  if (client) {
    const c = client;
    client = null;
    await c.stop();
  }
}

function activate(context) {
  context.subscriptions.push(
    vscode.commands.registerCommand("antt.restartServer", async () => { await stop(); await start(context); }),
    vscode.workspace.onDidChangeConfiguration(async (e) => {
      if (e.affectsConfiguration("antt")) { await stop(); await start(context); }
    }),
  );
  return start(context);
}

function deactivate() {
  return stop();
}

module.exports = { activate, deactivate };
