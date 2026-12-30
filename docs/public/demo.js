const options = [...document.querySelectorAll("[data-scenario]")];
const htmlButton = document.querySelector("#html-toggle");
const inspector = document.querySelector("#inspector");

function inspect(scenario) {
  inspector.classList.add("inspected");
  for (const item of document.querySelectorAll("[data-case]")) {
    item.hidden = item.dataset.case !== scenario;
  }
  for (const button of options) {
    const visible = button.dataset.scenario === scenario;
    button.setAttribute("aria-pressed", String(visible));
    const panel = document.querySelector(
      `#${button.getAttribute("aria-controls")}`
    );
    panel.hidden = !visible;
  }
}

for (const button of options) {
  button.addEventListener("click", () => inspect(button.dataset.scenario));
}
htmlButton.addEventListener("click", () => {
  const active = inspector.classList.toggle("show-html");
  htmlButton.setAttribute("aria-pressed", String(active));
});
