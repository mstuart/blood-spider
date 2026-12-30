// CSS selectors pierce open roots. The default HTML serializer omits
// them, so either representation of the extra content requires opt-in.
export const shadowModes = [false, true, "flatten"];

// Run in Chromium without modifying the page. Import only markup into
// an inert document: don't activate custom elements, load resources or
// turn live form values into serialized attributes.
function flatten() {
  const inert = document.implementation.createHTMLDocument("");
  const doctype = document.doctype ? new XMLSerializer().serializeToString(document.doctype) : "";
  let count = 0;
  function append(parent, node, depth) {
    if (++count > 100000 || depth > 128) throw new Error();
    // A slot contributes its assigned nodes, or its fallback if empty.
    // Leave ordinary light-DOM <slot> elements alone.
    if (node instanceof HTMLSlotElement && node.getRootNode() instanceof ShadowRoot) {
      for (const child of node.assignedNodes({ flatten: true })) append(parent, child, depth + 1);
      return;
    }
    // Template contents belong to a separate inert fragment and aren't
    // exposed through childNodes. Preserve them as markup.
    const copy = inert.importNode(node, node instanceof HTMLTemplateElement);
    parent.appendChild(copy);
    const source = node.shadowRoot instanceof ShadowRoot ? node.shadowRoot : node;
    for (const child of source.childNodes) append(copy, child, depth + 1);
  }
  const fragment = inert.createDocumentFragment();
  append(fragment, document.documentElement, 1);
  return doctype + fragment.firstChild.outerHTML;
}

function declarative(nodes) {
  const root = document.documentElement;
  const roots = nodes.map((node) => node.shadowRoot).filter((root) => root instanceof ShadowRoot);
  const doctype = document.doctype ? new XMLSerializer().serializeToString(document.doctype) : "";
  const shell = root.cloneNode(false).outerHTML;
  const end = shell.lastIndexOf("</");
  if (end < 0 || typeof root.getHTML !== "function") throw new Error();
  return doctype + shell.slice(0, end) + root.getHTML({ shadowRoots: roots }) + shell.slice(end);
}

export async function captureHtml(page, includeShadow) {
  let html;
  if (includeShadow === "flatten") html = await page.evaluate(flatten);
  else if (includeShadow) html = await page.locator("css=*").evaluateAll(declarative);
  else html = await page.content();
  if (typeof html !== "string" || Buffer.byteLength(html) > 2 * 1024 * 1024) throw new Error();
  return html;
}
