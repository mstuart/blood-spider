"""XPath, CSS and Unicode-aware HTML reading."""

import math
import re
from collections import defaultdict

import cssselect2
from lxml import etree

from .common import MAX_ITEMS, Document, evidence, require


def query(root, args):
    expression = args["xpath"] if args["xpath"] is not None else args["css"]
    require(0 < len(expression.encode()) <= 8192, "empty or oversized selector")
    ns = {key or "default": value for key, value in root.nsmap.items()}
    if args["xml"]:
        ns["xml"] = "http://www.w3.org/XML/1998/namespace"
    if args["xpath"] is not None:
        matches = etree.XPath(expression, namespaces=ns, regexp=False, smart_strings=False)(root)
        if not isinstance(matches, list):
            if isinstance(matches, float) and not math.isfinite(matches):
                matches = str(matches)
            return matches, 0
    else:
        selectors = cssselect2.compile_selector_list(expression, namespaces=ns)
        require(selectors and all(not s.pseudo_element for s in selectors), "select elements only")
        wrapper = cssselect2.ElementWrapper
        tree = wrapper.from_xml_root(root) if args["xml"] else wrapper.from_html_root(root)
        attr = args["attr"]
        if args["xml"] and attr and ":" in attr and not attr.startswith("{"):
            # lxml.get expects a Clark name even when the selector uses a prefix.
            prefix, local = attr.split(":", 1)
            require(prefix in ns and local and ":" not in local, "invalid XML attribute prefix or name")
            attr = f"{{{ns[prefix]}}}{local}"
        matches = (
            item.etree_element if attr is None else item.etree_element.get(attr)
            for item in tree.query_all(*selectors)
        )
    values = []
    for match in matches:
        if match is None:
            continue
        require(len(values) < MAX_ITEMS, "too many matches")
        values.append(match.xpath("string(.)") if isinstance(match, etree._Element) else match)
    return values, int(not values)


SKIP = {"style", "script", "template", "head", "nav", "noscript", "svg", "iframe", "form", "button"}
FURNITURE = {
    "aside",
    "footer",
    "menu",
    "dialog",
    "address",
    "figure",
    "figcaption",
    "rt",
    "rp",
    "select",
    "video",
    "audio",
}
BLOCKS = {
    "article",
    "section",
    "main",
    "div",
    "p",
    "li",
    "pre",
    "blockquote",
    "figcaption",
    "td",
    "th",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
}
NOISE = re.compile(
    r"(?:^|[ _-])(?:comments|subscribe|newsletter|breadcrumb|postcomment|respond|upsell|helpful|"
    r"navigation|sidebar[-_]item|author[-_](?:box|bio|card|info|description)|byline|aside|side-bar|tagged|topics|"
    r"footer[0-9]*|copyright|license|teasers?|postmetadata|meta|modal|donation|cta|sharedaddy|"
    r"navfooter|authorbox|link[-_]list|morelinks|taglist|disclosure|ad[-_](?:slot|container)|no[-_]print|"
    r"commentlist|cookiebanner|caption|figcaption|ratings?|pagination|popular[-_]posts|dropdown|call[-_]to[-_]action|"
    r"advertisement|advertising|advert|popup|signup|promo|sponsored|feedback|kommentare?|"
    r"publicidad|publicité|werbung|comentarios|partager|recomendados|реклама|إعلان|广告|広告|相关推荐|関連記事)(?:$|[ _-])"
)
BODY = re.compile(
    r"(?:^|[ _-])(?:(?:article|entry|story|post|detail)[_-]*(?:content|body|text)|"
    r"body[-_]?copy|full[-_]?text|rich[-_]?text)(?:$|[ _-])",
    re.IGNORECASE,
)
END = re.compile(r"[.!?。！？।॥؟۔…።]")
COMPACT = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\u0e00-\u0eff\u1780-\u17ff\u1000-\u109f\uac00-\ud7af]")


def hidden(node, article):
    if not isinstance(node.tag, str) or node.tag in SKIP or "hidden" in node.attrib:
        return True
    if node.get("aria-hidden", "").lower() == "true" or re.search(
        r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", node.get("style", ""), re.IGNORECASE
    ):
        return True
    if article and (
        node.tag in FURNITURE or node.get("role") in ("navigation", "complementary", "contentinfo")
    ):
        return True
    if article and node.tag not in ("html", "body", "main", "article"):
        # A taxonomy or layout modifier often describes the entire page.
        markers = " ".join(node.get(key, "") for key in ("id", "class", "aria-label")).casefold()
        if not markers.strip():
            return False
        tokens = [
            m
            for m in markers.split()
            if not m.startswith(("category-", "tag-", "with-", "no-share", "no-sidebar"))
        ]
        if node.tag in ("div", "section") and (
            "entry" in tokens or "hentry" in tokens or BODY.search(markers)
        ):
            return False
        return any(
            NOISE.search(token)
            or token in ("sidebar", "share", "comment", "ad", "ads", "menu", "social", "tags")
            or token.startswith(
                (
                    "related",
                    "cookie",
                    "share-",
                    "comment-",
                    "sidebar-item",
                    "suggested",
                    "recommended",
                    "newsletter",
                )
            )
            or token.endswith(("-share", "-social", "-related", "-byline"))
            for token in tokens
        )
    return False


