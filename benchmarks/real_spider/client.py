"""Run Scrapling's scheduler, robots manager and static FetcherSession on loopback."""
import json
import logging
import os
import re
import sys

from scrapling.fetchers import FetcherSession
from scrapling.spiders import Spider


class Catalog(Spider):
    name = "catalog"
    robots_txt_obey = True
    concurrent_requests = 1
    download_delay = 0
    max_blocked_retries = 0
    logging_level = logging.WARNING

    def configure_sessions(self, manager):
        manager.add("static", FetcherSession(
            retries=0, follow_redirects=False, verify=os.environ["CURL_CA_BUNDLE"],
            impersonate=None, stealthy_headers=False, headers={"User-Agent": "Scrapling-Loopback"},
        ))

    async def parse(self, response):
        if response.status != 200:
            raise ValueError(f"Unexpected status {response.status}")
        if response.url == self.start_urls[0]:
            for path in response.css("a::attr(href)").getall():
                if not re.fullmatch(r"/page/[0-9]+", path):
                    raise ValueError("Unexpected fixture link")
                yield response.follow(path, referer_flow=False)
        for value in response.css("article.product a.title::text").getall():
            yield {"source": response.url, "data": {"value": value}}


if __name__ == "__main__":
    if not re.fullmatch(r"https?://127\.0\.0\.1:[0-9]+/", sys.argv[1]):
        raise SystemExit("Expected a loopback fixture URL")
    spider = Catalog()
    spider.start_urls = [sys.argv[1]]
    result = spider.start()
    if not result.completed or result.stats.failed_requests_count or result.stats.log_levels_counter["error"]:
        raise SystemExit("Incomplete Scrapling crawl")
    for item in result.items:
        print(json.dumps(item, ensure_ascii=False))
