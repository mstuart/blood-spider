// Type-check the public declarations. Invalid calls must stay ill-typed.
import type { ReaderOptions, Article, ProseOptions, ProseSession, CrawlPage, CrawlOptions, CrawlStream, CrawlArticle, CrawlCollection, CrawlCollectionOptions } from "./index.js";
import { Spider, SpiderError, type ArchivePage, type ArchiveSession, type JsonLdReport, type JsonLdSession, type Collection, type CollectionOptions, type MarkdownOptions, type MarkdownSession, type SelectorOptions, type ExtractSession, type Page, type Row } from "./index.js";

export function checkError(error: unknown) {
  if (error instanceof SpiderError) {
    const reason: string | undefined = error.pageError;
    // @ts-expect-error Process failures have no page rejection reason.
    const required: string = error.pageError;
  }
}

export async function checkCrawl(spider: Spider, url: string) {
  const options: CrawlOptions = { depth: 1, limit: 25, follow: "a.product", signal: new AbortController().signal };
  const pages: CrawlStream = spider.crawlPages(url, options);
  const first: IteratorResult<CrawlPage, void> = await pages.next();
  for await (const page of pages) {
    const origin: string = page.url;
    const html: string = page.html;
    const status: number = page.status;
    const depth: number = page.depth;
  }
  await pages.close();
  await spider.crawlPages(url).return();
  const fast: CrawlOptions = { jobs: 4, delayMs: 0, retries: 0, requestTimeoutMs: 5000, window: 16 };
  await spider.crawlPages("http://localhost/", { ...fast, rollingPerWorker: true }).close();
  const pooled = new Spider({ httpsPool: "./spider-pool" });
  await pooled.crawlPages("https://example.org/", { ...fast, window: 64, rolling: true }).close();
  // @ts-expect-error The helper is configured on the client.
  spider.crawlPages(url, { httpsPool: "./spider-pool" });
  // @ts-expect-error The helper needs an executable path.
  new Spider({ httpsPool: true });
  // @ts-expect-error Request timeouts are numeric.
  spider.crawlPages(url, { requestTimeoutMs: "5000" });
  // @ts-expect-error The subprocess timeout belongs on Spider.
  spider.crawlPages(url, { timeoutMs: 5000 });
  // @ts-expect-error A window is numeric.
  spider.crawlPages(url, { window: "16" });
  // @ts-expect-error Rolling takes a boolean.
  spider.crawlPages(url, { ...fast, rolling: "false" });
  // @ts-expect-error Per-worker rolling takes a boolean.
  spider.crawlPages(url, { ...fast, rollingPerWorker: 1 });
  // @ts-expect-error Supply a seed URL.
  spider.crawlPages();
  // @ts-expect-error Only a CSS selector is accepted.
  spider.crawlPages(url, { follow: true });
  // @ts-expect-error Depth is numeric.
  spider.crawlPages(url, { depth: "1" });
  // @ts-expect-error Pass the controller's signal, not the controller.
  spider.crawlArticles(url, { signal: new AbortController() });
  // @ts-expect-error The live page stream does not accept custom renderers.
  spider.crawlPages(url, { renderer: "script.js" });
}

export async function checkCrawlReaders(spider: Spider, url: string) {
  const options: CrawlOptions = { follow: "a.story", jobs: 2, delayMs: 0, retries: 0, window: 16, rolling: true };
  const stories: CrawlStream<CrawlArticle> = spider.crawlArticles(url, options);
  const first: IteratorResult<CrawlArticle, void> = await stories.next();
  for await (const record of stories) {
    const source: string = record.source;
    const story: Article = record.article;
    // @ts-expect-error A reader result has no HTML field.
    record.html;
  }
  await stories.close();
  const listing: CrawlCollectionOptions = { ...options, filterControls: true, signal: AbortSignal.timeout(30000) };
  const lists: CrawlStream<CrawlCollection> = spider.crawlCollections(url, listing);
  for await (const record of lists) {
    const source: string = record.source;
    const collection: Collection = record.collection;
    // @ts-expect-error A collection crawl emits only collections.
    record.article;
  }
  await lists.return();
  // @ts-expect-error Only the collection crawl accepts filterControls.
  spider.crawlArticles(url, { filterControls: false });
  // @ts-expect-error The filter is a boolean option.
  spider.crawlCollections(url, { filterControls: "yes" });
  // @ts-expect-error Saved file options cannot change network limits.
  spider.crawlCollections(url, { largeFile: true });
  // @ts-expect-error Reader results cannot be consumed as full pages.
  const pages: CrawlStream = spider.crawlArticles(url);
}

