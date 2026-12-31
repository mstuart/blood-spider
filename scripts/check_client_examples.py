"""Exercise the session guide from a clean directory with release packages."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile

from package import VERSION

ROOT = Path(__file__).resolve().parents[1]


def blocks():
    guide = (ROOT / "docs/integrations.md").read_text(encoding="utf8")
    first, rest = guide.split("### Reuse a worker across batches")
    sessions = rest.split("### Use several approved layouts")[0]

    def snippet(text, language):
        pattern = rf"```{language}\n(.*?)\n```"
        (code,) = re.findall(pattern, text, flags=re.DOTALL)
        return code

    python = snippet(first, "python").split("for page in Spider")[0]
    js = snippet(first, "js").split("const results =")[0]
    rust = snippet(first, "rust").split("    let rule =")[0]
    return (
        python + snippet(sessions, "python"),
        js.replace("./bindings/javascript/index.js", "blood-spider") + snippet(sessions, "js"),
        rust + snippet(sessions, "rust") + "\n    Ok(())\n}\n",
    )


def client_example(language, fence, subject):
    guide = (ROOT / "bindings" / language / "README.md").read_text(encoding="utf8")
    section = guide.split(f"## Reuse a {subject} worker\n")[1].split("\n## ")[0]
    (snippet,) = re.findall(rf"```{fence}\n(.*?)\n```", section, flags=re.DOTALL)
    return snippet


def exercise(directory, binary, work):
    base = f"blood-spider-{VERSION}"
    env = {**os.environ, "SPIDER_BIN": str(binary)}

    def run(*command):
        return subprocess.run(
            command, cwd=work, env=env, check=True, text=True, stdout=subprocess.PIPE, timeout=300
        ).stdout

    examples = work / "examples"
    examples.mkdir()
    for name in ("original.html", "moved.html", "changed.html", "product.json"):
        shutil.copyfile(ROOT / "examples" / name, examples / name)
    run(binary, "record", "examples/original.html", "--schema", "examples/product.json",
        "--output", "product-snapshot.json")
    py, js, rust = blocks()

    # Load only files from the published packages. Ignore the developer's
    # site-packages, source directory and Python path.
    wheel = directory / f"blood_spider-{VERSION}-py3-none-any.whl"
    with ZipFile(wheel) as archive:
        archive.getinfo("blood_spider/py.typed")
    (work / "example.py").write_text(
        f"import sys\nsys.path.insert(0, {str(wheel)!r})\n" + py, encoding="utf8"
    )
    python_out = run(sys.executable, "-I", "-S", "-B", "example.py")

    with tarfile.open(directory / f"{base}.tgz", "r:gz") as archive:
        archive.extractall(work / "node_modules", filter="data")
    (work / "node_modules/package").rename(work / "node_modules/blood-spider")
    (work / "example.mjs").write_text(js, encoding="utf8")
    node_out = run("node", "example.mjs")

    with tarfile.open(directory / f"{base}.crate", "r:gz") as archive:
        archive.extractall(work, filter="data")
    crate = work / base
    (work / "src").mkdir()
    (work / "src/main.rs").write_text(rust, encoding="utf8")
    (work / "Cargo.toml").write_text(
        '[package]\nname="guide"\nversion="0.1.0"\nedition="2021"\n'
        f'[dependencies]\nblood-spider = {{ path = "{base}" }}\n', encoding="utf8"
    )
    shutil.copyfile(crate / "Cargo.lock", work / "Cargo.lock")
    rust_out = run("cargo", "run", "--quiet", "--offline")

    for subject in ("Markdown", "JSON-LD"):
        (work / "reuse.py").write_text(
            f"import sys\nsys.path.insert(0, {str(wheel)!r})\n" + client_example("python", "python", subject),
            encoding="utf8",
        )
        (work / "reuse.mjs").write_text(client_example("javascript", "js", subject), encoding="utf8")
        (work / "src/main.rs").write_text(client_example("rust", "rust", subject), encoding="utf8")
        for output in (
            run(sys.executable, "-I", "-S", "-B", "reuse.py"),
            run("node", "reuse.mjs"),
            run("cargo", "run", "--quiet", "--offline"),
        ):
            if subject == "JSON-LD":
                if output.splitlines() != ["/story", "invalid_json", "/story"]:
                    raise ValueError("JSON-LD worker lost a pointer or a script issue")
            elif not output.startswith("# Routes\n") or "Bay" not in output or "Menu" in output:
                raise ValueError("Markdown session example did not preserve the heading and body")
        print(f"Python, Node.js and Rust {subject} session examples passed")

    for name, result, expected in (
        ("Python", python_out, ["FN-01 29.0 recovered", "FN-01 None conflict"]),
        ("Node.js", node_out, ["FN-01 29 recovered", "FN-01 null conflict"]),
        ("Rust", rust_out, ["FN-01 29.0 Recovered", 'FN-01 null Review("conflict")']),
    ):
        if result.splitlines() != expected:
            raise ValueError(f"{name} guide produced unexpected prices or statuses: {result!r}")
        print(f"{name} release session recovered 29 and withheld the conflicting price")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        exercise(args.directory.resolve(strict=True), args.binary.resolve(strict=True), Path(temp))
