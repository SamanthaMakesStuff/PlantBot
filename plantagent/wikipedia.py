"""Looking things up on English Wikipedia: the only website the plant can use. Standard library only.

The program fetches the article, never the plant itself, and only from en.wikipedia.org: redirects to anywhere
else are refused. They can look up anything, on any subject, whenever they like. By default they get the whole
article (without its reference lists), plus the titles of other articles that matched, so they can browse a
subject. "X about Y" gives just the opening, the section list and the parts about Y, for a quick look.

The article is read from the page itself, so its tables and fact box come through as text and each picture
leaves a numbered caption where it sat. "X picture 3" fetches that one picture for them to look at, from
upload.wikimedia.org (Wikipedia's own picture store, and the only other address the program will fetch from).
If the page can't be read that way, they get Wikipedia's plain-text version instead, as before.

Try it from the project folder:  python3 -m plantagent.wikipedia "Pilea peperomioides about propagation"
"""
from __future__ import annotations

import html.parser
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from .memory import find_passages
from .pictures import MAX_PICTURE_BYTES, MAX_SIDE, size, sniff

HOST = "en.wikipedia.org"
IMAGE_HOST = "upload.wikimedia.org"  # where Wikipedia keeps its pictures
MAX_PAGE_BYTES = 12_000_000  # a whole page as HTML, wrapped in JSON
MAX_TABLE_ROWS = 80
API = f"https://{HOST}/w/api.php"
USER_AGENT = "PlantBot/1.0 (a personal plant companion; https://github.com/SamanthaMakesStuff/PlantBot)"
TIMEOUT = 15            # seconds
MAX_BYTES = 3_000_000   # the longest Wikipedia articles are well under this as plain text
LEAD_CHARS = 3_000      # the article's opening
PASSAGE_CHARS = 9_000   # the parts most about their topic
FULL_CHARS = 120_000    # a whole article (about 40,000 tokens at most; most are far shorter)
_BACK_MATTER = ("references", "external links", "further reading", "notes", "see also", "sources", "bibliography",
                "citations", "footnotes")


class WikiError(Exception):
    """Something went wrong fetching; the message is fit to show the plant and its human."""


class _StayOnWikipedia(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).netloc != HOST:
            raise WikiError("Wikipedia tried to send the lookup to another website, so it was stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _split(query: str):
    """'Pilea peperomioides about propagation' -> ('Pilea peperomioides', 'propagation', False);
    'Pilea peperomioides in full' -> ('Pilea peperomioides', '', True)."""
    query = " ".join(query.split())[:200]
    full = re.search(r"[\s,;(]*\b(in full|full article|whole article|full)\)?$", query, re.I)
    if full and full.start() > 0:
        return query[:full.start()].strip(), "", True
    m = re.match(r"^(.+?)\s+about\s+(.+)$", query, re.I)
    return (m.group(1), m.group(2), False) if m else (query, "", False)


def _without_back_matter(text: str) -> str:
    """The article without its reference lists, link lists and the like."""
    keep, skipping = [], False
    for block in re.split(r"(?m)^(?===+[^=])", text):
        heading = re.match(r"^==+\s*(.+?)\s*==+", block)
        if heading and heading.group(0).count("=") <= 4:  # a main section: decide whether its back matter
            skipping = heading.group(1).strip().lower() in _BACK_MATTER
        if not skipping:
            keep.append(block)
    return "".join(keep).strip()


def whole(text: str) -> str:
    """The whole article, without its reference lists, up to FULL_CHARS."""
    text = _without_back_matter(text)
    return text if len(text) <= FULL_CHARS else text[:FULL_CHARS] + "\n[... the rest of the article is cut off here]"


def fetch(search: str):
    """The best-matching article: (title, address, plain text with == Headings ==, other matching titles,
    titles of the articles it links to), or None if there isn't one. One request does all of it."""
    params = {
        "action": "query", "format": "json", "formatversion": "2", "redirects": "1",
        "generator": "search", "gsrsearch": search, "gsrlimit": "1", "gsrnamespace": "0",
        "prop": "extracts|info|links", "inprop": "url", "explaintext": "1", "exsectionformat": "wiki",
        "plnamespace": "0", "pllimit": "max",
        "list": "search", "srsearch": search, "srlimit": "8", "srnamespace": "0", "srprop": "",
    }
    request = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.build_opener(_StayOnWikipedia).open(request, timeout=TIMEOUT) as response:
            raw = response.read(MAX_BYTES + 1)
    except WikiError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError):
        raise WikiError("Wikipedia couldn't be reached just now. Try again later.")
    if len(raw) > MAX_BYTES:
        raise WikiError("That Wikipedia answer was too big to read.")
    try:
        query = json.loads(raw.decode("utf-8")).get("query", {})
        pages = query.get("pages", [])
        matches = [str(r.get("title", "")) for r in query.get("search", []) if isinstance(r, dict)]
    except (ValueError, AttributeError):
        raise WikiError("Wikipedia sent back something that couldn't be read.")
    page = next((p for p in pages if isinstance(p, dict) and p.get("extract")), None)
    if not page:
        return None
    address = str(page.get("fullurl", ""))
    if urllib.parse.urlsplit(address).netloc != HOST:
        address = f"https://{HOST}/wiki/" + urllib.parse.quote(str(page.get("title", "")).replace(" ", "_"))
    title = str(page.get("title", ""))
    others = [t for t in matches if t and t != title][:7]
    links = [str(l.get("title", "")) for l in page.get("links", []) if isinstance(l, dict) and l.get("title")]
    return title, address, str(page["extract"]), others, links


