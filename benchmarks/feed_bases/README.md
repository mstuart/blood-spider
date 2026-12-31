# Check relative feed links

Run the same eight local cases against two builds of Spider. The comparison uses feedparser 6.0.12, also pinned in [the iteration requirements](../iterations/requirements.txt).

```sh
python3 -m pip install feedparser==6.0.12 sgmllib3k==1.0.0
python3 -I -B benchmarks/feed_bases/compare.py /path/to/older/spider
python3 -I -B benchmarks/feed_bases/compare.py ./spider
```

The script checks feedparser against an explicit ordered URL list for every fixture. Then it runs `spider seeds` against the same saved XML and reports which lists match. A mismatch exits with code 1. Neither reader fetches a feed.

Spider 0.31.0 matched the expected URLs in all eight cases. The published Linux 0.29.0 binary matched the absolute-link control. It rejected the other seven files or commands with exit code 2. Feedparser matched all eight lists.

The first five cases use only the document. They cover absolute links and inherited `xml:base` in RSS 2.0 and RSS 1.0. The last three also supply a retrieval URL through feedparser's `Content-Location` header and Spider's `--base-url`. Builds without the option reject those commands. These focused cases test resolution and ordering. They do not estimate accuracy across published feeds.
