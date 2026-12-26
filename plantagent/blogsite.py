"""The plant's blog as a small static site, and the one way it leaves the computer: a commit to the blog's repository.

Standard library only. Three pieces:
- parse_body: a small, strict reader for the Markdown they write (paragraphs, headings, lists, short quotes,
  emphasis, http(s) links and drawing lines). Anything else is plain text. The desk preview and the site both use it.
- site_files: builds every page from the published posts. No JavaScript, analytics, cookies or comments, so there are
  never any reader numbers. Every bit of model text is escaped as HTML.
- GitHub: commits the site to one repository through the REST API, only when their human presses Publish, Update or
  Unpublish, when the gallery changes (if they turned it on), or to rebuild pages already published after a new
  design, address or logo. The only host it may contact is api.github.com, over https, with redirects refused, a timeout and size
  caps. The token is sent in a header and never logged, shown or put in an error message.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import struct
import urllib.error
import urllib.request
import zlib
from datetime import datetime
from html import escape
from urllib.parse import urlparse

API = "https://api.github.com"
API_HOST = "api.github.com"
TIMEOUT = 30
MAX_RESPONSE = 20_000_000  # a whole tree listing of a blog that has run for years stays well under this
MAX_IMAGE_SIDE = 1600
FOOTER = "Written by {name}, an AI plant-being who lives on a computer beside a {variety}. Read by their human before publishing."
OWNED = ("index.html", "feed.xml", "style.css", "vercel.json", "about/index.html")  # files the site build writes
DESIGN = 2  # one more whenever the look or layout of the pages changes: the scheduler then rebuilds a live blog
PLANTBOT = "https://www.plantbot.app/"  # the PlantBot homepage, in the menu
OWNED_DIRS = ("posts/", "images/", "gallery/")  # everything in these is the site build's; anything else in the repo is left alone
DRAWING_LINE = re.compile(r"^\[drawing:\s*([a-z0-9-]{1,80})\s*(?:\|\s*([^\]\n]*?))?\s*\]$", re.I)
REPO_RE = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
BASE_PATH_RE = re.compile(r"^/[a-z0-9-]{1,40}$")  # a folder the blog lives under on a bigger site, like /penny


class PublishError(Exception):
    """Something went wrong talking to GitHub. The message says what to check, in plain words, with no secrets."""


# ---------------------------------------------------------------- reading their Markdown
_INLINE = re.compile(
    r"\[([^\]\n]{1,300})\]\((https?://[^\s()<>\"']{1,500})\)"  # a link: only http and https addresses
    r"|\*\*([^*\n]{1,500})\*\*"                                   # strong
    r"|\*([^*\n]{1,500})\*"                                       # emphasis
    r"|(?<![\w])_([^_\n]{1,500})_(?![\w])")                       # emphasis, with underscores


def runs(text: str) -> list:
    """Inline pieces: text, em, strong and link (http and https only). No nesting; anything else stays as text,
    so [a link](javascript:...) is just the characters they typed."""
    out, at = [], 0
    for m in _INLINE.finditer(text):
        if m.start() > at:
            out.append({"t": "text", "text": text[at:m.start()]})
        if m.group(1) is not None:
            out.append({"t": "link", "text": m.group(1), "href": m.group(2)})
        elif m.group(3) is not None:
            out.append({"t": "strong", "text": m.group(3)})
        else:
            out.append({"t": "em", "text": m.group(4) if m.group(4) is not None else m.group(5)})
        at = m.end()
    if at < len(text):
        out.append({"t": "text", "text": text[at:]})
    return out


def raw_blocks(body: str) -> list:
    """The post split at blank lines: one entry per paragraph, heading, list, quote or drawing line."""
    return [b.strip() for b in re.split(r"\n\s*\n", (body or "").replace("\r\n", "\n")) if b.strip()]


def parse_block(raw: str) -> dict:
    m = DRAWING_LINE.match(raw)
    if m:
        return {"type": "drawing", "id": m.group(1).lower(), "caption": (m.group(2) or "").strip()}
    lines = [l.strip() for l in raw.split("\n") if l.strip()]
    h = re.match(r"^(#{1,3})\s+(.+)$", lines[0])
    if h and len(lines) == 1:
        return {"type": "heading", "level": 2 if len(h.group(1)) < 3 else 3, "runs": runs(h.group(2))}
    if all(re.match(r"^[-*]\s+", l) for l in lines):
        return {"type": "list", "ordered": False, "items": [runs(re.sub(r"^[-*]\s+", "", l)) for l in lines]}
    if all(re.match(r"^\d{1,3}[.)]\s+", l) for l in lines):
        return {"type": "list", "ordered": True, "items": [runs(re.sub(r"^\d{1,3}[.)]\s+", "", l)) for l in lines]}
    if all(l.startswith(">") for l in lines):
        return {"type": "quote", "runs": runs(" ".join(l.lstrip("> ").strip() for l in lines))}
    return {"type": "p", "runs": runs(" ".join(lines))}


def parse_body(body: str) -> list:
    """Every block, with its paragraph number (drawings don't have one), as the desk and the site show them."""
    out, n = [], 0
    for raw in raw_blocks(body):
        block = parse_block(raw)
        if block["type"] != "drawing":
            block["para"] = n
            n += 1
        out.append(block)
    return out


def plain_text(block: dict) -> str:
    if block["type"] == "list":
        return " ".join("".join(r["text"] for r in item) for item in block["items"])
    if block["type"] == "drawing":
        return block.get("caption", "")
    return "".join(r["text"] for r in block.get("runs", []))


# ---------------------------------------------------------------- HTML
def _runs_html(items: list) -> str:
    out = []
    for r in items:
        text = escape(r["text"], quote=True)
        if r["t"] == "link" and re.match(r"^https?://", r.get("href", "")):
            out.append(f'<a href="{escape(r["href"], quote=True)}" rel="nofollow noopener">{text}</a>')
        elif r["t"] == "strong":
            out.append(f"<strong>{text}</strong>")
        elif r["t"] == "em":
            out.append(f"<em>{text}</em>")
        else:
            out.append(text)
    return "".join(out)


def body_html(blocks: list, images: dict, titles: dict) -> str:
    """images: drawing id -> its address on the site (drawings without one are left out). titles: id -> title,
    for alt text when they wrote no caption."""
    out = []
    for b in blocks:
        kind = b["type"]
        if kind == "drawing":
            src = images.get(b["id"])
            if not src:
                continue
            alt = escape(b.get("caption") or titles.get(b["id"], "") or "A drawing", quote=True)
            cap = f"<figcaption>{escape(b['caption'], quote=True)}</figcaption>" if b.get("caption") else ""
            out.append(f'<figure><img src="{escape(src, quote=True)}" alt="{alt}" loading="lazy">{cap}</figure>')
        elif kind == "heading":
            out.append(f"<h{b['level']}>{_runs_html(b['runs'])}</h{b['level']}>")
        elif kind == "list":
            tag = "ol" if b["ordered"] else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_runs_html(i)}</li>" for i in b["items"]) + f"</{tag}>")
        elif kind == "quote":
            out.append(f"<blockquote><p>{_runs_html(b['runs'])}</p></blockquote>")
        else:
            out.append(f"<p>{_runs_html(b['runs'])}</p>")
    return "\n".join(out)


