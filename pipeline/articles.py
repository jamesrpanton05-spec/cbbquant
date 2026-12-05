#!/usr/bin/env python3
"""Owner articles: content/articles/*.md -> data/news/articles.json (shown on QuantWire and at #article-<slug>).

Front matter (between --- lines): title, date (YYYY-MM-DD), author, teams (comma-separated team ids), summary.
Body: plain Markdown subset (## headings, **bold**, *italic*, [links](url), - lists, blank-line paragraphs).
A file whose name starts with "_" or that sets draft: true is not published.
"""
import datetime as dt, glob, html, json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def inline(s):
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*(?!\s)(.+?)\*", r"<em>\1</em>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|#[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
    return s


def md(body):
    out, para, lst = [], [], []
    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>"); para.clear()
        if lst:
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in lst) + "</ul>"); lst.clear()
    for line in body.splitlines():
        l = line.rstrip()
        if not l.strip():
            flush(); continue
        m = re.match(r"^(#{2,3})\s+(.*)", l)
        if m:
            flush(); out.append(f"<h{len(m.group(1))} class=\"font-semibold text-xl mt-2\">{inline(m.group(2))}</h{len(m.group(1))}>"); continue
        if re.match(r"^\s*[-*]\s+", l):
            if para:
                flush()
            lst.append(re.sub(r"^\s*[-*]\s+", "", l)); continue
        if lst:
            flush()
        para.append(l.strip())
    flush()
    return "\n".join(out)


def build():
    items = []
    for f in sorted(glob.glob(os.path.join(ROOT, "content", "articles", "*.md"))):
        name = os.path.basename(f)
        if name.startswith("_") or name.lower() == "readme.md":
            continue
        raw = open(f).read()
        meta, body = {}, raw
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
        if m:
            for line in m.group(1).splitlines():
                if ":" in line:
                    k, v = line.split(":", 1); meta[k.strip().lower()] = v.strip()
            body = m.group(2)
        if meta.get("draft", "").lower() == "true" or not meta.get("title"):
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", os.path.splitext(name)[0].lower()).strip("-")
        date = meta.get("date") or dt.date.today().isoformat()
        items.append({"id": "art-" + slug, "kind": "article", "slug": slug, "title": meta["title"], "author": meta.get("author", "James Panton"),
                      "body": meta.get("summary", ""), "teams": [t.strip() for t in meta.get("teams", "").split(",") if t.strip()],
                      "ts": f"{date}T12:00+00:00", "html": md(body), "score": 80})
    items.sort(key=lambda i: i["ts"], reverse=True)
    os.makedirs(os.path.join(ROOT, "data", "news"), exist_ok=True)
    json.dump({"items": items}, open(os.path.join(ROOT, "data", "news", "articles.json"), "w"), separators=(",", ":"))
    return len(items)


if __name__ == "__main__":
    print("articles:", build())
