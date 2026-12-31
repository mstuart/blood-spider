export interface Article {
  title: string;
  author: string;
  published: string;
  canonical: string;
  text: string;
  blocks: number;
}

export type Page<T> =
  | { ok: boolean; value: T; error?: never }
  | { ok: false; error: string; value?: never };

export class SpiderError extends Error {}

export class Spider {
  constructor(options?: { binary?: string; timeoutMs?: number });
  binary: string;
  timeoutMs: number;
  css(html: string, selector: string): Promise<string[]>;
  xpath(html: string, expression: string): Promise<string[]>;
  links(html: string, baseUrl: string): Promise<string[]>;
  article(html: string): Promise<Article>;
  markdown(html: string): Promise<string>;
  cssMany(pages: Iterable<string>, selector: string): Promise<Page<string[]>[]>;
  xpathMany(
    pages: Iterable<string>,
    expression: string,
  ): Promise<Page<string[]>[]>;
  linksMany(
    pages: Iterable<string>,
    baseUrl: string,
  ): Promise<Page<string[]>[]>;
  articleMany(pages: Iterable<string>): Promise<Page<Article>[]>;
  markdownMany(pages: Iterable<string>): Promise<Page<string>[]>;
}
