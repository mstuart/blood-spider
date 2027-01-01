# Blood Spider 0.46.0

## Keep linked sections in technical articles

The [prose reader](https://github.com/mstuart/blood-spider/blob/v0.46.0/docs/query.md#read-the-body-of-a-story) keeps linked headings, resource lists and short table cells inside rendered Markdown articles. Check lists of links on a new site. They can still include navigation.

In a [development comparison on 13 technical articles](https://github.com/mstuart/blood-spider/tree/v0.46.0/benchmarks/technical), ten pages gained 483 matching words. Each came from one publisher. Spider still included 17 extra words in the AgStack guide. On [1,171 older news stories](https://github.com/mstuart/blood-spider/blob/v0.46.0/benchmarks/daniel/LAYOUTS.md), spacing between table headers lowered two plain-text scores. The remaining text outputs and all Markdown outputs matched 0.45.

## Read deeply styled paragraphs

If repeated bold or italic tags push a paragraph past the Markdown depth limit, Spider removes redundant emphasis. The depth and output limits stay in place. On [97 mixed pages](https://github.com/mstuart/blood-spider/tree/v0.46.0/benchmarks/reader_throughput), one previously rejected page returned 2,172 of its 2,184 reference words. Four pages still returned no text. Trafilatura returned text on every page and had higher average word F1.

## Stop redirect loops sooner

A fetch or crawl without a cookie jar stops before following a [redirect](https://github.com/mstuart/blood-spider/blob/v0.46.0/docs/pages/api.md#network-and-crawl-options) to a URL already requested in that chain. If a server needs to set a cookie before redirecting back to the same page, use a cookie jar.

In the [loopback comparison](https://github.com/mstuart/blood-spider/blob/v0.46.0/benchmarks/redirects.py), Spider sent one page request for a self-redirect and two for a cycle between two URLs. Spider 0.45 and aiohttp 3.14.5 sent six for each. All three clients followed five valid redirects and rejected a sixth. Counts exclude the robots request. A transient loop that would clear on a later identical GET now fails early.

Repeat the comparison with both native builds and aiohttp installed in your Python environment.

```sh
python3 -IB benchmarks/redirects.py --spider ./spider --baseline ./spider-0.45
```