export function checkReaders(spider: Spider, html: string) {
  const large: ReaderOptions = { largeFile: true };
  const story: Promise<Article> = spider.article(html, large);
  const stories: Promise<Page<Article>[]> = spider.articleMany([html], large);
  const options: ProseOptions = { ...large, markdown: true };
  const text: Promise<string> = spider.prose(html);
  const markdown: Promise<Page<string>[]> = spider.proseMany([html], options);
  const worker: ProseSession = spider.proseSession(options);
  const result: Promise<string> = worker.prose(html);
  const batch: Promise<Page<string>[]> = worker.proseMany(new Set([html]));
  const closed: Promise<void> = worker.close();
  spider.markdownSession({ main: true, largeFile: true });
  const focus: MarkdownOptions = { ...large, focus: true };
  spider.markdown(html, focus);
  spider.markdownMany([html], focus);
  spider.markdownSession(focus);
  // @ts-expect-error Focus requires a boolean.
  spider.markdown(html, { focus: "yes" });
  // @ts-expect-error Focus applies only to the Markdown reader.
  spider.proseSession({ focus: true });
  spider.collectionMany([html], { filterControls: true, largeFile: true });
  // @ts-expect-error The session fixes the output format at startup.
  worker.prose(html, options);
  // @ts-expect-error Prose accepts a boolean Markdown flag.
  spider.prose(html, { markdown: "yes" });
  // @ts-expect-error Main content selection is for Markdown.
  spider.proseSession({ main: true });
  // @ts-expect-error Articles have no collection filter.
  spider.article(html, { filterControls: true });
  // @ts-expect-error Sizes are opt-in booleans.
  spider.markdownMany([html], { largeFile: 1 });
  // @ts-expect-error CSS does not support the larger limit.
  spider.css(html, "p", large);
  return { story, stories, text, markdown, result, batch, closed };
}

