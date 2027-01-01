const page = document.documentElement;
const theme = document.querySelector("#theme");
const menu = document.querySelector("#menu");
const nav = document.querySelector("#site-nav");
const dialog = document.querySelector("dialog");
const input = dialog.querySelector("input");
const results = dialog.querySelector("#results");
const searchStatus = dialog.querySelector('[role="status"]');
function toggleMenu(open) {
  nav.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  if (open) {
    nav.querySelector("a").focus();
  }
}
menu.addEventListener("click", () =>
  toggleMenu(!nav.classList.contains("open"))
);
function closeOutsideMenu(event) {
  if (
    nav.classList.contains("open") &&
    !event.target.closest("#menu, #site-nav")
  ) {
    toggleMenu(false);
  }
}
function returnToMenu() {
  if (nav.classList.contains("open")) {
    toggleMenu(false);
    menu.focus();
  }
}
document.addEventListener("click", closeOutsideMenu);
document.addEventListener("focusin", closeOutsideMenu);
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
  const visible = entries.slice(0, 10);
  for (const entry of visible) {
    const link = document.createElement("a");
    link.href = entry.href;
    link.textContent = entry.title;
    const group = document.createElement("small");
    group.textContent = entry.area;
    link.append(group);
    link.addEventListener("click", () => dialog.close());
    results.append(link);
  }
  const count = entries.length;
  searchStatus.classList.toggle("visually-hidden", count > 0);
  if (!count) {
    searchStatus.textContent = "No results. Try “witness” or “crawl”.";
  } else if (count > visible.length) {
    searchStatus.textContent = `Showing ${visible.length} of ${count} results.`;
  } else {
    searchStatus.textContent = count === 1 ? "1 result." : `${count} results.`;
  }
}
function openSearch() {
  returnToMenu();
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
  if (event.key === "Escape") {
    returnToMenu();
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
const anchors = document.querySelectorAll("aside a, .jump a");
let currentSection;
function highlightSection() {
  const active = sections.findLast(
    (section) => section.getBoundingClientRect().top <= 150
  );
  if (active === currentSection) {
    return;
  }
  currentSection = active;
  for (const anchor of anchors) {
    if (active && anchor.hash === `#${active.id}`) {
      anchor.setAttribute("aria-current", "location");
    } else {
      anchor.removeAttribute("aria-current");
    }
  }
}
if (anchors.length) {
  highlightSection();
  document.addEventListener("scroll", highlightSection, { passive: true });
}
