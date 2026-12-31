const el = (id) => document.getElementById(id);
const historyValues = [];
let lastSample = 0;

function draw(value) {
  historyValues.push(value);
  if (historyValues.length > 60) historyValues.shift();
  const canvas = document.querySelector("canvas");
  const context = canvas.getContext("2d");
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = getComputedStyle(el("pressure_percent")).color;
  historyValues.forEach((point, i) => {
    const height = Math.round(point * canvas.height / 100);
    context.fillRect(i * 25, canvas.height - height, 21, height);
  });
}

async function refresh() {
  try {
    const response = await fetch("/status", { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (!response.ok) throw new Error();
    const sample = await response.json();
    const done = sample.succeeded + sample.failed;
    const total = sample.pending + done;
    el("count").textContent = [done.toLocaleString(), "of", total.toLocaleString(), "pages completed"].join(" ");
    el("progress").value = total ? done / total : 0;
    el("waiting").textContent = (sample.pending - sample.leased).toLocaleString();
    for (const key of ["leased", "succeeded", "failed"]) el(key).textContent = sample[key].toLocaleString();
    for (const key of ["cpu_percent", "memory_percent", "pressure_percent"]) el(key).textContent = sample[key] + "%";
    if (sample.timestamp !== lastSample) draw(sample.pressure_percent);
    lastSample = sample.timestamp;
    el("state").textContent = "Updated " + new Date(sample.timestamp * 1000).toLocaleTimeString();
  } catch {
    el("state").textContent = "Disconnected · showing last sample";
  } finally {
    setTimeout(refresh, 1000);
  }
}

refresh();