def fragments(root, article):
    """Flush at block boundaries, preserving whitespace across inline style changes."""
    parts = []
    links = 0

    def flush(block, region):
        nonlocal links
        text = " ".join("".join(parts).split())
        if text:
            yield block, region, text, links
        parts.clear()
        links = 0

    def add(text, linked):
        nonlocal links
        if text:
            parts.append(text)
            if linked:
                links += len(text.strip())

    def visit(node, block, region, linked):
        if hidden(node, article):
            return
        if node.tag in BLOCKS:
            block = node
        if (
            node.tag in ("main", "article")
            or "articleBody" in node.get("itemprop", "").split()
            or (
                article
                and region is root
                and node.tag in ("section", "div")
                and BODY.search(node.get("class", "") + " " + node.get("id", ""))
            )
        ):
            region = node
        linked = linked or node.tag == "a"
        add(node.text, linked)
        for child in node:
            boundary = child.tag in BLOCKS or child.tag == "br"
            if boundary:
                yield from flush(block, region)
            yield from visit(child, block, region, linked)
            if boundary:
                yield from flush(child, region)
            add(child.tail, linked)
        if node is block:
            yield from flush(block, region)

    yield from visit(root, root, root, False)


def metadata(doc, root, title):
    path = root.getroottree().getpath
    fields = {
        "og:title": "title",
        "twitter:title": "title",
        "author": "author",
        "article:published_time": "published",
        "datepublished": "published",
        "description": "description",
    }
    for node in root.iter("meta", "link"):
        if node.tag == "meta":
            key = (node.get("property") or node.get("name") or "").lower()
            if key in fields:
                doc.field(
                    fields[key],
                    node.get("content", "").strip(),
                    evidence(path(node) + "/@content", key, 90, "Declared metadata"),
                )
        elif "canonical" in node.get("rel", "").lower().split():
            doc.field(
                "canonical",
                node.get("href", "").strip(),
                evidence(path(node) + "/@href", "canonical", 90, "Declared link relation"),
            )
    if title is not None:
        node, text = title
        doc.field("title", text, evidence(path(node), "h1", 75, "Visible heading"))
    node = root.find(".//title")
    if node is not None:
        doc.field("title", (node.text or "").strip(), evidence(path(node), "title", 70, "Page title"))


def read(root, article):
    doc = Document("article" if article else "html")
    path = root.getroottree().getpath
    groups = defaultdict(list)
    anchors = {}
    scores = defaultdict(int)
    titles = {}
    for node, region, text, linked in fragments(root, article):
        if node.tag == "h1":
            titles.setdefault(region, (node, text))
        if not article:
            doc.block(text, evidence(path(node), node.tag, 85, "HTML text after static filtering"))
            continue
        if node.tag == "h1" or (
            linked * 2 >= len(text) and not (node.tag == "p" and len(text) - linked > 10)
        ):
            continue
        # Count Unicode letters instead of whitespace-delimited words. A CJK
        # sentence can occupy far fewer code points than its translation.
        letters = sum(ch.isalpha() for ch in text)
        compact = len(COMPACT.findall(text))
        weight = letters + compact
        punctuation = len(END.findall(text))
        semantic = region is not root
        # Keep short supporting passages and subheadings inside a winning body.
        # Require stronger evidence before a passage can establish that body.
        if weight < 2 or (
            weight < 20 and node.tag not in ("p", "li", "td", "th", "h2", "h3", "h4", "blockquote")
        ):
            continue
        score = 45 + 20 * semantic + 15 * bool(punctuation) + 10 * (weight >= 60)
        reason = f"{letters} letters, {compact} compact-script characters, {punctuation} sentence marks, {linked} linked characters"
        index = len(groups[region])
        groups[region].append((node, text, score, reason))
        if node.tag not in ("h2", "h3", "h4", "h5", "h6") and weight >= (12 if semantic else 20):
            scores[region] += (weight + 12 * punctuation) * (2 if semantic else 1)
            if weight >= 48:
                anchors[region] = index
    ranked = sorted(scores, key=scores.get, reverse=True)
    best = ranked[0] if ranked else root
    if len(ranked) > 1 and scores[ranked[1]] * 5 >= scores[best] * 4:
        doc.result["issues"].append("competing prose regions")
    elif ranked:
        # A trailing heading without substantive prose often introduces a
        # recommendation list. Retain short paragraphs and list items.
        last = anchors.get(best, len(groups[best]))
        for index, (node, text, score, reason) in enumerate(groups[best]):
            if index > last and node.tag in ("h2", "h3", "h4", "h5", "h6", "div", "td", "th"):
                continue
            doc.block(text, evidence(path(node), best.tag, score, reason))
    ancestors = [best, *best.iterancestors()]
    title = next((titles[n] for n in ancestors if n in titles), None)
    if title is None and len(titles) == 1:
        title = next(iter(titles.values()))
    metadata(doc, root, title)
    for node in ancestors:
        if node.get("lang"):
            doc.field(
                "language",
                node.get("lang").strip(),
                evidence(path(node) + "/@lang", "lang", 85, "Declared language in scope"),
            )
            break
    return doc.finish()
