"use strict";

const { basename } = require("node:path");
const { run } = require("./inspector");

function register(context, vscode) {
  const { commands, window, workspace, ViewColumn } = vscode;
  const reportError = (error) =>
    window.showErrorMessage(`Blood Spider — ${error.message}`);

  async function openMatches(values) {
    const doc = await workspace.openTextDocument({
      content: JSON.stringify(values, null, 2),
      language: "json",
    });
    await window.showTextDocument(doc, {
      viewColumn: ViewColumn.Beside,
      preview: false,
    });
  }

  async function execute(command) {
    if (!workspace.isTrusted)
      throw new Error("Trust the workspace before running Spider.");
    const doc = window.activeTextEditor?.document;
    if (doc?.uri.scheme !== "file" || doc.languageId !== "html") {
      throw new Error("Open a local HTML file before running Spider.");
    }
    const binary = workspace
      .getConfiguration("bloodSpider")
      .get("executable", "spider");
    const html = doc.getText();
    if (command === "check") {
      const language = await window.showQuickPick(["CSS", "XPath"], {
        title: "Check with the native Spider engine",
      });
      if (!language) return;
      const selector = await window.showInputBox({
        title: `Enter a ${language} selector`,
        placeHolder: language === "CSS" ? "a::attr(href)" : "//a/@href",
      });
      if (selector === undefined) return;
      const values = await run(binary, html, {
        mode: language.toLowerCase(),
        selector,
      });
      return openMatches(values);
    }
    const options = {};
    if (command === "review") {
      const kind = await window.showQuickPick(["Schema", "Baseline"], {
        title: "Choose what to compare",
      });
      if (!kind) return;
      const files = await window.showOpenDialog({
        canSelectMany: false,
        canSelectFolders: false,
        filters: { JSON: ["json"] },
        openLabel: `Inspect with ${kind}`,
      });
      if (!files?.length) return;
      if (files[0].scheme !== "file")
        throw new Error("Select a local JSON file.");
      options.mode = kind.toLowerCase();
      options.file = files[0].fsPath;
    }
    const content = await run(binary, html, options);
    const panel = window.createWebviewPanel(
      "bloodSpider.inspect",
      `Spider · ${basename(doc.uri.fsPath)}`,
      ViewColumn.Beside,
      {
        enableScripts: true,
        enableForms: false,
        enableCommandUris: false,
        localResourceRoots: [],
      },
    );
    panel.webview.onDidReceiveMessage((message) => {
      if (
        message?.type === "matches" &&
        Array.isArray(message.values) &&
        message.values.length <= 10000 &&
        message.values.every((value) => typeof value === "string")
      ) {
        return openMatches(message.values).catch(reportError);
      }
    });
    panel.webview.html = content;
  }

  for (const command of ["inspect", "review", "check"]) {
    context.subscriptions.push(
      commands.registerCommand(`bloodSpider.${command}`, () =>
        execute(command).catch(reportError),
      ),
    );
  }
}

exports.activate = (context) => register(context, require("vscode"));
exports.register = register;
