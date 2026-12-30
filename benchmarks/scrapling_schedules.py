"""Offline single-talk datetime accuracy on the unchanged schedules.py cases.

Install the dependencies in real_spider/requirements.txt and run
python3 benchmarks/scrapling_schedules.py from the repository root.

Only one article and one scalar field per page. Count the first CSS result
even when a later result is better. No custom validation, alternate selectors,
or threshold tuning. These synthetic cases don't measure crawling or speed.
"""
from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from scrapling import Selector, __version__

from schedules import BASELINE, CASES, SCHEMA, page

# This is only a namespace for SQLite. Both documents come from the fixture.
URL = 'https://example.org/schedule'


def article(html, schema, **kwargs):
    row, = Selector(html, url=URL, **kwargs).css(schema['rows'])
    key = next(f for f in schema['fields'] if f['name'] == schema['key'])
    if row.attrib.get(key['attr']) != 'atlas':
        raise ValueError('Lost talk identity')
    return row


def first_value(nodes, attr):
    return nodes[0].attrib.get(attr) if nodes else None


def compare(directory):
    schema = SCHEMA
    field = next(f for f in schema['fields'] if f['name'] == 'start')
    css, attr = field['css'], field['attr']
    plain, adaptive, paths = Counter(), Counter(), Counter()
    print(f'Scrapling {__version__}  CSS {css}  attribute {attr}')
    print(f'{"case":22} {"expected":16} {"direct":16} {"outcome":9} {"adaptive":16} {"outcome":9} route')
    for i, (name, start, body) in enumerate(CASES):
        options = dict(adaptive=True, storage_args={
            'storage_file': str(directory / f'{i}.db'), 'url': URL,
        })
        original = article(page(BASELINE), schema, **options)
        saved = original.css(css, auto_save=True)
        if first_value(saved, attr) is None:
            raise ValueError('Missing baseline datetime')

        html = page(body.format(start=start))
        direct = article(html, schema).css(css)
        changed = article(html, schema, **options)
        if not changed.retrieve(css):
            raise ValueError('Baseline missing in new document')
        # Observe the official implementation without replacing its methods.
        calls = []
        def trace(frame, event, arg):
            if event == 'call' and frame.f_code is Selector.relocate.__code__:
                calls.append('relocate')
        previous = sys.getprofile()
        try:
            sys.setprofile(trace)
            nodes = changed.css(css, adaptive=True)
        finally:
            sys.setprofile(previous)
        if len(calls) != int(not direct):
            raise RuntimeError(f'{name}: unexpected relocation count {len(calls)}')
        route = 'relocate' if calls else 'direct'
        paths[route] += 1
        expected = '2026-10-09T' + start
        results = []
        for matches, totals in [(direct, plain), (nodes, adaptive)]:
            value = first_value(matches, attr)
            status = 'withheld' if value is None else 'correct' if value == expected else 'wrong'
            totals[status] += 1
            results.append(f'{str(value):16} {status:9}')
        print(f'{name:22} {expected:16} {" ".join(results)} {route}')
    for label, totals in [('direct', plain), ('adaptive', adaptive)]:
        print(label, *(f'{key}={totals[key]}' for key in ('correct', 'withheld', 'wrong')))
    print(f'Adaptive calls: direct={paths["direct"]} relocate={paths["relocate"]}')


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        compare(Path(tmp))
