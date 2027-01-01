export interface ArchivePage {
  url: string;
  html: string;
}

export interface CrawlPage extends ArchivePage {
  status: number;
  depth: number;
}

export interface CrawlOptions {
  follow?: string;
  depth?: number;
  limit?: number;
  /** Cancel like close(), including pending reads. Call signal.throwIfAborted() to detect cancellation. */
  signal?: AbortSignal;
  /** Maximum concurrent requests, from 1 to 16. Defaults to 2. */
  jobs?: number;
  /** Delay in milliseconds, from 0 to 60000. Defaults to 250. */
  delayMs?: number;
  /** Retries from 0 to 5. Defaults to 2. */
  retries?: number;
  /** CLI timeout per request in milliseconds, from 1 to 120000. Defaults to 15000, independent of Spider.timeoutMs. */
  requestTimeoutMs?: number;
  /** At least jobs, up to 16 for HTTP or 64 with the HTTPS helper. Set delayMs and retries to 0. */
  window?: number;
  /** Stream in discovery order during a window. HTTPS requires a matching helper. */
  rolling?: boolean;
  /** Use a separate HTTP connection per worker. Requires a window and excludes rolling. */
  rollingPerWorker?: boolean;
}

export interface CrawlArticle {
  source: string;
  article: Article;
}

export interface CrawlCollection {
  source: string;
  collection: Collection;
}

export interface CrawlCollectionOptions extends CrawlOptions {
  filterControls?: boolean;
}

export interface CrawlStream<T = CrawlPage> extends AsyncIterator<T, void> {
  [Symbol.asyncIterator](): CrawlStream<T>;
  return(): Promise<IteratorReturnResult<void>>;
  close(): Promise<void>;
}

export interface JsonLdOptions {
  type?: string;
}

export interface JsonLdItem {
  script: number;
  pointer: string;
  value: Record<string, unknown>;
}

export interface JsonLdIssue {
  script: number;
  reason: "empty" | "external" | "invalid_json" | "duplicate_key" | "invalid_node" | "invalid_type";
}

export interface JsonLdReport {
  scripts: number;
  items: JsonLdItem[];
  issues: JsonLdIssue[];
}

export interface Article {
  title: string;
  author: string;
  published: string;
  canonical: string;
  text: string;
  blocks: number;
}

export interface Collection {
  text: string;
  blocks: number;
  region: "main" | "document";
}

export interface ReaderOptions {
  /** Allow HTML above 2 MiB. Each encoded JSON string must still fit in 4 MiB. */
  largeFile?: boolean;
}

export interface ProseOptions extends ReaderOptions {
  /** Render selected prose as Markdown instead of plain text. */
  markdown?: boolean;
}

export interface MarkdownOptions extends ReaderOptions {
  main?: boolean;
  /** Select text with Spider's experimental layout model. Cannot be enabled with main. */
  focus?: boolean;
}

export interface SelectorOptions {
  repairHtml?: boolean;
}

export interface CollectionOptions extends ReaderOptions {
  filterControls?: boolean;
}

export type Page<T> =
  | { ok: boolean; value: T; error?: never }
  | { ok: false; error: string; value?: never };

export interface Row {
  key: string;
  ok: boolean;
  data: Record<string, string | number | boolean | null>;
  status: Record<string, string>;
}

export type ExtractOptions =
  | { schema: string; baseline?: never; memory?: never; recoverAt?: never }
  | { baseline: string; schema?: never; memory?: never; recoverAt?: number }
  | { memory: string; schema?: never; baseline?: never; recoverAt?: number };

export class SpiderError extends Error {
  /** The CLI reason for a rejected page. Absent for process and protocol failures. */
  readonly pageError?: string;
}

export interface ArchiveSession {
  links(html: string, baseUrl: string): Promise<string[]>;
  archiveLinks(pages: Iterable<ArchivePage>): Promise<Page<string[]>[]>;
  close(): Promise<void>;
}

export interface JsonLdSession {
  jsonld(html: string): Promise<JsonLdReport>;
  jsonldMany(pages: Iterable<string>): Promise<Page<JsonLdReport>[]>;
  /** Validated native reply envelopes in input order, without LF. Numeric spelling stays intact. */
  jsonldLines(pages: Iterable<string>): Promise<string[]>;
  close(): Promise<void>;
}

