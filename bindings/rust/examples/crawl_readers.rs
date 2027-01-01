use blood_spider::{CollectionRegion, CrawlOptions, CrawlSchedule, Spider};
use serde_json::json;
use std::io::{self, Write};

fn main() -> io::Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let [_, reader, url, pool] = args.as_slice() else {
        return Err(io::Error::other(
            "Usage: crawl_readers articles|collections HTTPS_URL SPIDER_POOL",
        ));
    };
    let spider = Spider::default().with_https_pool(pool);
    let options = CrawlOptions {
        follow: Some("a.entry"),
        depth: 1,
        limit: 18,
    };
    let schedule = CrawlSchedule {
        jobs: 4,
        window: Some(17),
        delay_ms: 0,
        retries: 0,
        rolling: true,
        ..Default::default()
    };
    // Read through the final status. Earlier rows can survive a late failure.
    match reader.as_str() {
        "articles" => {
            for record in spider.crawl_articles_with_schedule(url, options, schedule)? {
                let record = record?;
                let article = record.article;
                let row = json!({"source": record.source, "article": {
                    "title": article.title, "author": article.author,
                    "published": article.published, "canonical": article.canonical,
                    "text": article.text, "blocks": article.blocks,
                }});
                println!("{row}");
                io::stdout().flush()?;
            }
        }
        "collections" => {
            for record in spider.crawl_collections_with_schedule(url, options, schedule, true)? {
                let record = record?;
                let collection = record.collection;
                let region = match collection.region {
                    CollectionRegion::Main => "main",
                    CollectionRegion::Document => "document",
                };
                let row = json!({"source": record.source, "collection": {
                    "region": region, "text": collection.text, "blocks": collection.blocks,
                }});
                println!("{row}");
                io::stdout().flush()?;
            }
        }
        _ => return Err(io::Error::other("Choose articles or collections")),
    }
    Ok(())
}