def _get(url: str, host: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if urllib.parse.urlsplit(newurl).netloc != host:
                raise WikiError("Wikipedia tried to send the lookup to another website, so it was stopped.")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    try:
        with urllib.request.build_opener(Stay).open(request, timeout=TIMEOUT) as response:
            raw = response.read(limit + 1)
    except WikiError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError):
        raise WikiError("Wikipedia couldn't be reached just now. Try again later.")
    if len(raw) > limit:
        raise WikiError("That was too big to fetch from Wikipedia.")
    return raw


# ------------------------------------------------------------------ the page itself, with tables and pictures

_SKIP_CLASSES = ("mw-editsection", "navbox", "reflist", "references", "mw-references-wrap", "hatnote", "ambox",
                 "metadata", "noprint", "shortdescription", "toc", "mw-empty-elt", "sistersitebox", "side-box",
                 "portal", "authority-control", "catlinks", "mw-cite-backlink", "sidebar", "vertical-navbox",
                 "mw-jump-link", "reference", "error", "mwe-math-fallback-image-inline",
                 "mwe-math-fallback-image-display", "navigation-not-searchable", "stub")
_VOID = {"br", "img", "hr", "meta", "link", "input", "wbr", "source", "col", "area", "base", "embed", "track"}
_CAPTIONS = ("infobox-caption", "gallerytext", "thumbcaption")
_PIC = "\x00PIC%d\x00"


