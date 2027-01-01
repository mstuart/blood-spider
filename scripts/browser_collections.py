"""Loopback fixtures for dynamic lists in browser plans and live sessions."""

import json
from pathlib import Path
import subprocess

from browser_smart import browser_env

ROOT = Path(__file__).resolve().parents[1]


def fixture(path, remote):
    if path == "/browser-collection.html":
        return (ROOT / "examples/browser-collection.html").read_text(encoding="utf-8")
    if path == "/browser-rows.html":
        return (ROOT / "examples/browser-rows.html").read_text(encoding="utf-8")
    if path == "/pager":
        # Only the attribute changes on page two. The button label and
        # selected row are identical, so a lost pageAttr would stall here.
        return """<!doctype html><p>Ink</p><button data-page="1">Next</button>
          <script>
            document.querySelector("button").onclick = function () {
              const page = ++this.dataset.page;
              history.replaceState({}, "", "?page=" + page);
              if (page === 3) {
                document.querySelector("p").textContent = "Pen";
                this.disabled = true;
              }
            };
          </script>"""
    if path == "/duplicates":
        return ('<p data-id="__proto__" title="">First</p>' * 2 +
                '<p data-id="constructor">Second</p>' +
                '<p data-id="__proto__">Changed</p>' * 2)
    if path == "/blank-key":
        return '<p data-id=" ">Missing</p>'
    if path == "/conflicts":
        return "".join(f'<p data-id="same">{i}</p>' for i in range(102))
    if path == "/replace":
        return """<!doctype html><html lang="en"><body>
          <x-list></x-list><aside></aside>
          <script>
            const outer = document.querySelector("x-list").attachShadow({mode: "open"});
            outer.innerHTML = "<x-row></x-row><button>More</button>";
            const root = outer.querySelector("x-row").attachShadow({mode: "open"});
            const hidden = document.querySelector("aside").attachShadow({mode: "closed"});
            hidden.innerHTML = "<b>" + [123, 987].join("-") + "</b>";
            const button = outer.querySelector("button");
            root.innerHTML = "<i>One</i><i>One</i>";
            let turn = 0;
            button.onclick = async () => {
              button.disabled = true;
              fetch("/private/items").catch(() => {});
              fetch("REMOTE/trap").catch(() => {});
              fetch("/change", {method: "POST"}).catch(() => {});
              const reply = await fetch("/note");
              const check = await reply.text();
              root.innerHTML = "<i>Loading</i>";
              setTimeout(() => {
                root.innerHTML = ++turn === 1 ? "<i>One</i><i>Two</i>" : "<i>Three " + check + "</i>";
                if (turn === 1) setTimeout(() => button.disabled = false, 350);
              }, 40);
            };
          </script>""".replace("REMOTE", remote)
    if path == "/slots":
        return """<!doctype html><html lang="en"><body>
          <x-feed><span slot="caption">Named</span><b>Default</b><i slot="unused">Skipped</i></x-feed>
          <script>
            const root = document.querySelector("x-feed").attachShadow({mode: "open"});
            root.innerHTML = '<x-inner><slot></slot><slot name="caption">Unused fallback</slot></x-inner>';
            const inner = root.querySelector("x-inner").attachShadow({mode: "open"});
            inner.innerHTML = '<article><slot></slot><slot name="none">Fallback</slot></article>' +
                '<input type="password"><textarea></textarea><x-private></x-private>';
            inner.querySelector("x-private").attachShadow({mode: "closed"}).textContent = [123, 987].join("-");
            document.currentScript.remove();
          </script>"""
    if path == "/scroll":
        return """<!doctype html><body style="height: 2000px">
          <p>First</p><script>
            let calls = 0;
            window.onscroll = () => {
              if (++calls > 2) return;
              setTimeout(() => {
                document.body.style.height = (2000 + 1000 * calls) + "px";
                document.querySelector("p").textContent = calls === 1 ? "Second" : "Third";
              }, 250);
            };
          </script>"""
    if path == "/ticker":
        return """<main></main><script>
          const list = document.querySelector("main");
          const cells = Array.from({length: 100}, () => list.appendChild(document.createElement("i")));
          let generation = 0;
          function refresh() {
            generation++;
            for (const cell of cells) cell.textContent = cell.dataset.tick = generation;
          }
          refresh();
          setInterval(refresh, 5);
        </script>"""
    if path == "/control-refresh":
        return """<p>First</p><button disabled>More</button><script>
          const button = document.querySelector("button");
          const label = document.querySelector("p");
          // Wait for a stable sample before replacing the first value.
          // On a busy runner a timer started at load can expire before
          // the browser has even read this list for the first time.
          let firstRead;
          const text = Object.getOwnPropertyDescriptor(Node.prototype, "textContent");
          Object.defineProperty(label, "textContent", {
            configurable: true,
            get() {
              firstRead ??= performance.now();
              if (performance.now() - firstRead >= 150) {
                delete label.textContent;
                setTimeout(() => {
                  label.textContent = "Second";
                  button.disabled = false;
                }, 25);
              }
              return text.get.call(label);
            }
          });
          button.onclick = () => label.textContent = "Third";
        </script>"""
    if path == "/byte-limit":
        return """<i></i><i></i><i>x</i><script>
          document.querySelector("i").textContent = "x".repeat(262140);
        </script>"""
    if path == "/quiet":
        return """<p>Pending</p><p>Pending</p><aside></aside><button hidden>Hidden</button>
          <script>
            setTimeout(() => document.querySelector("p").textContent = "Changed", 75);
            setTimeout(() => document.querySelector("p").textContent = "Ready", 190);
            setInterval(() => document.querySelector("aside").textContent = performance.now(), 10);
          </script>"""
    if path == "/big-shadow":
        return """<x-big></x-big><script>
          document.querySelector("x-big").attachShadow({mode: "open"}).textContent = 'x'.repeat(2097152);
        </script>"""
    if path == "/ambiguous":
        return "<i>One</i><button>More</button><button>Unrelated</button>"
    if path == "/many":
        return "<i>a</i>" * 1001
    if path == "/replace-large":
        return """<p data-id="A"></p><button>More</button><script>
          const row = document.querySelector('p');
          row.textContent = 'x'.repeat(140000);
          document.querySelector('button').onclick = () => row.textContent = 'y'.repeat(140000);
        </script>"""
    if path == "/leave":
        return '<p>One</p><a href="/session">Next</a>'