export function checkRules(spider: Spider, html: string) {
  const report: Promise<JsonLdReport> = spider.jsonld(html);
  const lines: Promise<string[]> = spider.jsonldLines([html], { type: "Offer" });
  const reports: Promise<Page<JsonLdReport>[]> = spider.jsonldMany([html], { type: "Offer" });
  // @ts-expect-error Omit type to return root objects.
  spider.jsonld(html, { type: null });
  // @ts-expect-error A filter applies to the whole batch.
  spider.jsonldMany([html], ["Offer"]);
  const jsonld: JsonLdSession = spider.jsonldSession({ type: "NewsArticle" });
  const article: Promise<JsonLdReport> = jsonld.jsonld(html);
  const articles: Promise<Page<JsonLdReport>[]> = jsonld.jsonldMany([html]);
  const exact: Promise<string[]> = jsonld.jsonldLines([html]);
  // @ts-expect-error The filter stays fixed until shutdown.
  jsonld.jsonld(html, { type: "Offer" });
  // @ts-expect-error Supply a single type name.
  spider.jsonldSession({ type: ["Offer"] });
  const jsonldClosed: Promise<void> = jsonld.close();
  const archive: ArchivePage[] = [{ url: "https://example.org/", html }];
  const reader: ArchiveSession = spider.archiveSession();
  const archived: Promise<Page<string[]>[]> = reader.archiveLinks(archive);
  const resolved: Promise<string[]> = reader.links(html, archive[0].url);
  // @ts-expect-error Every archived page needs its own original URL.
  reader.archiveLinks([html]);
  // @ts-expect-error The session has no default base.
  reader.links(html);
  // @ts-expect-error Only extraction sessions accept schemas.
  spider.archiveSession({ schema: "rows.json" });
  const archiveClosed: Promise<void> = reader.close();
  const links: Promise<Page<string[]>[]> = spider.archiveLinks(archive);
  // @ts-expect-error Each saved page needs its original URL.
  spider.archiveLinks([{ html }]);
  // @ts-expect-error HTML strings still require a shared base URL.
  spider.linksMany([html]);
  const repair: SelectorOptions = { repairHtml: true };
  const main: MarkdownOptions = { main: true };
  const css: Promise<string[]> = spider.css(html, "li", repair);
  const xpath: Promise<string[]> = spider.xpath(html, "//li", repair);
  const cssPages: Promise<Page<string[]>[]> = spider.cssMany([html], "li", repair);
  const xpathPages: Promise<Page<string[]>[]> = spider.xpathMany([html], "//li", repair);
  const markdown: Promise<string> = spider.markdown(html, main);
  const markdownPages: Promise<Page<string>[]> = spider.markdownMany([html], main);
  const converter: MarkdownSession = spider.markdownSession(main);
  const converted: Promise<string> = converter.markdown(html);
  const batch: Promise<Page<string>[]> = converter.markdownMany([html]);
  // @ts-expect-error Main content selection is fixed when the worker starts.
  converter.markdown(html, main);
  // @ts-expect-error A Markdown session does not accept selector options.
  spider.markdownSession(repair);
  const converterClosed: Promise<void> = converter.close();
  // @ts-expect-error Main content selection only applies to Markdown.
  spider.css(html, "li", main);
  // @ts-expect-error Repair requires a boolean.
  spider.xpathMany([html], "//li", { repairHtml: "yes" });
  // @ts-expect-error Markdown does not accept selector options.
  spider.markdown(html, repair);
  // @ts-expect-error Pass an options object.
  spider.markdownMany([html], true);
  const collections: Promise<Page<Collection>[]> = spider.collectionMany([html]);
  const list: Promise<Collection> = spider.collection(html);
  const options: CollectionOptions = { filterControls: true };
  const filtered: Promise<Collection> = spider.collection(html, options);
  const filteredPages: Promise<Page<Collection>[]> = spider.collectionMany([html], options);
  // @ts-expect-error The filter flag must be a boolean.
  spider.collection(html, { filterControls: "false" });
  // @ts-expect-error Pass the options object to the batch reader.
  spider.collectionMany([html], true);
  const records: Promise<Row[]> = spider.extract(html, { schema: "offers.json" });
  const rowLines: Promise<string[]> = spider.extractLines([html], { schema: "offers.json" });
  const review: Promise<Page<Row[]>[]> = spider.extractMany([html], {
    baseline: "recording.json",
    recoverAt: 75,
  });
  const layouts: Promise<Page<Row[]>[]> = spider.extractMany(new Set([html]), {
    memory: "layouts.json",
    recoverAt: 88,
  });

  const session: ExtractSession = spider.extractSession({ memory: "layouts.json", recoverAt: 88 });
  const single: Promise<Row[]> = session.extract(html);
  const many: Promise<Page<Row[]>[]> = session.extractMany(new Set([html]));
  const sessionLines: Promise<string[]> = session.extractLines(new Set([html]));
  const closed: Promise<void> = session.close();
  // @ts-expect-error A session uses one fixed source.
  session.extract(html, { schema: "offers.json" });
  // @ts-expect-error A session keeps its original source for lines too.
  session.extractLines([html], { schema: "offers.json" });
  // @ts-expect-error A rule is required.
  spider.extractLines([html]);
  // @ts-expect-error Only baselines and memory can enable recovery.
  spider.extractLines([html], { schema: "offers.json", recoverAt: 75 });
  // @ts-expect-error A schema cannot enable recovery.
  spider.extractSession({ schema: "offers.json", recoverAt: 88 });
  // @ts-expect-error Rules must be selected at session creation.
  spider.extractSession({});
  // @ts-expect-error Batch inputs must contain strings.
  session.extractMany([42]);

  // @ts-expect-error A schema does not carry any recovery evidence.
  spider.extract(html, { schema: "offers.json", recoverAt: 88 });
  // @ts-expect-error Recovery uses one source of evidence.
  spider.extract(html, { baseline: "before.json", memory: "layouts.json" });
  // @ts-expect-error A layout file is a path, never an array of selectors.
  spider.extractMany([html], { memory: ["b.price"] });
  // @ts-expect-error A rule is mandatory even with no pages.
  spider.extractMany([], {});
  return { report, reports, lines, article, articles, exact, jsonldClosed, archived, resolved, archiveClosed, links, css, xpath, cssPages, xpathPages, markdown, markdownPages, converted, batch, converterClosed, single, many, closed, records, review, layouts, collections, list, filtered, filteredPages };
}
