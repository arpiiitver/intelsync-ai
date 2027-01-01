"""Turning HTML into plain text, and checking quotes against it."""

import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import unquote, urljoin

from selectolax.lexbor import LexborHTMLParser

_BLOCKS = (
    "p,div,li,tr,td,th,h1,h2,h3,h4,h5,h6,br,section,article,header,footer,address,dt,dd,figcaption"
)


@dataclass
class Page:
    url: str
    text: str
    title: str = ""
    links: list[tuple[str, str]] = field(default_factory=list)


def squash(text: str) -> str:
    return " ".join(text.split())


def parse_html(url: str, html: str) -> Page:
    tree = LexborHTMLParser(html)
    title = squash(tree.css_first("title").text()) if tree.css_first("title") else ""
    meta = tree.css_first('meta[name="description"]')
    summary = squash((meta.attributes.get("content") or "") if meta else "")
    links = []
    for a in tree.css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        label = squash(a.text(separator=" "))
        lowered = href.lower()
        # Keep addresses that only exist in the link, so they can be quoted as proof.
        shown = None
        if lowered.startswith(("mailto:", "tel:")):
            shown = unquote(href.split(":", 1)[1].split("?")[0]).strip()
        elif "linkedin.com/" in lowered:
            shown = href.split("?")[0]
        if shown and shown not in label:
            a.insert_after(f" {shown} ")
        elif not lowered.startswith(("javascript:", "mailto:", "tel:", "data:")):
            try:
                links.append((urljoin(url, href), label))
            except ValueError:
                continue
    for node in tree.css("script,style,noscript,svg,template,iframe"):
        node.decompose()
    for node in tree.css(_BLOCKS):
        node.insert_before("\n")
        node.insert_after("\n")
    body = tree.body.text(separator=" ") if tree.body else ""
    lines = [squash(line) for line in body.split("\n")]
    text = "\n".join(line for line in [title, summary, *lines] if line)
    return Page(url=url, text=text.replace("\x00", ""), title=title, links=links)


_SAME = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u200b": None})


def comparable(text: str) -> str:
    """Ignore case, spacing and typographic quotes, and nothing else."""
    return squash(unicodedata.normalize("NFKC", text).translate(_SAME)).casefold()


def has_quote(text: str, quote: str) -> bool:
    wanted = comparable(quote)
    return len(wanted) >= 3 and wanted in comparable(text)


def excerpt(text: str, needle: str, around: int = 60) -> str:
    """The text around a value, cut at word boundaries."""
    at = text.find(needle)
    if at < 0:
        return needle
    start, end = max(0, at - around), min(len(text), at + len(needle) + around)
    piece = text[start:end]
    if start and not text[start - 1].isspace() and at > start:
        piece = re.sub(r"^\S*\s", "", piece, count=1)
    if end < len(text) and not text[end].isspace():
        piece = re.sub(r"\s\S*$", "", piece, count=1)
    return squash(piece) if needle in piece else needle