class _Page(html.parser.HTMLParser):
    """Turns a Wikipedia page into plain text they can read: == headings ==, paragraphs, lists, tables as rows,
    the fact box as 'label: value' lines, and a numbered marker where each picture sat."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out, self.buf = [], []
        self.stack = []      # (tag, kind) of open elements
        self.sinks = []      # where text goes when it isn't a plain paragraph: innermost last
        self.tables = []     # open tables: {"infobox", "rows", "row", "caption"}
        self.pictures = []   # {"src", "width", "caption", "alt"}
        self.containers = []  # for each open picture holder, how many pictures there were when it opened
        self.skipping = 0

    # -- helpers
    def _write(self, text: str) -> None:
        (self.sinks[-1] if self.sinks else self.buf).append(text)

    def _flush(self, prefix: str = "") -> None:
        text = " ".join("".join(self.buf).split())
        self.buf = []
        if text:
            self.out.append(prefix + text)

    @staticmethod
    def _clean(parts: list) -> str:
        return " ".join("".join(parts).split())

    # -- parsing
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag in _VOID:
            if self.skipping:
                return
            if tag == "br":
                self._write(", " if self.tables and self.sinks else "\n")
            elif tag == "img" and not any(c.startswith("mwe-math") for c in classes):
                self._picture(a)
            return
        kind = "plain"
        if self.skipping or tag in ("style", "script", "noscript") or a.get("id") == "toc" \
                or any(c in _SKIP_CLASSES for c in classes) or (tag == "sup" and "reference" in classes):
            self.skipping += 1
            kind = "skip"
        elif tag == "math":
            alt = re.sub(r"^\{\\displaystyle\s*(.*)\}$", r"\1", (a.get("alttext") or "").strip())
            if alt:
                self._write(f" {alt} ")
            self.skipping += 1
            kind = "skip"
        elif tag in ("h2", "h3", "h4"):
            self._flush()
            self.sinks.append([])
            kind = "heading"
        elif tag == "table":
            self._flush()
            self.tables.append({"infobox": "infobox" in classes, "rows": [], "row": None, "caption": ""})
            kind = "table"
        elif tag == "tr" and self.tables:
            self.tables[-1]["row"] = []
            kind = "row"
        elif tag in ("td", "th") and self.tables:
            self.sinks.append([])
            kind = "cell"
            if "infobox-image" in classes:
                self.containers.append(len(self.pictures))
                kind = "cell-pictures"
        elif tag == "caption" and self.tables:
            self.sinks.append([])
            kind = "table-caption"
        elif tag == "figcaption" or any(c in _CAPTIONS for c in classes):
            self.sinks.append([])
            kind = "caption"
        elif tag == "figure" or "gallerybox" in classes or "thumb" in classes:
            self.containers.append(len(self.pictures))
            kind = "pictures"
        elif tag in ("p", "li", "dd", "dt", "blockquote") and not self.sinks:
            self._flush()
            kind = "block"
        self.stack.append((tag, kind))

    def handle_startendtag(self, tag, attrs):
        if tag in _VOID:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in _VOID or not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            open_tag, kind = self.stack.pop()
            self._close(open_tag, kind)
            if open_tag == tag:
                break

    def _close(self, tag: str, kind: str) -> None:
        if kind == "skip":
            self.skipping -= 1
        elif kind == "heading":
            title = self._clean(self.sinks.pop())
            if title:
                marks = "=" * (int(tag[1]))
                self.out.append(f"{marks} {title} {marks}")
        elif kind in ("cell", "cell-pictures"):
            text = self._clean(self.sinks.pop())
            if kind == "cell-pictures":
                self.containers.pop()
            if self.tables and self.tables[-1]["row"] is not None:
                self.tables[-1]["row"].append(text)
        elif kind == "row":
            row = [c for c in (self.tables[-1]["row"] or []) if c]
            if row:
                self.tables[-1]["rows"].append(row)
            self.tables[-1]["row"] = None
        elif kind == "table-caption":
            self.tables[-1]["caption"] = self._clean(self.sinks.pop())
        elif kind == "table":
            self._table(self.tables.pop())
        elif kind == "caption":
            text = self._clean(self.sinks.pop())
            start = self.containers[-1] if self.containers else max(0, len(self.pictures) - 1)
            for pic in self.pictures[start:]:
                if not pic["caption"]:
                    pic["caption"] = text
        elif kind == "pictures":
            self.containers.pop()
        elif kind == "block":
            self._flush("- " if tag == "li" else "")
        elif tag == "div" and not self.sinks:
            self._flush()

    def handle_data(self, data):
        if not self.skipping:
            self._write(data)

    def _picture(self, a: dict) -> None:
        src = a.get("src") or ""
        if src.startswith("//"):
            src = "https:" + src
        try:
            width = int(a.get("data-file-width") or a.get("width") or 0)
            shown = int(a.get("width") or 0)
        except ValueError:
            width = shown = 0
        if urllib.parse.urlsplit(src).netloc != IMAGE_HOST or (shown and shown < 50):
            return  # an icon, a flag, a map tile or a formula: not a picture
        self.pictures.append({"src": src, "width": width, "caption": "", "alt": " ".join((a.get("alt") or "").split())})
        self._write(_PIC % (len(self.pictures) - 1))

    def _table(self, table: dict) -> None:
        rows = table["rows"]
        if not rows:
            return
        if table["infobox"]:
            lines = ["[Fact box]"] + [f"{r[0].rstrip(':')}: {'; '.join(r[1:])}" if len(r) > 1 else r[0] for r in rows]
            lines.append("[End of fact box]")
        else:
            lines = ["[Table" + (f": {table['caption']}" if table["caption"] else "") + "]"]
            lines += [" | ".join(r) for r in rows[:MAX_TABLE_ROWS]]
            if len(rows) > MAX_TABLE_ROWS:
                lines.append(f"[... {len(rows) - MAX_TABLE_ROWS} more rows]")
            lines.append("[End of table]")
        text = "\n".join(lines)
        if self.sinks:  # a table inside another table's cell
            self._write(" " + text.replace("\n", "; ") + " ")
        else:
            self.out.append(text)


def read_page(page_html: str):
    """(the article as text, its pictures) from a page's HTML. Pictures are numbered from 1 in the order they
    appear, each {"n", "url", "caption"}; the text has '[Picture n: caption]' where each one sat."""
    page = _Page()
    page.feed(page_html)
    page.close()
    while page.stack:
        page._close(*page.stack.pop())
    page._flush()
    text = "\n\n".join(page.out)
    kept, numbers = [], {}
    for i, pic in enumerate(page.pictures):
        caption = pic["caption"] or pic["alt"]
        if not caption and pic["width"] < 200:
            continue  # nothing to say about it and too small to matter
        numbers[i] = len(kept) + 1
        kept.append({"n": len(kept) + 1, "url": _bigger(pic["src"], pic["width"]), "caption": caption[:300]})

    def marker(m):
        n = numbers.get(int(m.group(1)))
        return f"\n[Picture {n}: {kept[n - 1]['caption'] or 'no caption'}]\n" if n else ""
    text = re.sub(r"\x00PIC(\d+)\x00", marker, text)
    text = re.sub(r"(?m)^(- [^\n]*)\n\n(?=- )", r"\1\n", text)  # keep a list's items together
    return re.sub(r"\n{3,}", "\n\n", text).strip(), kept


def _bigger(src: str, file_width: int) -> str:
    """The address of a picture at a size worth looking at: the page only uses small thumbnails."""
    if "/thumb/" not in src:
        return src
    base, last = src.rsplit("/", 1)
    m = re.match(r"\d+px-(.+)$", last)
    if not m:
        return src
    original = base.replace("/thumb/", "/", 1)
    drawn = original.lower().endswith((".svg", ".tif", ".tiff", ".pdf", ".djvu", ".xcf", ".ogv", ".webm"))
    if drawn or file_width > 1280:
        return f"{base}/960px-{m.group(1)}"  # one of Wikipedia's standard sizes
    return original


def fetch_page(title: str):
    """(text, pictures) for an article read from the page itself, or None if that didn't work."""
    params = {"action": "parse", "format": "json", "formatversion": "2", "redirects": "1", "page": title,
              "prop": "text", "disableeditsection": "1", "disabletoc": "1"}
    try:
        raw = _get(f"{API}?{urllib.parse.urlencode(params)}", HOST, MAX_PAGE_BYTES)
        page_html = json.loads(raw.decode("utf-8"))["parse"]["text"]
        if not isinstance(page_html, str):
            return None
        return read_page(page_html)
    except Exception:  # anything odd about the page: they still gets the plain-text version
        return None


