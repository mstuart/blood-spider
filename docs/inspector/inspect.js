const xpathAttribute = /\/@(?<name>[\w.-]+)$/u;
const attributeSuffix = /::attr\((?<name>[^()]+)\)$/u;
const projectionSuffix = /::(?:attr\([^()]+\)|text)$/u;
(() => {
  const get = (id) => document.querySelector(`#${id}`);
  const data = JSON.parse(get("data").textContent);
  // Never connect a node from the inspected document to the report's DOM.
  const doc = new DOMParser().parseFromString(data.html, "text/html");
  const nodes = Array.from(doc.querySelectorAll("*"));
  const offsets = new Map(nodes.map((node, index) => [node, index]));
  const baseline = new Map(data.baseline.map((row) => [row.key, row]));
  const size = 100;
  const state = {
    start: 0,
    offset: 0,
    matches: new Set(),
    items: [],
    field: 0,
    root: null,
  };
  const selector = get("selector");
  const language = get("language");
  const attr = get("attr");
  const scope = get("scope");
  const records = get("row");
  const trim = (s, n = 180) => (s.length > n ? `${s.slice(0, n)}…` : s);
  function el(name, text, cls) {
    const result = document.createElement(name);
    if (text !== undefined) {
      result.textContent = text;
    }
    if (cls) {
      result.className = cls;
    }
    return result;
  }
  function button(label, handler, cls) {
    const b = el("button", label, cls);
    b.type = "button";
    b.addEventListener("click", handler);
    return b;
  }
  function page(prefix, prev, next, start, count) {
    get(prev).disabled = start === 0;
    get(next).disabled = start + size >= count;
    get(prefix).textContent = count
      ? `${start + 1}–${Math.min(count, start + size)} of ${count}`
      : "0";
  }
  function setQuery(expression, property = "", type = "CSS") {
    language.value = type;
    selector.value = expression;
    attr.value = property;
    run();
  }
  function alternatives(target, tag) {
    const options = [];
    for (const key of [
      "id",
      "data-testid",
      "data-qa",
      "itemprop",
      "name",
      "data-role",
    ]) {
      const value = target.getAttribute(key);
      if (value && value.length < 100) {
        options.push(`[${key}=${CSS.escape(value)}]`);
      }
    }
    for (const token of Array.from(target.classList).slice(0, 3)) {
      options.push(`${tag}.${CSS.escape(token)}`);
    }
    options.push(tag);
    return options;
  }
  function uniqueCss(node, base) {
    if (node === base) {
      return ":scope";
    }
    const pieces = [];
    let target = node;
    while (target && target !== base && pieces.length < 32) {
      const tag = CSS.escape(target.localName);
      for (const part of alternatives(target, tag)) {
        const key = [part, ...pieces].join(" > ");
        const hits = base.querySelectorAll(key);
        if (hits.length === 1 && hits[0] === node && key.length <= 512) {
          return key;
        }
      }
      const position = siblingIndex(target);
      pieces.unshift(`${tag}:nth-of-type(${position})`);
      target = target.parentElement;
    }
    const path = pieces.join(" > ");
    const found = base.querySelectorAll(path);
    return path.length <= 512 && found.length === 1 && found[0] === node
      ? path
      : "";
  }
  function describe(node) {
    const parts = [node.localName];
    for (const a of Array.from(node.attributes).slice(0, 7)) {
      parts.push(`${trim(a.name, 48)}="${trim(a.value, 72)}"`);
    }
    return `<${parts.join(" ")}>`;
  }
  function selectNode(node) {
    if (!state.root?.contains(node)) {
      scope.checked = false;
    }
    const value = uniqueCss(node, scope.checked ? state.root : doc);
    if (!value) {
      get("count").textContent = "No short unique selector";
      return;
    }
    setQuery(value);
  }
  function renderTree() {
    const tree = get("tree");
    tree.replaceChildren();
    for (const node of nodes.slice(state.start, state.start + size)) {
      const line = button("", () => selectNode(node), "node");
      line.setAttribute("aria-pressed", String(state.matches.has(node)));
      let depth = 0;
      for (
        let parent = node.parentElement;
        parent && depth < 7;
        parent = parent.parentElement
      ) {
        depth += 1;
      }
      const part = el("code", "  ".repeat(depth) + describe(node));
      line.append(part);
      if (node.childElementCount === 0 && node.textContent.trim()) {
        line.append(el("span", trim(node.textContent.trim(), 90)));
      }
      tree.append(line);
    }
    page("position", "back", "next", state.start, nodes.length);
    tree.scrollTop = 0;
    const first = tree.querySelector('[aria-pressed="true"]');
    if (first) {
      tree.scrollTop = first.offsetTop - 12;
    }
  }
  function values() {
    const list = get("values");
    list.replaceChildren();
    for (const [index, item] of state.items
      .slice(state.offset, state.offset + size)
      .entries()) {
      const b = button(
        "",
        () => {
          state.start = Math.floor((offsets.get(item.node) ?? 0) / size) * size;
          renderTree();
          const match =
            get("tree").children[offsets.get(item.node) - state.start];
          match?.focus();
        },
        "value"
      );
      b.disabled = !offsets.has(item.node);
      b.append(
        el("small", String(index + state.offset + 1)),
        el(
          "span",
          item.value ?? "Attribute absent",
          item.value === null ? "absent" : ""
        )
      );
      list.append(b);
    }
    if (!state.items.length) {
      list.append(
        el("p", "No values. Select an element or try another query.")
      );
    }
    page("range", "earlier", "later", state.offset, state.items.length);
    list.scrollTop = 0;
  }
  function parseField(field, inRow = Boolean(state.root)) {
    const css = field.css?.trim() || "";
    const xpath = field.xpath?.trim() || "";
    const projection = xpath
      ? xpath.match(xpathAttribute)
      : css.match(attributeSuffix);
    const expression = inRow && xpath.startsWith("/") ? `.${xpath}` : xpath;
    return [
      expression || css.replace(projectionSuffix, "").trim() || ":scope",
      field.attr || projection?.groups?.name || "",
      xpath ? "XPath" : "CSS",
    ];
  }
  function query(base, expression, property, type) {
    const list = [];
    let bytes = 0;
    function add(node, value) {
      const text = value === null ? null : value.trim();
      bytes += text?.length || 0;
      if (list.length >= 10_000 || bytes > 4_194_304) {
        throw new RangeError("Preview limit reached. Narrow the selector.");
      }
      list.push({ node, value: text });
    }
    function visit(node) {
      const parent =
        node.ownerElement || (node.nodeType === 1 ? node : node.parentElement);
      if (node.nodeType === 1 && property) {
        add(node, node.getAttribute(property));
      } else {
        add(parent, node.textContent ?? "");
      }
    }
    if (type === "CSS") {
      if (expression === ":scope" && base !== doc) {
        visit(base);
      } else {
        for (const node of base.querySelectorAll(expression)) {
          visit(node);
        }
      }
    } else {
      const found = doc.evaluate(
        expression,
        base,
        null,
        XPathResult.ANY_TYPE,
        null
      );
      switch (found.resultType) {
        case XPathResult.STRING_TYPE:
          add(null, found.stringValue);
          break;
        case XPathResult.NUMBER_TYPE:
          add(null, String(found.numberValue));
          break;
        case XPathResult.BOOLEAN_TYPE:
          add(null, String(found.booleanValue));
          break;
        default:
          for (
            let node = found.iterateNext();
            node;
            node = found.iterateNext()
          ) {
            visit(node);
          }
      }
    }
    return list;
  }
  function run() {
    get("copy").textContent = "Copy selector";
    const status = get("count");
    state.offset = 0;
    state.items = [];
    let error = "";
    try {
      const expression = selector.value.trim();
      if (!expression || expression.length > 512) {
        throw new RangeError("Use 1 to 512 characters.");
      }
      state.items = query(
        scope.checked ? state.root : doc,
        expression,
        attr.value.trim(),
        language.value
      );
    } catch (e) {
      error =
        e instanceof RangeError
          ? e.message
          : `Invalid ${language.value} selector`;
    }
    selector.setAttribute("aria-invalid", String(Boolean(error)));
    status.textContent =
      error ||
      `${state.items.length} ${state.items.length === 1 ? "match" : "matches"}`;
    get("download").disabled = state.items.length === 0;
    get("copy").disabled = Boolean(error);
    state.matches = new Set(state.items.map((item) => item.node));
    const first = offsets.get(state.items[0]?.node);
    if (first !== undefined) {
      state.start = Math.floor(first / size) * size;
    }
    renderTree();
    values();
  }
  function resolveRow(row) {
    const { schema } = data;
    if (!schema?.rows) {
      return null;
    }
    try {
      const entries = doc.querySelectorAll(schema.rows);
      if (!schema.key) {
        return entries[records.selectedIndex] || null;
      }
      const key = schema.fields.find((field) => field.name === schema.key);
      const matches = [];
      for (const entry of entries) {
        const output = query(entry, ...parseField(key, true));
        if (output.length === 1 && output[0].value === row.key) {
          matches.push(entry);
        }
      }
      return matches.length === 1 ? matches[0] : null;
    } catch {
      return null;
    }
  }
  function measurement(label, text) {
    const container = el("div");
    container.append(el("small", label), el("strong", text || "—"));
    return container;
  }
  function showField(index) {
    const row = data.rows[records.selectedIndex];
    const obs = row.checks[index];
    const field = data.schema.fields[index];
    state.field = index;
    const left = baseline
      .get(row.key)
      ?.fields.find((f) => f.name === field.name);
    const column = get("evidence");
    const signals = el("div", undefined, "signals");
    if (left) {
      signals.append(measurement("Baseline", left.value));
    }
    signals.append(
      measurement("Observed", obs.value),
      measurement(
        obs.detail?.startsWith("different element resembles baseline")
          ? "Candidate"
          : "Witness",
        obs.witness_value ||
          (field.witness && obs.status === "ok" ? obs.value : "")
      ),
      measurement("Confidence", `${String(obs.confidence)}/100`)
    );
    const [, property] = parseField(field);
    const actions = el("div", undefined, "tools");
    actions.append(button("Primary", () => setQuery(...parseField(field))));
    if (field.witness) {
      actions.append(
        button("Witness", () => setQuery(field.witness, property))
      );
    }
    const suggested = obs.detail?.split(", review CSS ")[1];
    if (suggested) {
      actions.append(
        button("Suggested CSS", () => setQuery(suggested, property))
      );
    }
    column.replaceChildren(signals);
    if (obs.detail) {
      column.append(el("p", obs.detail));
    }
    column.append(actions);
    for (const [i, child] of Array.from(get("fields").children).entries()) {
      child.setAttribute("aria-pressed", String(i === index));
    }
    scope.checked = Boolean(state.root);
    setQuery(...parseField(field));
  }
  function showRow() {
    const row = data.rows[records.selectedIndex];
    state.root = resolveRow(row);
    scope.disabled = !state.root;
    const fields = get("fields");
    fields.replaceChildren();
    for (const [i, check] of row.checks.entries()) {
      const entry = button(check.name, () => showField(i));
      entry.append(
        el("span", check.status, check.status === "ok" ? "ok" : "review")
      );
      fields.append(entry);
    }
    showField(
      Math.max(
        0,
        row.checks.findIndex((f) => f.status !== "ok" && f.status !== "absent")
      )
    );
  }
  get("search").addEventListener("submit", (event) => {
    event.preventDefault();
    run();
  });
  get("reset").addEventListener("click", () => {
    if (data.rows.length) {
      showField(state.field);
    } else {
      setQuery("body");
    }
  });
  get("next").addEventListener("click", () => {
    state.start += size;
    renderTree();
  });
  get("back").addEventListener("click", () => {
    state.start -= size;
    renderTree();
  });
  get("later").addEventListener("click", () => {
    state.offset += size;
    values();
  });
  get("earlier").addEventListener("click", () => {
    state.offset -= size;
    values();
  });
  get("copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(selector.value);
      get("copy").textContent = "Copied";
    } catch {
      selector.select();
      get("copy").textContent = "Selection ready to copy";
    }
  });
  get("download").addEventListener("click", () => {
    const body = JSON.stringify(
      state.items.map((item) => item.value),
      null,
      2
    );
    const url = URL.createObjectURL(
      new Blob([body], { type: "application/json" })
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "matches.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  get("total").textContent = `${nodes.length} elements`;
  scope.disabled = true;
  scope.addEventListener("change", run);
  for (const input of [selector, attr, language]) {
    input.addEventListener("input", () => {
      get("download").disabled = true;
      get("count").textContent = "Run to update";
    });
  }
  if (data.notice) {
    get("notice").hidden = false;
    get("notice").textContent = data.notice;
  }
  if (data.rows.length) {
    get("results").hidden = false;
    const issues = data.rows.filter((row) => !row.ok).length;
    get("description").textContent =
      `${data.rows.length} ${data.rows.length === 1 ? "row" : "rows"} checked · ${issues} for review · ${data.threshold ? `Recovery threshold ${data.threshold}` : "Automatic recovery off"}`;
    for (const row of data.rows) {
      records.append(el("option", row.key));
    }
    records.selectedIndex = Math.max(
      0,
      data.rows.findIndex((row) => !row.ok)
    );
    records.addEventListener("change", showRow);
    showRow();
  } else {
    setQuery("body");
  }
})();

function siblingIndex(target) {
  let position = 1;
  for (let n = target.previousElementSibling; n; n = n.previousElementSibling) {
    if (n.localName === target.localName) {
      position += 1;
    }
  }
  return position;
}
