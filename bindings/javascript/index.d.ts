export interface ArchivePage {
  url: string;
  html: string;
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

export interface MarkdownOptions {
  main?: boolean;
}

export interface SelectorOptions {
  repairHtml?: boolean;
}

export interface CollectionOptions {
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

export class SpiderError extends Error {}

export interface ExtractSession {
  extract(html: string): Promise<Row[]>;
  extractMany(pages: Iterable<string>): Promise<Page<Row[]>[]>;
  close(): Promise<void>;
}

export class Spider {
  constructor(options?: { binary?: string; timeoutMs?: number });
  binary: string;
  timeoutMs: number;
  extractSession(options: ExtractOptions): ExtractSession;
  extract(html: string, options: ExtractOptions): Promise<Row[]>;
  extractMany(pages: Iterable<string>, options: ExtractOptions): Promise<Page<Row[]>[]>;
  css(html: string, selector: string, options?: SelectorOptions): Promise<string[]>;
  xpath(html: string, expression: string, options?: SelectorOptions): Promise<string[]>;
  links(html: string, baseUrl: string): Promise<string[]>;
  article(html: string): Promise<Article>;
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
  articleMany(pages: Iterable<string>): Promise<Page<Article>[]>;
  collectionMany(pages: Iterable<string>, options?: CollectionOptions): Promise<Page<Collection>[]>;
  markdownMany(pages: Iterable<string>, options?: MarkdownOptions): Promise<Page<string>[]>;
}
