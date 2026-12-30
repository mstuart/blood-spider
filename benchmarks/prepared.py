"""Compare warm native API calls on the same saved HTML, checking every result."""
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXAMPLES = ROOT / "examples"
WARMUP = 10
SAMPLES = 100


def build(folder):
    shutil.copytree(ROOT / "src", folder / "src")
    for name in ("package.blood", "package.lock"):
        shutil.copy(ROOT / name, folder)
    main = folder / "src/main.blood"
    main.write_text(main.read_text().replace("pub fn main()", "pub fn cli()"))
    shutil.copy(HERE / "prepared.blood", folder / "src/benchmark_main.blood")
    subprocess.run(["blood", "build", "--release", "--frozen", "--offline", "-o", "bench"],
                   check=True, cwd=folder)
    return folder / "bench"


def measure(binary, path, spec):
    data = subprocess.check_output([binary, path, spec, str(WARMUP + SAMPLES)], text=True)
    samples = [json.loads(line) for line in data.splitlines()]
    if len(samples) != 2 * (WARMUP + SAMPLES):
        raise ValueError("incomplete output")
    for index, task in enumerate(("extract", "read four outputs"), 1):
        medians = []
        for reuse in (False, True):
            times = [row[index] for row in samples if row[0] is reuse][WARMUP:]
            if len(times) != SAMPLES or min(times) <= 0:
                raise ValueError("invalid measurements")
            medians.append(statistics.median(times) / 1000)
        print(f"{path.name:16} {task:18} {medians[0]:9.2f} {medians[1]:9.2f}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        bench = build(Path(temp))
        print(f"{'Input':16} {'Median µs':18} {'one-shot':>9} {'reuse':>9}")
        for name in ("original", "changed", "moved"):
            measure(bench, EXAMPLES / f"{name}.html", (EXAMPLES / "product.json").read_text())
        for name in ("article", "discover", "jsonld"):
            measure(bench, EXAMPLES / f"{name}.html", '{"fields":[{"name":"title","css":"h1"}]}')
        catalog = Path(temp) / "catalog.html"
        catalog.write_text("".join(
            f'<article data-sku="FN-{i}"><h1>Field Notes {i}</h1>'
            f'<span class="price" itemprop="price">{i}.00</span></article>'
            for i in range(100)
        ))
        measure(bench, catalog, (EXAMPLES / "product.json").read_text())
