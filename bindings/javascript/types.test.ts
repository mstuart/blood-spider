// Type-check the public declarations. Invalid calls must stay ill-typed.
import { Spider, type Collection, type CollectionOptions, type ExtractSession, type Page, type Row } from "./index.js";

export function checkRules(spider: Spider, html: string) {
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
  const closed: Promise<void> = session.close();
  // @ts-expect-error A session uses one fixed source.
  session.extract(html, { schema: "offers.json" });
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
  return { single, many, closed, records, review, layouts, collections, list, filtered, filteredPages };
}
