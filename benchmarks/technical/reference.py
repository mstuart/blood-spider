"""Project static Markdown into author text without rendering or executing it."""

import re

from markdown_it import MarkdownIt

LIMIT = 4 * 1024 * 1024
CLOSE = re.compile(r"(?m)^(?:---|\.\.\.)[ \t]*(?:\n|$)")
SLUG = re.compile(r"(?m)^slug[ \t]*:[ \t]*(.*)")
SCALAR = re.compile(r"""(?:'([^']*)'|"([^"\\]*)"|([^\s\[\]{}#'"!&*|>@`]+))(?:[ \t]+#.*)?""")
ESM = re.compile(r"(?m)^[ \t]*(?:import|export)(?=\s|[{'\"*(]|$)")
DIRECTIVE = re.compile(r"(?m)^[ \t]*:::|\{[{%#]|\$\{|<[%#]")
COMPONENT = re.compile(r"</?(?:>|[A-Z_$]|[a-z][\w-]*[.:])")


class Excluded(ValueError):
    """A fixed exclusion label, never a source excerpt."""


def front_matter(source):
    opening, _, _ = source.partition("\n")
    if opening.rstrip(" \t") != "---":
        return "", source
    end = CLOSE.search(source, len(opening) + 1)
    if end is None:
        raise Excluded("unterminated front matter")
    # A single top-level scalar is usable. Never load YAML tags or aliases.
    entries = SLUG.finditer(source, 0, end.start())
    first = next(entries, None)
    slug = ""
    if first and next(entries, None) is None:
        scalar = SCALAR.fullmatch(first[1].rstrip(" \t"))
        if scalar:
            slug = scalar[1] or scalar[2] or scalar[3] or ""
    return slug, source[end.end() :]


class StaticMarkdown(MarkdownIt):
    def normalizeLink(self, url: str) -> str:
        # Detect templates before the Markdown parser percent-encodes braces.
        # Neither the address nor a linked resource contributes to the text.
        if DIRECTIVE.search(url):
            raise Excluded("template directive")
        if "{" in url or "}" in url:
            raise Excluded("MDX expression")
        return super().normalizeLink(url)


# Keep escaped punctuation and decoded entities distinct from literal MDX syntax.
MARKDOWN = StaticMarkdown("commonmark").enable("table").disable("text_join")


def check_syntax(text):
    if ESM.search(text):
        raise Excluded("MDX import or export")
    if DIRECTIVE.search(text):
        raise Excluded("template directive")
    if COMPONENT.search(text):
        raise Excluded("MDX component")
    if re.search(r"<(?:[!?]|/?[a-z])", text):
        raise Excluded("unsupported HTML")
    if "{" in text or "}" in text:
        raise Excluded("MDX expression")


def inline(token):
    pieces, syntax = [], []
    for child in token.children:
        kind, value = child.type, child.content
        if kind in ("softbreak", "hardbreak"):
            pieces.append(" ")
            syntax.append("\n")
        elif kind == "text":
            syntax.append(value)
            pieces.append(value)
        elif kind == "html_inline":
            if value.startswith("<!--") and value.endswith("-->"):
                continue
            check_syntax(value)
            raise Excluded("unsupported HTML")
        else:
            # A placeholder preserves line starts without interpreting code,
            # escaped text, formatting or link labels as module declarations.
            syntax.append(".")
            if kind in ("code_inline", "text_special"):
                pieces.append(value)
            # Image descriptions live under the image token, which we skip.
    check_syntax("".join(syntax))
    return "".join(pieces)


def block(token):
    if token.type == "inline":
        return inline(token)
    if token.type in ("code_block", "fence"):
        return token.content
    if token.type == "html_block":
        value = token.content.lstrip()
        if value.startswith("<!--"):
            # CommonMark consumes the whole closing line of a block comment.
            # Preserve any author text that follows the marker on that line.
            _, close, tail = value.partition("-->")
            if close:
                return inline(MARKDOWN.parseInline(tail.strip())[0]) if tail.strip() else ""
        check_syntax(value)
        raise Excluded("unsupported HTML")
    return ""


def project(raw: bytes) -> tuple[str, str, str]:
    """Return (explicit slug or '', reference or '', exclusion reason or '')."""
    if len(raw) > LIMIT:
        return "", "", "oversized source"
    slug = ""
    try:
        source = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        slug, body = front_matter(source)
        blocks = (block(token).strip() for token in MARKDOWN.parse(body))
        return slug, " ".join(part for part in blocks if part), ""
    except UnicodeDecodeError:
        return "", "", "invalid UTF-8"
    except Excluded as error:
        return slug, "", str(error)