export interface ProseSession {
  prose(html: string): Promise<string>;
  proseMany(pages: Iterable<string>): Promise<Page<string>[]>;
  close(): Promise<void>;
}

export interface MarkdownSession {
  markdown(html: string): Promise<string>;
  markdownMany(pages: Iterable<string>): Promise<Page<string>[]>;
  close(): Promise<void>;
}

export interface ExtractSession {
  extract(html: string): Promise<Row[]>;
  extractMany(pages: Iterable<string>): Promise<Page<Row[]>[]>;
  /** Validated native reply envelopes in input order, without LF. Numeric spelling stays intact. */
  extractLines(pages: Iterable<string>): Promise<string[]>;
  close(): Promise<void>;
}

export class Spider {
  constructor(options?: {
    binary?: string;
    timeoutMs?: number;
    /** Trusted spider-pool executable path for HTTPS crawls only. */
    httpsPool?: string;
  });
  binary: string;
  timeoutMs: number;
  /** Start one network crawl. Exhaust the iterator to check the final exit status. */
  crawlPages(url: string, options?: CrawlOptions): CrawlStream;
  /** Stream articles from one crawl. Pages without article text are skipped. */
  crawlArticles(url: string, options?: CrawlOptions): CrawlStream<CrawlArticle>;
  /** Stream collections from one crawl. Pages without collection text are skipped. */
  crawlCollections(url: string, options?: CrawlCollectionOptions): CrawlStream<CrawlCollection>;
  archiveSession(): ArchiveSession;
  jsonldSession(options?: JsonLdOptions): JsonLdSession;
  proseSession(options?: ProseOptions): ProseSession;
  markdownSession(options?: MarkdownOptions): MarkdownSession;
  extractSession(options: ExtractOptions): ExtractSession;
  extract(html: string, options: ExtractOptions): Promise<Row[]>;
  extractMany(pages: Iterable<string>, options: ExtractOptions): Promise<Page<Row[]>[]>;
  /** Validated native reply envelopes in input order, without LF. Numeric spelling stays intact. */
  extractLines(pages: Iterable<string>, options: ExtractOptions): Promise<string[]>;
  css(html: string, selector: string, options?: SelectorOptions): Promise<string[]>;
  xpath(html: string, expression: string, options?: SelectorOptions): Promise<string[]>;
  links(html: string, baseUrl: string): Promise<string[]>;
  jsonld(html: string, options?: JsonLdOptions): Promise<JsonLdReport>;
  /** Validated native reply envelopes in input order, without LF. Numeric spelling stays intact. */
  jsonldLines(pages: Iterable<string>, options?: JsonLdOptions): Promise<string[]>;
  jsonldMany(pages: Iterable<string>, options?: JsonLdOptions): Promise<Page<JsonLdReport>[]>;
  article(html: string, options?: ReaderOptions): Promise<Article>;
  prose(html: string, options?: ProseOptions): Promise<string>;
  collection(html: string, options?: CollectionOptions): Promise<Collection>;
  markdown(html: string, options?: MarkdownOptions): Promise<string>;
  cssMany(pages: Iterable<string>, selector: string, options?: SelectorOptions): Promise<Page<string[]>[]>;
  xpathMany(
    pages: Iterable<string>,
    expression: string,
    options?: SelectorOptions,
  ): Promise<Page<string[]>[]>;
  linksMany(
    pages: Iterable<string>,
    baseUrl: string,
  ): Promise<Page<string[]>[]>;
  archiveLinks(pages: Iterable<ArchivePage>): Promise<Page<string[]>[]>;
  articleMany(pages: Iterable<string>, options?: ReaderOptions): Promise<Page<Article>[]>;
  proseMany(pages: Iterable<string>, options?: ProseOptions): Promise<Page<string>[]>;
  collectionMany(pages: Iterable<string>, options?: CollectionOptions): Promise<Page<Collection>[]>;
  markdownMany(pages: Iterable<string>, options?: MarkdownOptions): Promise<Page<string>[]>;
}
