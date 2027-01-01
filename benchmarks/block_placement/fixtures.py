"""Three stories, each repeated under the same sixteen layout conditions."""

from dataclasses import dataclass
from html import escape
from itertools import product

from numbered_code.run import table
from webmain.run import tokens

WRAPPERS = {
    "article": "<article>{}</article>",
    "main": "<main>{}</main>",
    "schema": '<div itemscope itemtype="https://schema.org/Article"><div itemprop="articleBody">{}</div></div>',
    "authored": '<article><div class="markdown-body">{}</div></article>',
}
MENU = """Home News Events Weather Maps Schools Arts Business Jobs Opinion Sports Archives
          Podcasts Letters Travel History Food Gardening Science Transit Housing Education Photos Subscribe""".split()
PANEL = '<aside class="related-content" aria-labelledby="more"><h2 id="more">Related content</h2>{}</aside>'

STORIES = {
    "list": (
        "A new walk around the reservoir",
        "After two winters of repairs the circular path is open again. Our walking group tried the route "
        "on Saturday and reached the last gate just before lunch.",
        "We started at the visitor centre and kept the water on our left. The council publishes a separate "
        "map for each landmark in the order walkers reach it.",
        "Allow an extra half hour after rain. The western stretch crosses a patch of clay that sticks to "
        "boots even when the rest of the path looks dry.",
        "The afternoon bus now stops outside the centre. Riders with muddy gear can borrow a bag from "
        "the driver and return it on their next trip.",
    ),
    "code": (
        "An overnight alarm for the greenhouse",
        "Each evening our controller downloads the hourly temperature forecast for the nursery. The staff "
        "wanted one message before closing time so they could cover the seedlings on their way out.",
        "The first version looked only at midnight. We now check the lowest reading across the entire night "
        "and send a warning whenever it falls below zero degrees Celsius.",
        "The controller checks that the download contains every hour before calling the function. A missing "
        "forecast sends the gardener a separate request to check the thermometer.",
        "During the trial we compared each alert with a paper log kept beside the door. The early morning "
        "readings explained both warnings that the old system missed.",
    ),
    "table": (
        "How many apples reached the kitchen",
        "The school cooperative asked local growers to donate fruit for a week of baking lessons. Volunteers "
        "weighed the first delivery and found that the wooden crates differed widely in size.",
        "To compare the gifts fairly, the pupils repacked the apples into identical containers. They recorded "
        "each grower alongside the cultivar and the number of full containers received.",
        "The cooks set aside the smaller fruit for sauce and kept the rest for pies. Bruised apples went "
        "straight into the press before the damage spread.",
        "Teachers will repeat the exercise in October. The next class plans to compare juice yields from "
        "the same growers using the scales in the science room.",
    ),
}
STOPS = ("Willow Bend Footbridge", "Juniper Meadow Stile", "Osprey Marsh Hide",
         "Cedar Ridge Cairn", "Slate Quarry Overlook")
HARVEST = (("Birch Hollow", "Cortland", "17"), ("Hilltop", "Gala", "26"),
           ("Fox Glen", "Russet", "14"), ("Brookfield", "Bramley", "32"))
SOURCE = """def overnight_risk(samples):
    coldest = min(samples)
    if coldest < 0:
        return "freeze"
    return "clear"
"""


def block(kind):
    # Build reference text and link pairs from the story data, before rendering HTML.
    if kind == "code":
        return SOURCE, [], table(map(escape, SOURCE.splitlines()))
    if kind == "list":
        links = [[name, f"https://trails.example.invalid/map/{i}"] for i, name in enumerate(STOPS, 1)]
        items = "".join(f'<li><a href="{url}">{name}</a></li>' for name, url in links)
        return " ".join(STOPS), links, f"<ul>{items}</ul>"
    labels = ("Orchard", "Variety", "Baskets")
    text = " ".join(labels) + " " + " ".join(" ".join(row) for row in HARVEST)
    links = [[name, f"https://growers.example.invalid/profile/{i}"] for i, (name, _, _) in enumerate(HARVEST, 1)]
    head = "".join(f"<th>{label}</th>" for label in labels)
    rows = "".join(f'<tr><th><a href="{url}">{name}</a></th><td>{fruit}</td><td>{count}</td></tr>'
                   for (name, fruit, count), (_, url) in zip(HARVEST, links, strict=True))
    return text, links, f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"


@dataclass
class Page:
    html: str
    kind: str
    placement: str
    words: list
    target: list
    links: list


def fixtures():
    pages = {}
    for wrapper, kind, placement, density in product(WRAPPERS, STORIES, ("body", "related"), ("light", "dense")):
        title, a, b, c, d = STORIES[kind]
        text, links, markup = block(kind)
        lead, tail = tokens(f"{title} {a} {b}"), tokens(f"{c} {d}")
        target = tokens(text)
        words = lead + (target if placement == "body" else []) + tail
        if placement == "related":
            markup = PANEL.format(markup)
        body = WRAPPERS[wrapper].format(f"<h1>{title}</h1><p>{a}</p><p>{b}</p>{markup}<p>{c}</p><p>{d}</p>")
        menu = MENU[:3] if density == "light" else MENU
        nav = "".join(f'<li><a href="/{label.lower()}">{label}</a></li>' for label in menu)
        html = (f'<!doctype html><html lang="en"><head><title>{title}</title></head>'
                f'<body><header><nav><ul>{nav}</ul></nav></header>{body}</body></html>')
        name = f"{wrapper}_{kind}_{placement}_{density}"
        pages[name] = Page(html, kind, placement, words, target, links)
    return pages
