"""Turns a web page into Markdown the model can read: headings, paragraphs, lists and tables, without the page furniture."""
from __future__ import annotations

from bs4 import BeautifulSoup, NavigableString, Tag

SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "iframe", "button", "select", "template"}
HEADINGS = {f"h{n}": n for n in range(1, 7)}
BLOCKS = {"p", "div", "section", "article", "main", "ul", "ol", "blockquote", "pre", "tr", "dl", "dt", "dd", "br", "hr", "body"}


def html_to_markdown(html: bytes | str, url: str = "") -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(SKIP):
        tag.decompose()
    blocks: list[str] = []
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    if title:
        blocks.append(f"# {title}")
    if url:
        blocks.append(f"Source: {url}")
    _walk(soup.body or soup, blocks, [])
    return "\n\n".join(b for b in blocks if b.strip()) + "\n"


def _text(node: Tag) -> str:
    return " ".join(node.get_text(" ").split())


def _walk(node: Tag, blocks: list[str], inline: list[str]) -> None:
    """Collect text in document order. Inline text is joined into one paragraph at each block boundary."""

    def flush() -> None:
        if inline:
            blocks.append(" ".join(inline))
            inline.clear()

    for child in node.children:
        if isinstance(child, NavigableString):
            text = " ".join(str(child).split())
            if text:
                inline.append(text)
        elif isinstance(child, Tag):
            if child.name in HEADINGS:
                flush()
                if _text(child):
                    blocks.append("#" * HEADINGS[child.name] + " " + _text(child))
            elif child.name == "table":
                flush()
                blocks.append(_table(child))
            elif child.name == "li":
                flush()
                if _text(child):
                    blocks.append("- " + _text(child))
            elif child.name in BLOCKS:
                flush()
                _walk(child, blocks, inline)
                flush()
            else:
                _walk(child, blocks, inline)
    if node.name in ("body", "[document]"):
        flush()


def _table(table: Tag) -> str:
    rows = []
    for tr in table.find_all("tr"):
        cells = [_text(cell).replace("|", "/") for cell in tr.find_all(["th", "td"])]
        if any(cells):
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(r) + " |" for r in rows]
    lines.insert(1, "|" + "|".join("---" for _ in range(width)) + "|")
    return "\n".join(lines)
