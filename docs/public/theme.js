try {
  document.documentElement.dataset.theme =
    localStorage.getItem("blood-theme") ??
    (window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light");
} catch {
  document.documentElement.dataset.theme = "light";
}