_PICTURES: dict = {}  # title -> the pictures of articles looked up since the program started


def picture_request(query: str):
    """'Xylem picture 3' -> ('Xylem', 3); anything else -> None."""
    m = re.match(r"^(.+?)[\s,;:]+(?:picture|image|figure|photo)\s*(?:number\s*|no\.?\s*|#)?(\d{1,3})$",
                 " ".join(query.split()), re.I)
    return (m.group(1).strip(), int(m.group(2))) if m else None


def picture(title: str, n: int):
    """One picture from an article: (the article's title, caption, media type, the picture's bytes).
    Raises WikiError with a message fit to show them if there's no such picture or it can't be shown."""
    pictures = _PICTURES.get(title)
    if pictures is None:
        found = fetch(title)
        if not found:
            raise WikiError(f"Wikipedia has no article matching \"{title}\".")
        title = found[0]
        page = fetch_page(title)
        pictures = _PICTURES[title] = page[1] if page else []
    pic = next((p for p in pictures if p["n"] == n), None)
    if not pic:
        raise WikiError(f"\"{title}\" has {len(pictures)} pictures, so there's no picture {n}." if pictures
                        else f"\"{title}\" has no pictures you can look at.")
    if urllib.parse.urlsplit(pic["url"]).netloc != IMAGE_HOST or not pic["url"].startswith("https://"):
        raise WikiError("That picture isn't kept on Wikipedia's own picture store, so it wasn't fetched.")
    data = _get(pic["url"], IMAGE_HOST, MAX_PICTURE_BYTES)
    mime = sniff(data)
    dims = size(data, mime) if mime else None
    if not mime or (dims and max(dims) > MAX_SIDE):
        raise WikiError("That picture is in a format or size that can't be shown to you.")
    return title, pic["caption"], mime, data


