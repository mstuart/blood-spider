const workloadButtons = document.querySelectorAll("[data-workload]");
const metric = document.querySelector("#measure");
const cold = metric.querySelector('[value="cold_median_ms"]');
function display(workload) {
  cold.disabled = workload !== "small";
  if (cold.disabled && metric.value === cold.value) {
    metric.value = "median_ms";
  }
  for (const button of workloadButtons) {
    button.setAttribute(
      "aria-pressed",
      String(button.dataset.workload === workload)
    );
  }
  for (const chart of document.querySelectorAll("[data-series]")) {
    chart.hidden =
      chart.dataset.series !== workload || chart.dataset.stat !== metric.value;
  }
}
for (const option of workloadButtons) {
  option.addEventListener("click", () => display(option.dataset.workload));
}
metric.addEventListener("change", () =>
  display(
    document.querySelector('[data-workload][aria-pressed="true"]').dataset
      .workload
  )
);
display("titles");

const evaluations = document.querySelectorAll("[data-reading]");
for (const option of evaluations) {
  option.addEventListener("click", () => {
    for (const control of evaluations) {
      control.setAttribute("aria-pressed", String(control === option));
    }
    for (const panel of document.querySelectorAll("[data-panel]")) {
      panel.hidden = panel.dataset.panel !== option.dataset.reading;
    }
  });
}