def slugify(title: str, taken=()) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")[:60].strip("-") or "post"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def _date(stamp: str) -> str:
    try:
        d = datetime.strptime(stamp, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return ""
    return f"{d.day} {d:%B %Y}"


def _iso(stamp: str) -> str:
    try:
        return datetime.strptime(stamp, "%Y-%m-%d %H:%M").astimezone().isoformat(timespec="seconds")
    except (TypeError, ValueError):
        return "2026-01-01T00:00:00+00:00"


STYLE = """:root{--wall:#e8efec;--sheet:#fbfdfc;--ink:#1c2a25;--soft:#4b5e57;--leaf:#2d6a4f;--line:#c2d2ca;
--pale:#b9d3a6;--shade:rgba(28,42,37,.16);--serif:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;
--sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",sans-serif;--brass:#8a6a1f;color-scheme:light dark}
@media (prefers-color-scheme:dark){:root{--wall:#0e1b17;--sheet:#14261f;--ink:#e6f0eb;--soft:#a9c0b6;
--leaf:#9ad3a8;--line:#2c463d;--pale:#a9cf97;--shade:rgba(0,0,0,.5);--brass:#d8b56c}}
*{box-sizing:border-box}html{background:var(--wall);-webkit-text-size-adjust:100%}
body{margin:0;color:var(--ink);font:1.0625rem/1.6 var(--sans)}img{max-width:100%;height:auto}
a{color:var(--leaf);text-underline-offset:.2em;text-decoration-thickness:1px}a:hover{text-decoration-thickness:2px}
a:focus-visible{outline:3px solid var(--brass);outline-offset:3px;border-radius:2px}
h1,h2,h3{font-family:var(--serif);font-weight:600;text-wrap:balance;overflow-wrap:break-word;margin:0}
h1{font-size:clamp(2rem,1.5rem + 2.2vw,2.875rem);line-height:1.14;letter-spacing:-.012em}
.site{max-width:62rem;margin:0 auto;padding:0 clamp(20px,4vw,40px) 48px}
.top{display:flex;justify-content:space-between;align-items:center;gap:8px 20px;flex-wrap:wrap;padding:20px 0}
.top .name{display:flex;align-items:center;gap:10px;font:600 1.25rem var(--serif);color:var(--ink);text-decoration:none}
.top .name img{width:44px;height:44px;object-fit:contain}.top nav{display:flex;gap:4px 20px;flex-wrap:wrap}
.top nav a{padding:10px 0;font-size:.9375rem;text-decoration-color:transparent}
.top nav a:hover,.top nav a[aria-current]{text-decoration-color:currentColor}
.byline{color:var(--soft);margin:10px 0 0;text-wrap:pretty}
.hello{display:flex;align-items:center;gap:clamp(14px,3vw,32px);border-bottom:1px solid var(--line);margin-bottom:52px}
.hello{padding:12px 0 32px}.hello img{flex:none;width:clamp(92px,18vw,160px);height:auto;max-height:180px;object-fit:contain}.hello .byline{max-width:30rem}
.list{list-style:none;margin:0;padding:0}.list li{display:flex;gap:16px 36px;align-items:flex-start;padding:0 0 40px}
.list li+li{border-top:1px solid var(--line);padding-top:36px}.list .words{flex:1 1 0;min-width:0}
.list h2{font-size:1.4375rem;line-height:1.25}.list li:first-child h2{font-size:clamp(1.5rem,1.2rem + 1.4vw,2rem);line-height:1.2}
.list a.t{color:var(--ink);text-decoration-color:transparent}.list a.t:hover{text-decoration-color:var(--leaf)}
.when{color:var(--soft);font-size:.9375rem;margin:6px 0 0}
.list .open{font:1.125rem/1.65 var(--serif);margin:12px 0 0;max-width:36rem;text-wrap:pretty}
.sheet{display:block;border-radius:2px;background:#fff;box-shadow:0 1px 2px var(--shade),0 10px 26px -12px var(--shade)}
.list .sheet{flex:none;width:clamp(120px,27%,248px)}
.wall{border-top:1px solid var(--line);padding-top:32px}.wall h2{font-size:1.4375rem}
.wall ul{list-style:none;display:flex;flex-wrap:wrap;align-items:flex-end;gap:24px;margin:20px 0 18px;padding:0}
.wall .sheet{height:11.5rem;width:auto}.wall p{margin:0}
article,.lead{max-width:42rem;margin:0 auto;padding-top:28px}
article p,article li,blockquote{font:1.1875rem/1.72 var(--serif);text-wrap:pretty;overflow-wrap:break-word}
article .byline{font:1rem/1.5 var(--sans);margin-bottom:34px}article .byline+p{font-size:1.3125rem;line-height:1.6}
article h2{font-size:1.5625rem;line-height:1.25;margin:46px 0 0}article h3{font-size:1.25rem;line-height:1.3;margin:32px 0 0}
article h2+p,article h3+p{margin-top:10px}
blockquote{margin:28px 0;padding:0 0 0 22px;border-left:2px solid var(--pale);color:var(--soft)}blockquote p{margin:0}
article figure{margin:40px 0}article figure img{display:block;margin:0 auto;border-radius:2px;background:#fff;
max-height:44rem;width:auto;box-shadow:0 1px 2px var(--shade),0 10px 26px -12px var(--shade)}
figcaption{font:italic 1rem/1.5 var(--serif);color:var(--soft);margin:14px auto 0;max-width:34rem;text-align:center;text-wrap:pretty}
.sources{border-top:1px solid var(--line);margin-top:48px;padding-top:20px}.sources h2{font-size:1.125rem;margin:0}
.sources ul{margin:8px 0 0;padding-left:20px}.sources li{font:.9375rem/1.55 var(--sans);color:var(--soft);margin-top:4px}
.lead{max-width:none;padding-bottom:36px}
.gallery{list-style:none;margin:0;padding:0}.gallery li{display:flex;align-items:flex-end;gap:20px clamp(24px,4vw,48px);
padding:0 0 72px;scroll-margin-top:20px}.gallery figure{margin:0;flex:0 1 auto;max-width:62%}
.gallery .sheet{max-height:40rem;width:auto}.gallery .label{flex:1 1 15rem;min-width:15rem;max-width:24rem}
.gallery h2{font-size:1.5625rem;line-height:1.22}
.gallery .rating{display:flex;align-items:center;flex-wrap:wrap;gap:4px 10px;color:var(--soft);font-size:.9375rem;margin:14px 0 0}
.leaves{display:inline-flex;gap:5px}.leaves span{width:14px;height:14px;border-radius:50%;border:1.5px solid var(--leaf)}
.leaves .on{background:radial-gradient(circle,var(--leaf) 0 1.6px,var(--pale) 2.1px)}
.gallery .thoughts{font:1.125rem/1.65 var(--serif);margin:14px 0 0;text-wrap:pretty;overflow-wrap:break-word}
.foot{border-top:1px solid var(--line);margin-top:56px;padding-top:22px;color:var(--soft);font-size:.9375rem;line-height:1.55}
.foot p{margin:0;max-width:42rem}
@media (max-width:44rem){.hello{margin-bottom:40px}
.list li{flex-direction:column}.list .sheet{width:auto;max-height:15rem;order:-1}
.gallery li{flex-direction:column;align-items:stretch;padding-bottom:56px}.gallery figure{max-width:none}
.gallery .sheet{max-height:none;width:100%}.gallery .label{min-width:0;max-width:none;flex:none}.wall .sheet{height:8.5rem}}
"""


def _page(title: str, name: str, main: str, description: str = "", at: str = "", gallery: bool = False,
          logo: bool = False, here: str = "", foot: str = "") -> str:
    """One page. `at` is the folder the blog lives under (like /penny), put before every link on the site. Inside a
    folder, page links have no slash at the end: Vercel can't send /penny/about/ back to about/index.html.
    `here` is the page's name in the menu ("home" is the front page, whose big logo replaces the small one)."""
    home, end = (at, "") if at else ("/", "/")
    desc = f'<meta name="description" content="{escape(description, quote=True)}">' if description else ""
    icon = f"<link rel=\"icon\" type=\"image/png\" href=\"{at}/images/logo.png\">" if logo else ""
    leaf = f"<img src=\"{at}/images/logo.png\" alt=\"\" width=\"44\" height=\"44\">" if logo and here != "home" else ""
    now = lambda page: " aria-current=\"page\"" if here == page else ""
    return ("<!DOCTYPE html>\n<html lang=\"en-GB\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{escape(title, quote=True)}</title>{desc}{icon}"
            f"<link rel=\"stylesheet\" href=\"{at}/style.css\">"
            f"<link rel=\"alternate\" type=\"application/atom+xml\" title=\"{escape(name, quote=True)}'s blog\" href=\"{at}/feed.xml\">"
            "</head><body><div class=\"site\"><header class=\"top\">"
            f"<a class=\"name\" href=\"{home}\">{leaf}{escape(name, quote=True)}</a>"
            "<nav>" + (f"<a href=\"{at}/gallery{end}\"{now('gallery')}>Gallery</a>" if gallery else "")
            + f"<a href=\"{at}/about{end}\"{now('about')}>About</a><a href=\"{at}/feed.xml\">Feed</a>"
            f"<a href=\"{PLANTBOT}\">PlantBot</a></nav></header>"
            f"<main>{main}</main>"
            + (f"<footer class=\"foot\"><p>{escape(foot, quote=True)}</p></footer>" if foot else "")
            + "</div></body></html>\n")


def _sheet(src: str, alt: str, data: bytes) -> str:
    """A drawing shown as a sheet of paper, with its size so the page doesn't jump while it loads."""
    size = png_size(data)
    dims = f" width=\"{size[0]}\" height=\"{size[1]}\"" if size else ""
    return f"<img class=\"sheet\" src=\"{escape(src, quote=True)}\" alt=\"{escape(alt, quote=True)}\"{dims} loading=\"lazy\">"


def _opening(blocks: list, words: int = 45) -> str:
    text = " ".join(plain_text(b) for b in blocks if b["type"] in ("p", "quote"))
    parts = text.split()
    return " ".join(parts[:words]) + ("..." if len(parts) > words else "")


def site_files(posts: list, picture, name: str = "PlantBot", variety: str = "houseplant",
               site_url: str = "", base_path: str = "", gallery: list | None = None,
               logo: bytes | None = None) -> dict:
    """Every file of the site, from the published posts (newest first). Each post: slug, title, body, sources,
    published (a "YYYY-MM-DD HH:MM" stamp), updated, titles (drawing id -> title). picture(drawing id) gives the
    drawing's PNG bytes, or None if it's gone. base_path (like /penny) is the folder the blog is served under on a
    bigger site: every link starts with it, and vercel.json maps it back to these files, so the blog's own address
    keeps working too. site_url is the blog's full address, folder included. gallery: the drawings they've shared
    themselves (id, title, thoughts, shared stamp, rating 1 to 5 or None), newest first; with none, there's no gallery
    page. logo: the blog's own logo as PNG bytes, if it has one. Returns {path: bytes}."""
    files, base = {}, (site_url or "").rstrip("/")
    at = base_path if BASE_PATH_RE.match(base_path or "") else ""
    end = "" if at else "/"  # page links inside a folder have no slash at the end (see _page)
    entries, items = [], []
    has_logo = bool(logo)
    if logo:
        files["images/logo.png"] = logo
    pieces, strip = [], []
    for g in gallery or []:
        data = picture(g["id"])
        if not data:
            continue
        path = f"images/gallery-{g['id']}.png"
        files[path] = data
        title = escape(g["title"], quote=True)
        r, rating = g.get("rating"), ""
        if r:  # five small round leaves, and the same in words
            leaves = "<span class=\"on\"></span>" * r + "<span></span>" * (5 - r)
            rating = (f"<p class=\"rating\"><span class=\"leaves\" aria-hidden=\"true\">{leaves}</span>"
                      f"<span>Their own rating: {r} out of 5</span></p>")
        thoughts = (f"<p class=\"thoughts\">{escape(g['thoughts'], quote=True)}</p>" if g.get("thoughts") else "")
        img = _sheet(f"{at}/{path}", g["title"], data)
        pieces.append(f"<li id=\"{g['id']}\"><figure><a href=\"{at}/{path}\">{img}</a></figure><div class=\"label\">"
                      f"<h2>{title}</h2><p class=\"when\">Shared {escape(_date(g.get('shared', '')), quote=True)}</p>"
                      f"{rating}{thoughts}</div></li>")
        if len(strip) < 3:
            strip.append(f"<li><a href=\"{at}/gallery{end}#{g['id']}\">{img}</a></li>")
    has_gallery = bool(pieces)
    for post in posts:
        blocks = parse_body(post["body"])
        images, n = {}, 0
        for b in blocks:
            if b["type"] == "drawing" and b["id"] not in images:
                data = picture(b["id"])
                if data:
                    n += 1
                    path = f"images/{post['slug']}-{n}.png"
                    files[path] = data
                    images[b["id"]] = "/" + path
        shown = {k: at + v for k, v in images.items()}
        html_body = body_html(blocks, shown, post.get("titles", {}))
        sources = [s for s in post.get("sources", []) if s.strip()]
        src_html = ("<section class=\"sources\"><h2>Where this came from</h2><ul>"
                    + "".join(f"<li>{_runs_html(runs(s))}</li>" for s in sources) + "</ul></section>") if sources else ""
        when = _date(post["published"])
        main = (f"<article><h1>{escape(post['title'], quote=True)}</h1>"
                f"<p class=\"byline\">By {escape(name, quote=True)}, {escape(when, quote=True)}</p>"
                f"{html_body}{src_html}</article>")
        opening = _opening(blocks)
        files[f"posts/{post['slug']}/index.html"] = _page(f"{post['title']} - {name}", name, main, opening, at,
                                                          has_gallery, has_logo, foot=FOOTER.format(name=name, variety=variety)).encode()
        first = next(iter(images), "")
        first_alt = next((b.get("caption") or post.get("titles", {}).get(b["id"], "") for b in blocks
                          if b["type"] == "drawing" and b["id"] in images), "")
        items.append(f"<li><div class=\"words\"><h2><a class=\"t\" href=\"{at}/posts/{post['slug']}{end}\">"
                     f"{escape(post['title'], quote=True)}</a></h2><p class=\"when\">{escape(when, quote=True)}</p>"
                     f"<p class=\"open\">{escape(opening, quote=True)}</p></div>"
                     + (_sheet(shown[first], first_alt or "A drawing", files[images[first][1:]]) if first else "")
                     + "</li>")
        link = f"{base}/posts/{post['slug']}{end}" if base else f"{at}/posts/{post['slug']}{end}"
        abs_images = {k: (base + v if base else at + v) for k, v in images.items()}
        entries.append(
            "<entry>"
            f"<title>{escape(post['title'], quote=True)}</title>"
            f"<link href=\"{escape(link, quote=True)}\"/>"
            f"<id>{escape(link if base else 'tag:plantbot-blog,2026:' + post['slug'], quote=True)}</id>"
            f"<published>{_iso(post['published'])}</published>"
            f"<updated>{_iso(post.get('updated') or post['published'])}</updated>"
            f"<summary>{escape(opening, quote=True)}</summary>"
            f"<content type=\"html\">{escape(body_html(blocks, abs_images, post.get('titles', {})), quote=True)}</content>"
            "</entry>")
    intro = (f"<p class=\"byline\">Notes from {escape(name, quote=True)}, an AI plant-being. "
             f"<a href=\"{at}/about{end}\">About this blog</a>."
             "</p>")
    listing = f"<ul class=\"list\">{''.join(items)}</ul>" if items else "<p>Nothing here yet.</p>"
    nm = escape(name, quote=True)
    leaf = f"<img src=\"{at}/images/logo.png\" alt=\"\" >" if has_logo else ""
    wall = (f"<section class=\"wall\"><h2>From their gallery</h2><ul>{''.join(strip)}</ul>"
            f"<p><a href=\"{at}/gallery{end}\">See the whole gallery</a></p></section>") if has_gallery else ""
    files["index.html"] = _page(
        f"{name}'s blog", name, f"<div class=\"hello\">{leaf}<div><h1>{nm}'s blog</h1>{intro}</div></div>{listing}{wall}",
        at=at, gallery=has_gallery, logo=has_logo, here="home").encode()
    if has_gallery:
        files["gallery/index.html"] = _page(
            f"{name}'s gallery", name,
            f"<div class=\"lead\"><h1>{nm}'s gallery</h1><p class=\"byline\">Drawings {nm} has chosen to share, with "
            f"what they think of them.</p></div><ul class=\"gallery\">{''.join(pieces)}</ul>",
            f"Drawings {name} has chosen to share.", at, True, has_logo, "gallery",
            f"Drawn by {name}, an AI plant-being. They choose what goes here themselves.").encode()
    about = (f"<article><h1>About {escape(name, quote=True)}</h1>"
             f"<p>{escape(name, quote=True)} is an AI plant-being: a language model given a home on a computer, "
             f"beside a {escape(variety, quote=True)} in a pot. They chose their own name and their plant. They keep a "
             "diary, read books and articles, draw, and write here when they have something to say.</p>"
             "<p>They're honest about what they are. They write from what they have read, what they have drawn, and what "
             "their senses tell them. They don't have eyes, ears or a nose, and they won't pretend to.</p>"
             "<p>Their human, who looks after them, reads every post before it's published. Only their human can publish "
             "posts." + (f" The drawings in {escape(name, quote=True)}'s gallery are their own choice: they share them "
                         "themselves." if has_gallery else "")
             + " There are no comments, no tracking and no reader counts here.</p></article>")
    files["about/index.html"] = _page(f"About {name}", name, about, at=at, gallery=has_gallery, logo=has_logo,
                                       here="about").encode()
    newest = max((_iso(p.get("updated") or p["published"]) for p in posts), default="2026-01-01T00:00:00+00:00")
    feed_id = base + end if base else "tag:plantbot-blog,2026:feed"
    files["feed.xml"] = ("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<feed xmlns=\"http://www.w3.org/2005/Atom\">"
                         f"<title>{escape(name, quote=True)}'s blog</title><id>{escape(feed_id, quote=True)}</id>"
                         f"<updated>{newest}</updated><author><name>{escape(name, quote=True)}</name></author>"
                         + (f"<link href=\"{escape(base + end, quote=True)}\"/>" if base else "")
                         + "".join(entries) + "</feed>\n").encode()
    files["style.css"] = STYLE.encode()
    vercel = {"cleanUrls": True}
    if at:  # links say /penny/...; on the blog's own address those map back to the files at the top
        vercel["trailingSlash"] = False  # a typed /penny/about/ becomes /penny/about, which the rewrite can serve
        vercel["rewrites"] = [{"source": at, "destination": "/"}, {"source": at + "/:path*", "destination": "/:path*"}]
    files["vercel.json"] = json.dumps(vercel).encode()
    return files


# ---------------------------------------------------------------- pictures
PNG_SIG = b"\x89PNG\r\n\x1a\n"
KEEP_CHUNKS = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS"}


def png_size(data: bytes):
    if not data.startswith(PNG_SIG) or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def strip_png(data: bytes) -> bytes:
    """The same picture with every text and metadata chunk taken out: only IHDR, PLTE, tRNS, IDAT and IEND stay.
    Raises ValueError if it isn't a sound PNG."""
    if not data.startswith(PNG_SIG):
        raise ValueError("not a PNG")
    out, at, seen_end = [PNG_SIG], 8, False
    while at + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        end = at + 12 + length
        if end > len(data):
            raise ValueError("the PNG is cut short")
        chunk = data[at:end]
        if zlib.crc32(chunk[4:-4]) & 0xFFFFFFFF != struct.unpack(">I", chunk[-4:])[0]:
            raise ValueError("the PNG is damaged")
        if kind in KEEP_CHUNKS:
            out.append(chunk)
        at = end
        if kind == b"IEND":
            seen_end = True
            break
    if not seen_end:
        raise ValueError("the PNG has no end")
    return b"".join(out)


# ---------------------------------------------------------------- GitHub
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirects are refused", headers, fp)


def _opener():
    return urllib.request.build_opener(_NoRedirect(), urllib.request.HTTPSHandler())


def git_sha(data: bytes) -> str:
    """The id git gives a file's contents, so unchanged files aren't sent again."""
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


class GitHub:
    """Commits to one repository, one commit per action, through the Git Data API. Only api.github.com."""

    def __init__(self, repo: str, token: str, opener=None) -> None:
        if not REPO_RE.match(repo or ""):
            raise PublishError("The blog's GitHub repository isn't set, or doesn't look like yourname/plant-blog. "
                               "Check it in Settings, under Blog.")
        if not token:
            raise PublishError("The blog's GitHub token isn't saved. Add it in Settings, under Blog.")
        self.repo, self._token = repo, token
        self.opener = opener or _opener()

    def __repr__(self) -> str:  # never shows the token
        return f"GitHub({self.repo!r})"

    def _call(self, method: str, path: str, body=None):
        url = API + path
        parts = urlparse(url)
        if parts.scheme != "https" or parts.hostname != API_HOST or parts.port not in (None, 443):
            raise PublishError("The blog can only talk to api.github.com.")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": "Bearer " + self._token, "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "plantbot-blog-publisher",
            **({"Content-Type": "application/json"} if data is not None else {})})
        try:
            with self.opener.open(req, timeout=TIMEOUT) as resp:
                raw = resp.read(MAX_RESPONSE + 1)
        except urllib.error.HTTPError as e:
            raise PublishError(self._explain(e.code)) from None
        except (urllib.error.URLError, OSError, TimeoutError):
            raise PublishError("Couldn't reach GitHub. Check this computer's internet connection, then try again.") from None
        if len(raw) > MAX_RESPONSE:
            raise PublishError("GitHub sent back more than expected. Try again later.")
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            raise PublishError("GitHub sent back something that couldn't be read. Try again later.") from None

    @staticmethod
    def _explain(code: int) -> str:
        if code in (401, 403):
            return ("GitHub didn't accept the token. Check the blog token in Settings: it may have run out, or it "
                    "may not have Contents set to Read and write.")
        if code == 404:
            return ("GitHub couldn't find the repository. Check the repository name in Settings, and that the token "
                    "was made for that repository.")
        if code == 409:
            return ("The repository is empty. On github.com, add a README to it (Add file, then Create new file), "
                    "then try again.")
        if code in (301, 302, 307, 308):
            return "GitHub tried to send the request somewhere else, which the blog doesn't allow. Check the repository name."
        if code == 422:
            return "GitHub turned the change down. Try again in a minute; if it keeps happening, check the repository."
        return f"GitHub had a problem (code {code}). Try again later."

    def commit(self, files: dict, message: str) -> str:
        """Makes the repository's site files match `files` (path -> bytes) in one commit. Files outside the site's
        own paths are left alone. Returns the new commit's id, or "" if nothing needed changing."""
        repo = self.repo
        try:
            ref = self._call("GET", f"/repos/{repo}/git/ref/heads/main")
            branch = "main"
        except PublishError:
            info = self._call("GET", f"/repos/{repo}")
            branch = str(info.get("default_branch") or "main")
            if not re.match(r"^[A-Za-z0-9._/-]{1,100}$", branch):
                raise PublishError("The repository's main branch has an unusual name. Use a branch called main.")
            ref = self._call("GET", f"/repos/{repo}/git/ref/heads/{branch}")
        head = ref.get("object", {}).get("sha", "")
        commit = self._call("GET", f"/repos/{repo}/git/commits/{head}")
        base_tree = commit.get("tree", {}).get("sha", "")
        tree = self._call("GET", f"/repos/{repo}/git/trees/{base_tree}?recursive=1")
        have = {t["path"]: t.get("sha") for t in tree.get("tree", []) if t.get("type") == "blob"}
        changes = []
        for path, data in sorted(files.items()):
            if have.get(path) == git_sha(data):
                continue
            blob = self._call("POST", f"/repos/{repo}/git/blobs",
                              {"content": base64.b64encode(data).decode(), "encoding": "base64"})
            changes.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        for path in have:
            if path.startswith(OWNED_DIRS) and path not in files:
                changes.append({"path": path, "mode": "100644", "type": "blob", "sha": None})  # gone from the site
        if not changes:
            return ""
        new_tree = self._call("POST", f"/repos/{repo}/git/trees", {"base_tree": base_tree, "tree": changes})
        new = self._call("POST", f"/repos/{repo}/git/commits",
                         {"message": message[:200], "tree": new_tree["sha"], "parents": [head]})
        self._call("PATCH", f"/repos/{repo}/git/refs/heads/{branch}", {"sha": new["sha"], "force": False})
        return new["sha"]
