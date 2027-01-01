"""Run with articles or collections, an approved HTTPS URL, and a trusted spider-pool path."""

import argparse
from dataclasses import asdict
import json

from blood_spider import Spider

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("reader", choices=("articles", "collections"))
parser.add_argument("url")
parser.add_argument("pool")
args = parser.parse_args()

spider = Spider(https_pool=args.pool, timeout=30)
options = dict(follow="a.entry", depth=1, limit=18, jobs=4, window=17,
               delay_ms=0, retries=0, rolling=True)
if args.reader == "articles":
    stream = spider.crawl_articles(args.url, **options)
else:
    stream = spider.crawl_collections(args.url, filter_controls=True, **options)

# Read through the final status. Earlier rows can survive a late failure.
with stream:
    for record in stream:
        print(json.dumps(asdict(record)), flush=True)
