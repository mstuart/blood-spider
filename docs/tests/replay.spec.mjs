import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

test.use({ javaScriptEnabled: false, viewport: { width: 320, height: 790 } });

for (const route of ["report", "benchmarks"]) {
  test(`show reader and worker results on ${route} without scripts`, async ({
    page,
  }) => {
    await page.goto(`/${route}.html#body-replay`);
    const region = page.locator("#region-coverage");
    const results = JSON.parse(
      await readFile("../benchmarks/regions/results.json", "utf8")
    );
    await expect(region.locator("tbody td")).toHaveText(
      ["candidate", "previous", "trafilatura"].flatMap((key) => {
        const row = results.summary.readers[key];
        return [
          row.site_f1.toFixed(4),
          row.site_four.toFixed(4),
          String(row.zero_tokens),
        ];
      })
    );
    const bounds = results.summary.paired.candidate_minus_trafilatura.paired95;
    await expect(region).toContainText(
      `from ${bounds[0].toFixed(4)} to ${bounds[1].toFixed(4)}`
    );
    const { summary: replay } = JSON.parse(
      await readFile("../benchmarks/regions/references.json", "utf8")
    );
    const delta = replay.candidate_minus["spider_0.33.0"].word;
    await expect(region).toContainText(
      `Spider 0.38 scored ${replay.readers.candidate.word.site_f1.toFixed(4)}`
    );
    await expect(region).toContainText(
      `rose on ${delta.better} pages, fell on ${delta.worse}`
    );
    const stories = page.locator("#story-bodies");
    const crawl = page.locator("#mixed-crawls");
    const { groups: mixedGroups, config } = JSON.parse(
      await readFile("../benchmarks/mixed_rolling/results.json", "utf8")
    );
    const rates = [];
    for (const scheme of ["http", "https"]) {
      for (const jobs of [4, 16]) {
        const { summary } = mixedGroups[`mixed/${scheme}/${jobs}`];
        for (const name of config.cases[scheme]) {
          const run = summary[name];
          const wins = summary.ratios[`${name}_over_peer`]?.active_pps.faster;
          rates.push(
            name === "peer" ? "Python" : name,
            run.pps.toFixed(0),
            run.active_pps.toFixed(0),
            wins === undefined ? "—" : `${wins}/8`
          );
        }
      }
    }
    await expect(crawl.locator("tbody td")).toHaveText(rates);
    await expect(crawl).toContainText("28.6%");
    const recent = JSON.parse(
      await readFile("../benchmarks/publishers/layouts40.json", "utf8")
    ).summary.markdown;
    const older = JSON.parse(
      await readFile("../benchmarks/daniel/layouts40.json", "utf8")
    ).summary.readers;
    await expect(stories).toContainText(older.article.site_f1.toFixed(4));
    await expect(stories).toContainText(
      `no body on ${older.text.statuses.empty} pages`
    );
    const publisher = page.locator("#publisher-articles");
    const publisherSummary = JSON.parse(
      await readFile("../benchmarks/publishers/results.json", "utf8")
    ).summary;
    await expect(stories.locator("tbody td")).toHaveText(
      [
        recent,
        publisherSummary.readers.trafilatura,
        older.text,
        older.trafilatura,
      ].map((entry) => entry.site_f1.toFixed(4))
    );
    await expect(publisher.locator("tbody td")).toHaveText(
      ["candidate", "previous", "trafilatura"].flatMap((name) => {
        const reader = publisherSummary.readers[name];
        return [reader.site_f1, reader.site_four, reader.page_f1].map((v) =>
          v.toFixed(4)
        );
      })
    );
    const [low, high] =
      publisherSummary.paired.candidate_minus_trafilatura.paired95;
    await expect(publisher).toContainText(
      `from ${low.toFixed(4)} to ${high.toFixed(4)}`
    );
    const news = page.locator("#historical-news");
    const { summary } = JSON.parse(
      await readFile("../benchmarks/daniel/results.json", "utf8")
    );
    await expect(news.locator("tbody td")).toHaveText(
      ["candidate", "previous", "trafilatura"].flatMap((key) => {
        const reader = summary.readers[key];
        return [
          reader.site_f1.toFixed(4),
          reader.page_f1.toFixed(4),
          String(reader.statuses.empty),
        ];
      })
    );
    const [lower, upper] = summary.paired.candidate_minus_trafilatura.paired95;
    await expect(news).toContainText(
      `from ${lower.toFixed(4)} to ${upper.toFixed(4)}`
    );
    const changedNews = page.locator("#news-replay");
    const newsData = JSON.parse(
      await readFile("../benchmarks/daniel/development.json", "utf8")
    );
    const previews = JSON.parse(
      await readFile("../benchmarks/daniel/previews.json", "utf8")
    );
    await expect(changedNews.locator("tbody td")).toHaveText(
      [newsData.baseline, newsData.current, previews.current].flatMap(
        (group) => [
          group.word.by_site.toFixed(4),
          group.four.by_site.toFixed(4),
          String(group.statuses.empty),
        ]
      )
    );
    const listings = JSON.parse(
      await readFile("../benchmarks/webmain/listings32.json", "utf8")
    );
    await expect(changedNews).toContainText(
      listings.scores.later_filtered.word.toFixed(4)
    );
    const known = page.locator("#known-pages");
    const latest = JSON.parse(
      await readFile("../benchmarks/webmain/panels.json", "utf8")
    );
    await expect(known).toContainText("0.33");
    const knownRows = known.getByRole("table").locator("tbody tr");
    await expect(knownRows.locator("td:nth-of-type(2)")).toHaveText(
      ["initial_md", "later_md", "initial_text", "later_text"].map((key) =>
        latest.scores[key].current.toFixed(4)
      )
    );
    const structure = page.locator("#markdown-structure");
    const { scores } = JSON.parse(
      await readFile("../benchmarks/markdown/results.json", "utf8")
    );
    await expect(structure.locator("tbody td")).toHaveText(
      [
        "spider_2",
        "spider_1",
        "pandoc",
        "markdownify",
        "markdownify_callback",
        "html2text",
      ].flatMap((id) =>
        ["code", "languages", "headings", "links", "tables"].map((field) =>
          String(scores[id].passed[field])
        )
      )
    );
    const unfamiliar = page.locator("#unfamiliar");
    await expect(unfamiliar).toContainText("0.8260");
    await expect(unfamiliar).toContainText("0.8699");
    await expect(unfamiliar).toContainText("-0.0116");
    const memory = page.locator("#https-memory");
    const { groups } = JSON.parse(
      await readFile("../benchmarks/refill_memory/incremental.json", "utf8")
    );
    await expect(memory.locator("tbody td")).toHaveText(
      ["small", "medium"].flatMap((key) =>
        ["window64", "incremental", "peer"].map((mode) =>
          (groups[`${key}/https`].summary[mode].tree_pss_kib / 1024).toFixed(1)
        )
      )
    );
    const delays = page.locator("#rolling-delays");
    const schedules = JSON.parse(
      await readFile("../benchmarks/scheduling/results.json", "utf8")
    );
    const profiles = ["small", "medium", "uniform", "sparse"].map(
      (key) => schedules.groups[key].summary
    );
    await expect(
      delays.locator("table").first().locator("tbody td")
    ).toHaveText(
      profiles.flatMap((s) => [
        s.plain_fixed.elapsed_ms.toFixed(1),
        s.plain_rolling.elapsed_ms.toFixed(1),
        `${s.plain_rolling_faster}/8`,
      ])
    );
    await delays.locator("summary").click();
    await expect(delays.locator("details tbody td")).toHaveText(
      profiles.flatMap((s) =>
        ["child_ms", "cpu_ms"].map(
          (key) =>
            `${s.plain_fixed[key].toFixed(1)} / ${s.plain_rolling[key].toFixed(1)}`
        )
      )
    );
    const earlyRefill = page.locator("#early-refill");
    const measurements = [];
    const comparisons = await Promise.all(
      ["refill", "repeat", "third"].map((name) =>
        readFile(`../benchmarks/rolling_buffer/${name}.json`, "utf8")
      )
    );
    for (const rawReport of comparisons) {
      const { small, medium } = JSON.parse(rawReport).groups;
      for (const { summary: elapsed } of [small, medium]) {
        for (const mode of ["before_rolling", "after_rolling", "after_fixed"]) {
          measurements.push(elapsed[mode].elapsed_ms.toFixed(1));
        }
      }
    }
    await expect(earlyRefill.locator("tbody td")).toHaveText(measurements);
    const refill = page.locator("#refills");
    const wider = JSON.parse(
      await readFile("../benchmarks/window_tail/wider.json", "utf8")
    );
    const rolling = JSON.parse(
      await readFile("../benchmarks/window_tail/rolling.json", "utf8")
    );
    await expect(refill).toContainText(
      wider.runs["https/sparse"].summary.window64.service_span_ms.toFixed(2)
    );
    await expect(refill).toContainText(
      rolling.runs["http/sparse"].summary.rolling.service_span_ms.toFixed(2)
    );
    await expect(refill.getByRole("row")).toHaveCount(7);
    const deep = page.locator("#deep-pages");
    await expect(deep).toContainText("0.8457");
    await expect(deep).toContainText("0.8513");
    const sparse = page.locator("#slow-pages");
    await expect(sparse).toContainText("342.36");
    await expect(sparse).toContainText("228.12");
    const mixed = page.locator("#mixed-first");
    await expect(mixed).toContainText("0.7267");
    await expect(mixed).toContainText("0.8532");
    await expect(mixed).toContainText("0.8528");
    const later = page.locator("#mixed-later");
    await expect(later).toContainText("0.8617");
    await expect(later).toContainText("0.8257");
    await expect(later).toContainText("0.8313");
    await expect(later).toContainText("set aside 212 pages");
    const fields = page.locator("#attribute-coverage");
    await expect(fields).toContainText("3,195");
    await expect(fields).toContainText("428");
    const windows = page.locator("#small-windows");
    await expect(windows).toContainText("336.14");
    await expect(windows).toContainText("1032.67");
    const first = page.locator("#first-295");
    await expect(first).toContainText("0.9287");
    await expect(first).toContainText("0.9442");
    await expect(first).toContainText("includes zero");
    const revised = page.locator("#revised-295");
    await expect(revised).toContainText("0.9605");
    await expect(revised).toContainText("5.99%");
    await expect(revised).toContainText("known articles");
    const reader = page.locator("#body-replay");
    await expect(reader).toContainText("0.9356");
    await expect(reader).toContainText("0.9239");
    await expect(reader).toContainText("during development");
    const section = page.locator("#baseline-index");
    const samples = JSON.parse(
      await readFile("../benchmarks/indexing/results.json", "utf8")
    );
    const rows = section.getByRole("table").locator("tbody tr");
    await expect(rows).toHaveCount(4);
    const expected = ["schema", "strict", "recover", "sparse"].map((mode) => {
      const times = samples.rows
        .map((trial) => trial[mode].find(([name]) => name === "0.22.0")[1])
        .sort((a, b) => a - b);
      const median = (times[17] + times[18]) / 2e6;
      return median.toFixed(2);
    });
    await expect(rows.locator("td:nth-of-type(2)")).toHaveText(expected);
    const fit = await Promise.all(
      [
        structure,
        known,
        unfamiliar,
        memory,
        earlyRefill,
        refill,
        deep,
        sparse,
        mixed,
        later,
        fields,
        windows,
        first,
        revised,
        reader,
        section,
      ].map((node) =>
        node.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)
      )
    );
    expect(fit).not.toContain(false);
  });
}
