"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFile } = require("node:fs/promises");
const { resolve } = require("node:path");
const { test } = require("node:test");
const { run, webviewHtml } = require("../inspector");
const { register } = require("../extension");

const binary = process.env.SPIDER_BIN ?? "spider";
const fixture = (name) => resolve(__dirname, "../../../examples", name);
const attack =
  '<p>α</p></script><script>alert(1)</script><img src="https://example.invalid/" onerror="alert(2)">';

test("only the adapted inspector is executable and untrusted markup is inert", async () => {
  const html = await run(binary, attack);
  assert.ok(!html.includes(attack));
  const data =
    /<script id="data" type="application\/json">([^<]+)<\/script>/.exec(
      html,
    )[1];
  assert.equal(JSON.parse(data).html, attack);
  const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/gu)];
  assert.equal(scripts.length, 1);
  const digest = createHash("sha256").update(scripts[0][1]).digest("base64");
  assert.ok(html.includes(`default-src 'none'; script-src 'sha256-${digest}'`));
  assert.match(html, /editor.postMessage/u);
  assert.doesNotMatch(html, /link\.download/u);
  assert.throws(
    () => webviewHtml("<script>alert(1)</script>"),
    /Unexpected inspector/,
  );
});

test("native extraction handles unsaved Unicode text, absent selectors and invalid expressions", async () => {
  const html = "<a href='?query=π'>hello</a>";
  assert.deepEqual(
    await run(binary, html, { mode: "xpath", selector: "//a/@href" }),
    ["?query=π"],
  );
  assert.deepEqual(
    await run(binary, html, { mode: "css", selector: "h1" }),
    [],
  );
  await assert.rejects(
    run(binary, html, { mode: "css", selector: "[" }),
    /invalid/i,
  );
  await assert.rejects(run("./spider", html), /absolute path/);
  await assert.rejects(run(binary, "π".repeat(1048577)), /2 MiB/);
  await assert.rejects(
    run(binary, html, { mode: "schema", file: "https://example.org/" }),
    /local/,
  );
  await assert.rejects(run(binary, html, { mode: "shell" }), /Unknown/);
  await assert.rejects(run("/absent/spider", html), /bloodSpider.executable/);
});

function host(html) {
  const registered = new Map();
  const state = { errors: [], docs: [], picks: [] };
  const webview = {
    onDidReceiveMessage(callback) {
      state.receive = callback;
    },
  };
  const vscode = {
    ViewColumn: { Beside: 2 },
    commands: {
      registerCommand: (name, callback) => registered.set(name, callback),
    },
    workspace: {
      isTrusted: true,
      getConfiguration: () => ({ get: () => binary }),
      openTextDocument: (options) => options,
    },
    window: {
      activeTextEditor: {
        document: {
          uri: { scheme: "file", fsPath: fixture("changed.html") },
          languageId: "html",
          getText: () => html,
        },
      },
      createWebviewPanel: (type, title, column, options) => {
        state.panel = { type, title, column, options, webview };
        return state.panel;
      },
      showQuickPick: () => state.picks.shift(),
      showOpenDialog: () => [
        { scheme: "file", fsPath: fixture("regression.json") },
      ],
      showInputBox: () => "h1",
      showTextDocument: (doc) => state.docs.push(doc),
      showErrorMessage: (error) => state.errors.push(error),
    },
  };
  register({ subscriptions: [] }, vscode);
  assert.deepEqual(
    [...registered.keys()],
    require("../package.json").contributes.commands.map((item) => item.command),
  );
  return {
    state,
    vscode,
    command: (name) => registered.get("bloodSpider." + name)(),
  };
}

test("commands require trust and a local file, and cancellation opens nothing", async () => {
  const { state, vscode, command } = host("hello");
  vscode.workspace.isTrusted = false;
  await command("inspect");
  assert.match(state.errors.pop(), /Trust/);
  vscode.workspace.isTrusted = true;
  await command("check");
  await command("review");
  vscode.window.activeTextEditor.document.uri.scheme = "https";
  await command("inspect");
  assert.match(state.errors.pop(), /local HTML/);
  assert.equal(state.panel, undefined);
  assert.deepEqual(state.docs, []);
});

test("baseline exit 1 opens conflict evidence and only valid matches can open an editor", async () => {
  const { state, command } = host(
    await readFile(fixture("changed.html"), "utf8"),
  );
  state.picks.push("Baseline", "CSS");
  await command("review");
  assert.deepEqual(state.errors, []);
  assert.match(state.panel.webview.html, /"status":"conflict"/);
  assert.deepEqual(state.panel.options.localResourceRoots, []);
  assert.equal(state.panel.options.enableCommandUris, false);
  await state.receive({ type: "command", command: "ignore" });
  await state.receive({ type: "matches", values: [42] });
  assert.deepEqual(state.docs, []);
  await state.receive({ type: "matches", values: ["29.00"] });
  await command("check");
  assert.deepEqual(
    state.docs.map((doc) => JSON.parse(doc.content)),
    [["29.00"], ["Field Notes"]],
  );
});

test("interactive inspector runs with Chromium and no requests", {
  skip: !process.env.CHROMIUM_PATH,
}, async () => {
  const { chromium } = require("../../../docs/node_modules/playwright");
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    const page = await browser.newPage();
    const unexpected = [];
    page.on("dialog", (dialog) => {
      unexpected.push(dialog.message());
      return dialog.dismiss();
    });
    page.on("pageerror", (error) => unexpected.push(error.message));
    await page.route("**/*", (route) => {
      unexpected.push(route.request().url());
      return route.abort();
    });
    await page.evaluate(() => {
      window.acquireVsCodeApi = () => ({
        postMessage: (message) => {
          window.result = message;
        },
      });
    });
    await page.setContent(await run(binary, attack));
    await page.locator("#selector").fill("p");
    await page.locator("#selector").press("Enter");
    await page
      .getByRole("button", { name: "Open matches" })
      .click({ timeout: 3000 });
    assert.deepEqual(await page.evaluate(() => window.result), {
      type: "matches",
      values: ["α"],
    });
    assert.deepEqual(unexpected, []);
  } finally {
    await browser.close();
  }
});
