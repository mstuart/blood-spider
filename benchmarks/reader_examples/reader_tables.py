"""Render only verified paired reports. Keep page counts separate from site averages."""

METRICS = ("word", "four")


def table(labels, rows):
    def line(cells):
        return "| " + " | ".join(map(str, cells)) + " |"

    return "\n".join([line(labels), line(["---"] + ["---:"] * (len(labels) - 1)),
                      *(line(row) for row in rows)])


def score_row(label, readers, paired, *, sites=False, regional=False):
    def pair(field):
        return " / ".join(field(reader) for reader in readers)

    def f1(metric):
        return pair(lambda r: f"{r[metric]['site_f1'] if sites else r[metric + '_f1']:.5f}")

    def counts(metric):
        keys = ("better", "worse", "tied") if regional else ("wins", "losses", "ties")
        return " / ".join(f"{paired[metric][key]:,}" for key in keys)

    if sites:
        empty = pair(lambda r: str(r["statuses"]["empty"]))
        failures = pair(lambda r: str(r["statuses"]["error"] + r["statuses"].get("timeout", 0)))
    else:
        empty = pair(lambda r: str(r["empty"]))
        failures = pair(lambda r: str(r["errors"]))
    return [label, f1("word"), f1("four"), empty, failures, counts("word"), counts("four")]


def interval_row(label, intervals):
    return [label, *(" to ".join(f"{x:+.5f}" for x in intervals[k]) for k in METRICS)]


def timing_row(label, workers, left, right="trafilatura"):
    def memory(reader):
        key = "retained_pss_kib" if "retained_pss_kib" in reader else "median_retained_pss_kib"
        return f"{reader[key] / 1024:.1f}"

    pair = (workers[left], workers[right])
    return [label, *(f"{r['pages_s']:.1f}" for r in pair), *map(memory, pair)]


def markdown(result):
    reports = result["summaries"]
    articles = reports["articles"]
    scores, intervals, timing = [], [], []
    for label, key, mode in (
        ("775 articles", None, "default"),
        ("Same 775 with retry", None, "resolve_streams"),
        ("330 development articles", "development330", "default"),
        ("295 comparison articles", "comparison295", "default"),
        ("150 replay articles", "replay150", "default"),
    ):
        group = articles["groups"][key] if key else articles["pooled"]
        paired = group["paired"][mode + "_minus_trafilatura"]
        pair = [group["readers"][reader] for reader in (mode, "trafilatura")]
        scores.append(score_row(label, pair, paired))
        intervals.append(interval_row(label, paired["interval_95"]))
        if not key:
            timing.append(timing_row(label, articles["timing"]["workers"], mode))
    timing.append(timing_row("150 replay articles", reports["replay"]["readers"], "article"))

    for label, key in (("253 mixed development pages", "mixed_sites"), ("102 mixed transfer pages", "transfer")):
        group = reports["mixed"]["groups"][key]
        paired = result["mixed_intervals"][key]
        pair = [group["readers"][reader] for reader in ("after", "trafilatura")]
        scores.append(score_row(label, pair, paired, sites=True))
        intervals.append(interval_row(label, {k: paired[k]["site_interval_95"] for k in METRICS}))
        timing.append(timing_row(label, group["timing"], "after"))

    regions = reports["regions"]
    other = "trafilatura_2.4.0"
    pair = [regions["readers"][reader] for reader in ("candidate", other)]
    scores.append(score_row("5,593 WebMainBench pages", pair, regions["candidate_minus"][other],
                            sites=True, regional=True))
    timing.append(timing_row("128 WebMainBench pages", reports["efficiency"]["readers"], "spider"))
    timing.append(timing_row("150 articles vs Go Readability", reports["go"]["workers"], "article", "go"))

    return "\n\n".join([
        f"Spider executable SHA-256 `{result['spider']}`",
        "### How accurate were the readers?",
        "Each pair lists Spider first and Trafilatura 2.4.0 second. Each article has equal weight. "
        "Mixed pages use equal site weights. Wins, losses and ties count individual pages. "
        "Empty answers and errors score zero. Errors include timeouts. "
        "WebMainBench uses archived Trafilatura answers.",
        table(["Sample", "Word F1", "Four-token F1", "Empty", "Errors", "Word wins / losses / ties",
               "Four-token wins / losses / ties"], scores),
        "### How uncertain are the WCXB differences?",
        "Paired 95% intervals show Spider minus Trafilatura. We resampled whole sites 10,000 times.",
        table(["Sample", "Word F1 difference", "Four-token F1 difference"], intervals),
        "### How fast were the readers?",
        "Both workers ran live. The peer is Trafilatura except in the last row. "
        "Warm throughput excludes startup and downloads. Memory is median proportional set size "
        "after a pass. Peak usage can be higher.",
        table(["Sample", "Spider pages/s", "Peer pages/s", "Spider MiB", "Peer MiB"], timing),
    ])
