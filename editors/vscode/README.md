# Blood Spider for VS Code

Select elements in a document tree, try CSS and XPath, and compare extracted fields with a saved schema or baseline. The extension uses a local Spider executable. The inspector works offline.

## Install from source

Start in the Blood Spider checkout with VS Code 1.90 or newer, Python 3.10 or newer and a built Spider 0.12 CLI.

```sh
python3 editors/vscode/package.py
code --install-extension editors/vscode/blood-spider-0.24.0.vsix
```

Alternatively, choose **Extensions → … → Install from VSIX**. Set **Blood Spider › Executable** in user settings to the absolute path of the built binary if `spider` is outside your PATH. The extension uses a machine setting and disables itself in untrusted and virtual workspaces. It operates on local files.

## Inspect a page

Open `examples/original.html` in HTML language mode. Run **Blood Spider: Inspect HTML** from the command palette or editor context menu. Click a node in the document tree or enter `article` with attribute `data-sku`. Choose **Run query** to see `FN-01`. **Open matches** sends the current preview to an untitled JSON editor. Save it if needed.

To review drift, open `examples/changed.html`, run **Blood Spider: Inspect with Schema or Baseline**, choose **Baseline** and pick `examples/regression.json`. The price selector now finds 49.00 and the witness still finds 29.00. Both observations remain visible when the native check flags a conflict.

The panel is a snapshot of the active editor, including unsaved changes. Run the command again after editing. Interactive previews use browser selectors. To check native behavior, return to the HTML editor, run **Blood Spider: Check CSS or XPath with Spider**, choose CSS and enter `[itemprop=price]`. Expect `["29.00"]` in a new JSON editor. Use `a::attr(href)` to project an attribute in CSS or `//a/@href` in XPath.

## Privacy and limits

Only run a trusted Spider executable. The extension passes an isolated copy of the HTML buffer to Spider, reads a selected schema or baseline from disk, and removes its temporary directory after the command. HTML is limited to 2 MiB. Commands time out after 30 seconds. The report contains the page and field evidence. Treat it and any exported JSON as sensitive.

The webview verifies the static report template and confines scripts to the built-in inspector. Inspected markup stays inert. Local resources, command URIs and forms are disabled. If the template is unfamiliar, install matching CLI and extension versions.

Run `SPIDER_BIN=/absolute/path/to/spider node --test` in this directory. With the repository's docs dependencies installed, set `CHROMIUM_PATH` for the interactive webview test.