def check_collections(run, site, origin, folder, binary):
    output = Path(folder) / "observations.html"
    example = json.loads((ROOT / "examples/browser-collection.json").read_text())["pages"][0]
    example.update(url=origin + "/browser-collection.html", htmlPath=str(output))
    first, = run(example)
    links = ["/birds/" + name for name in ["swallow", "heron", "osprey", "egret"]]
    assert first["collections"] == [dict(url=example["url"], values=links, rounds=2,
                                         stopReason="control-missing")], first
    assert not output.stat().st_mode & 0o077 and "an egret joined" in output.read_text()
    if binary:
        article = subprocess.check_output([binary, "article", output, "--text"], encoding="utf-8", cwd=ROOT)
        assert "an egret joined" in article and "Recent sightings" not in article, article
        report = json.loads(subprocess.check_output([binary, "discover", output], cwd=ROOT))
        assert {item["url"] for item in report["items"]} == set(links), report

    def page(path, *actions, **options):
        return dict(url=origin + path, actions=actions, **options)

    def check_tick(extraction, count, truncated):
        # The fixture updates the entire list together. No one extraction
        # may contain cells from two generations, even at the limit.
        values = extraction["values"]
        assert len(values) == count and values[0].isdigit() and len(set(values)) == 1, extraction
        assert extraction["truncated"] is truncated

    ticker, many, boundary, refreshed = run(
        page("/ticker", dict(extract="i"), dict(extract="i", attr="data-tick", limit=70)),
        page("/many", dict(extract="i", limit=2)),
        page("/byte-limit", dict(extract="i", limit=2), includeHtml=False),
        page("/control-refresh", dict(collect="p", loadMore="button", stableMs=100,
                                     timeoutMs=2000, maxRounds=1)))
    text, ticks = ticker["extractions"]
    check_tick(text, 100, False)
    check_tick(ticks, 70, True)
    assert many["extractions"] == [dict(url=origin + "/many", values=["a", "a"], truncated=True)]
    prefix, = boundary["extractions"]
    assert prefix["truncated"] and prefix["values"] == ["x" * 262140, ""]
    assert refreshed["collections"] == [dict(url=origin + "/control-refresh", rounds=1,
                                             stopReason="max-rounds", values=["First", "Second", "Third"])], refreshed["collections"]

    typed = [{"type": selector, "text": "temporary-value"} for selector in ["input", "textarea"]]
    flat, = run(page("/slots", *typed, includeShadow="flatten"))
    markup = flat["html"]
    assert markup.startswith('<!DOCTYPE html><html lang="en">')
    assert '<article><b>Default</b><span slot="caption">Named</span>Fallback</article>' in markup, markup
    assert markup.count("Named") == markup.count("Default") == 1
    assert not any(text in markup for text in ("Unused", "Skipped", "temporary-value", "123-987", "<slot"))

    # The replacement fixture fetches a response and re-enables its
    # control on a timer. Use the normal round budget for this success
    # path. The explicit deadline tests below still use short budgets.
    collect = dict(collect="x-list i", loadMore="x-list button", stableMs=150)
    scroll = dict(collect="p", scroll=True, stableMs=100, timeoutMs=800)
    # /scroll schedules its update 250 ms after the scroll event. Allow
    # time for event delivery and a stable sample on busy Chromium runners.
    # An unchanged final window consumes the entire round budget. Give the
    # scrolling pair its own plan so it never borrows the other pages' time.
    delayed_scroll = dict(scroll, timeoutMs=3000)
    feed, limited = run(
        page("/scroll", delayed_scroll, includeHtml=False),
        page("/scroll", dict(delayed_scroll, maxRounds=1)),
        capture="text")
    shadow, plain = run(
        page("/replace", collect, {"extract": "x-list i"}, includeShadow=True),
        page("/replace", dict(collect, limit=2)),
        capture="text")
    quiet, = run(
        page("/quiet", dict(wait="p", minCount=2, stableMs=200), {"extract": "p"},
             dict(collect="p", loadMore="button", timeoutMs=800), dict(scroll, attr="missing")),
        capture="text")
    expected = ["One", "Two", "Three ✓"]
    assert shadow["collections"] == [dict(url=origin + "/replace", values=expected,
                                          rounds=2, stopReason="control-disabled")], shadow
    assert shadow["extractions"][0]["values"] == expected[-1:]
    assert shadow["scriptErrors"] == 0 and shadow["blocked"] >= 6
    assert [item["body"] for item in shadow["network"] if item["type"] == "fetch"] == ["✓", "✓"]
    assert shadow["html"].startswith('<!DOCTYPE html><html lang="en">')
    assert shadow["html"].count('shadowrootmode="open"') == 2 and "<i>Three ✓</i>" in shadow["html"]
    assert "123-987" not in shadow["html"] and "shadowrootmode" not in plain["html"]
    assert plain["collections"] == [dict(url=origin + "/replace", values=expected[:2],
                                         rounds=1, stopReason="limit")]
    assert feed["collections"] == [dict(url=origin + "/scroll", values=["First", "Second", "Third"],
                                        rounds=3, stopReason="no-new-values")], feed
    assert "html" not in feed
    assert limited["collections"] == [dict(url=origin + "/scroll", values=["First", "Second"],
                                           rounds=1, stopReason="max-rounds")]
    assert quiet["extractions"][0]["values"] == ["Ready", "Pending"]
    assert [item["stopReason"] for item in quiet["collections"]] == ["control-hidden", "empty"]

    example = json.loads((ROOT / "examples/browser-rows.json").read_text())["pages"][0]
    path = "/browser-rows.html"
    example.update(url=origin + path)
    keyed, = example["actions"]
    price = dict(keyed, fields={"price": {"selector": ".price"}})
    details = dict(scroll, keyAttr="data-id", fields={"text": {}, "title": {"attr": "title"},
                                                     "missing": {"selector": "a"}})
    products, prices, capped, short, repeated = run(
        example,
        page(path, dict(scroll, collect=".price")),
        page(path, dict(price, limit=3)),
        page(path, dict(price, maxRounds=2)),
        page("/duplicates", dict(details, limit=2)))
    rows = [dict(key=key, fields=dict(name=name, price=value, href="/items/" + key),
                 conflicted=key == "103")
            for key, name, value in [("101", "Ink", "$10"), ("102", "Pen", "$10"),
                                     ("103", "Paper", "$10"), ("104", "Notebook", "$20")]]
    conflicts = [dict(key="103", fields=dict(rows[2]["fields"], price="$12"))]
    assert products["collections"] == [dict(url=example["url"], rows=rows, conflicts=conflicts,
                                             rounds=3, stopReason="no-new-keys")], products
    assert prices["collections"] == [dict(url=example["url"], values=["$10"], rounds=1,
                                           stopReason="no-new-values")], prices
    amounts = [dict(key=r["key"], fields=dict(price=r["fields"]["price"]), conflicted=False) for r in rows]
    assert capped["collections"] == [dict(url=example["url"], rows=amounts[:3], conflicts=[],
                                           rounds=1, stopReason="limit")], capped
    assert short["collections"] == [dict(url=example["url"], rows=amounts, conflicts=[],
                                          rounds=2, stopReason="max-rounds")], short
    duplicate, = repeated["collections"]
    assert duplicate["rounds"] == 0 and duplicate["stopReason"] == "limit"
    assert duplicate["rows"] == [
        dict(key="__proto__", fields=dict(text="First", title="", missing=None), conflicted=True),
        dict(key="constructor", fields=dict(text="Second", title=None, missing=None), conflicted=False)]
    assert duplicate["conflicts"] == [
        dict(key="__proto__", fields=dict(text="Changed", title=None, missing=None))]

    # Invalid actions must fail before the robots check, even on a later page.
    before = len(site.requests)
    for action in [dict(collect="p"), dict(scroll, loadMore="button"), dict(scroll, scroll=1),
                   dict(scroll, maxRounds=21), dict(scroll, limit=101), dict(scroll, stableMs=800),
                   dict(collect, loadMore="button >> secret"), dict(collect, attr="bad attr"),
                   dict(scroll, keyAttr="data-id"), dict(scroll, fields={"title": {}}),
                   dict(details, attr="title"), dict(details, keyAttr="bad attr"),
                   dict(details, fields={}), dict(details, fields=[]), dict(details, fields={"x": None}),
                   dict(details, fields={"x": {"evaluate": "secret"}}),
                   dict(details, fields={"x": {"selector": "a >> secret"}}),
                   dict(details, fields={"x": {"attr": "bad attr"}}),
                   dict(details, fields={"__proto__": {}}), dict(details, fields={"constructor": {}}),
                   dict(details, fields={"x" * 65: {}}), dict(details, fields={f"x{i}": {} for i in range(17)}),
                   dict(wait="p", minCount=0), dict(wait="p", stableMs=1, text="secret"),
                   dict(wait="p", stableMs=5001)]:
        run(page("/session"), page("/quiet", action), success=False)
    run(page("/quiet", includeShadow=True, includeHtml=False), success=False)
    run(page("/quiet", includeShadow="closed"), success=False)
    assert len(site.requests) == before

    late = output.with_suffix(".late")
    incomplete = dict(details, fields={"price": {"selector": ".secret", "required": True}}, timeoutMs=250)
    error = run(page("/duplicates", {"extract": "p"}, incomplete, htmlPath=str(late)), success=False)
    assert "page 1 action 2 failed (collect timeout)" in error and origin not in error, error
    assert not late.exists()

    for mode in ["flatten", True]:
        run(page("/big-shadow", includeShadow=mode), success=False)
    for path, action in [("/ambiguous", dict(collect="i", loadMore="button")),
                         ("/many", dict(collect="i", scroll=True)), ("/large", scroll),
                         ("/byte-limit", dict(extract="i")),
                         ("/replace-large", dict(collect="p", loadMore="button")),
                         ("/quiet", details), ("/blank-key", details), ("/conflicts", details),
                         ("/replace-large", dict(collect="p", keyAttr="data-id",
                                                 fields={"text": {}}, loadMore="button")),
                         ("/leave", dict(collect="p", loadMore="a")),
                         ("/quiet", dict(wait="p", minCount=3, timeoutMs=200)),
                         ("/quiet", dict(wait="aside", stableMs=150, timeoutMs=400))]:
        run(page(path, action, htmlPath=str(late)), success=False)
        assert not late.exists()

    commands = [dict(op="open", url=origin + "/replace"),
                dict(op="wait", selector="x-list i", stableMs=100, minCount=2),
                dict(op="collect", selector="x-list i", loadMore="x-list button"),
                dict(op="capture", includeShadow=True), dict(op="capture", includeShadow="flatten"),
                dict(op="navigate", url=example["url"]),
                dict(op="collect", selector="li", keyAttr="data-id", fields=keyed["fields"],
                     scroll=True, timeoutMs=1200),
                dict(op="navigate", url=origin + "/ticker"),
                dict(op="extract", selector="i", attr="data-tick"),
                dict(op="close")]
    proc = subprocess.run(["node", "renderer/session.mjs", "--browser-origin", origin],
                          input="".join(json.dumps(cmd) + "\n" for cmd in commands), cwd=ROOT,
                          capture_output=True, encoding="utf-8", timeout=20,
                          env=browser_env(binary))
    assert proc.returncode == 0, (proc.returncode, proc.stdout[-2048:], proc.stderr[-2048:])
    opened, waited, found, saved, flat, _, observed, _, ticks, closed = map(json.loads, proc.stdout.splitlines())
    check_tick(ticks, 100, False)
    assert observed["rows"] == rows and observed["conflicts"] == conflicts, observed
    assert observed["stopReason"] == "no-new-keys" and observed["rounds"] == 3
    assert found["session"] == opened["session"] == waited["session"] == saved["session"]
    assert found["values"] == expected and found["rounds"] == 2 and found["stopReason"] == "control-disabled"
    assert "<i>Three ✓</i>" in saved["html"] and closed["closed"]
    assert "<x-row><i>Three ✓</i></x-row>" in flat["html"] and "shadowrootmode" not in flat["html"]
    assert not set(site.requests) & {"/change", "/private/items"}
