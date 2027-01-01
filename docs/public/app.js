const page = document.documentElement;
const theme = document.querySelector("#theme");
const menu = document.querySelector("#menu");
const nav = document.querySelector("#site-nav");
const dialog = document.querySelector("dialog");
const input = dialog.querySelector("input");
const results = dialog.querySelector("#results");
function toggleMenu(open) {
  nav.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
}
menu.addEventListener("click", () =>
  toggleMenu(!nav.classList.contains("open"))
);
document.addEventListener("click", (event) => {
  if (!event.target.closest(".head")) {
    toggleMenu(false);
  }
});
theme.addEventListener("click", () => {
  const next = page.dataset.theme === "dark" ? "light" : "dark";
  page.dataset.theme = next;
  try {
    localStorage.setItem("blood-theme", next);
  } catch {
    // Storage can be disabled. The theme still applies to this page.
  }
});
function selectCode(code) {
  const range = document.createRange();
  range.selectNodeContents(code);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
}
for (const button of document.querySelectorAll(".copy")) {
  const feedback = button.querySelector("span");
  feedback.setAttribute("aria-live", "polite");
  let timer = 0;
  button.addEventListener("click", async () => {
    const code = button.closest(".snippet").querySelector("code");
    window.clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(code.textContent);
      feedback.textContent = "Copied";
    } catch {
      selectCode(code);
      feedback.textContent = "Selected";
    }
    timer = window.setTimeout(() => {
      feedback.textContent = "Copy";
    }, 1800);
  });
}
const spaces = /\s+/u;
function relevance(entry, query, terms) {
  const title = entry.title.toLowerCase();
  if (title === query) {
    return 5;
  }
  if (title.includes(query)) {
    return 4;
  }
  if (terms.every((term) => title.includes(term))) {
    return 3;
  }
  const content = `${title} ${entry.area} ${entry.text}`.toLowerCase();
  if (content.includes(query)) {
    return 2;
  }
  return terms.every((term) => content.includes(term)) ? 1 : 0;
}
function search() {
  const query = input.value.trim().toLowerCase();
  const terms = query.split(spaces);
  const entries = query
    ? window.docIndex
        .map((entry) => ({ entry, score: relevance(entry, query, terms) }))
        .filter(({ score }) => score > 0)
        .sort((a, b) => b.score - a.score)
        .map(({ entry }) => entry)
    : window.docIndex.filter((entry) => !entry.href.includes("#"));
  results.replaceChildren();
  for (const entry of entries.slice(0, 10)) {
    const link = document.createElement("a");
    link.href = entry.href;
    link.textContent = entry.title;
    const group = document.createElement("small");
    group.textContent = entry.area;
    link.append(group);
    link.addEventListener("click", () => dialog.close());
    results.append(link);
  }
  if (!entries.length) {
    const message = document.createElement("p");
    message.textContent = "No results. Try “witness” or “crawl”.";
    results.append(message);
  }
}
function openSearch() {
  toggleMenu(false);
  input.value = "";
  search();
  dialog.showModal();
  input.focus();
}
input.addEventListener("input", search);
document.querySelector("#find").addEventListener("click", openSearch);
dialog.querySelector("button").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (event) => {
  if (event.target === dialog) {
    dialog.close();
  }
});
function navigateResults(event) {
  const choices = [input, ...results.querySelectorAll("a")];
  const current = choices.indexOf(document.activeElement);
  if (event.key === "Enter" && current === 0) {
    event.preventDefault();
    choices[1]?.click();
  } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    const offset = event.key === "ArrowDown" ? 1 : -1;
    choices[(current + offset + choices.length) % choices.length].focus();
  }
}
document.addEventListener("keydown", (event) => {
  if (dialog.open) {
    navigateResults(event);
    return;
  }
  if (event.key === "Escape" && nav.classList.contains("open")) {
    toggleMenu(false);
    menu.focus();
  }
  if (
    event.key === "/" ||
    ((event.metaKey || event.ctrlKey) && event.key === "k")
  ) {
    event.preventDefault();
    openSearch();
  }
});
const sections = [...document.querySelectorAll("article h2")];
const anchors = [...document.querySelectorAll("aside a")];
function highlightSection() {
  const active = sections.findLastIndex(
    (section) => section.getBoundingClientRect().top <= 150
  );
  for (const [index, anchor] of anchors.entries()) {
    anchor.classList.toggle("active", index === active);
  }
}
if (anchors.length) {
  highlightSection();
  document.addEventListener("scroll", highlightSection, { passive: true });
}