RELATED = 20  # linked articles to suggest


def related(title: str, text: str, links: list) -> list:
    """The linked articles most worth following: the article's own "See also" list first, then the links its text
    mentions most often (an article links to hundreds of pages, most of them in passing)."""
    linked = {l.lower(): l for l in links if l != title}
    see_also = []
    m = re.search(r"(?ms)^==\s*See also\s*==\s*$(.*?)(?=^==[^=]|\Z)", text)
    for line in (m.group(1).splitlines() if m else []):
        found = linked.get(line.strip().lower())
        if found and found not in see_also:
            see_also.append(found)
    body = _without_back_matter(text).lower()
    counted = sorted(((body.count(l.lower()), l) for l in linked.values() if l not in see_also), key=lambda c: -c[0])
    return (see_also + [l for n, l in counted if n])[:RELATED]


def shorten(title: str, text: str, topic: str) -> str:
    """The opening, the section headings, then the passages most about the topic (or simply what follows the
    opening, if the topic is just the article's own subject)."""
    lead, _, body = _without_back_matter(text).partition("\n==")
    body = "==" + body if body else ""
    headings = [h for h in re.findall(r"^==+\s*(.+?)\s*==+\s*$", body, re.M) if h.lower() not in _BACK_MATTER]
    title_words = set(re.findall(r"[a-z0-9']+", title.lower()))
    topic = " ".join(w for w in re.findall(r"[A-Za-z0-9']+", topic) if w.lower() not in title_words)
    passages, _ = find_passages(body, topic, PASSAGE_CHARS, where=False) if topic else ("", 0)
    if not passages:
        passages = body[:PASSAGE_CHARS]
    parts = [lead.strip()[:LEAD_CHARS]]
    if headings:
        parts.append("Sections: " + ", ".join(headings[:40]))
    if passages.strip():
        parts.append(passages.strip())
    return "\n\n".join(parts)


def lookup(query: str):
    """Looks a query up. Returns (title, address, text, whole article?, other matching titles, related linked
    articles) or None if nothing matched. Anything is searched as it is and gives the whole article; 'X about Y' gives the parts of X about Y;
    'X in full' is the same as plain X (kept because they may well say it)."""
    search, about, _ = _split(query)
    found = fetch(search)
    if not found:
        return None
    title, address, text, others, links = found
    nearby = related(title, text, links)
    page = fetch_page(title)
    if page and len(page[0]) >= len(text) * 0.6:  # the page itself, with its tables, fact box and captions
        text, _PICTURES[title] = page
        if len(_PICTURES) > 200:
            _PICTURES.pop(next(iter(_PICTURES)))
    if about:
        return title, address, shorten(title, text, about), False, others, nearby
    return title, address, whole(text), True, others, nearby


if __name__ == "__main__":
    try:
        result = lookup(" ".join(sys.argv[1:]) or "Pilea peperomioides")
    except WikiError as e:
        sys.exit(f"Not working: {e}")
    if not result:
        sys.exit("Wikipedia was reached, but has no article matching that.")
    print(f"It works. {result[0]} ({result[1]}), {len(result[2]):,} characters{' (the whole article)' if result[3] else ''}.")
    rich = result[0] in _PICTURES
    print("Tables, fact box and picture captions: " + (f"yes ({len(_PICTURES[result[0]])} pictures)" if rich else
          "no, this is Wikipedia's plain-text version (the page itself couldn't be read)") + "\n")
    print(result[2][:1500])
    if result[4]:
        print("\nOther articles that matched: " + "; ".join(result[4]))
    if result[5]:
        print("\nArticles it links to: " + "; ".join(result[5]))
