"""Build the existing AiLina reader on Vercel, independently of GitHub Actions.

The public archive is carried forward from the last successful production
deployment. Without a DeepSeek key, the initial deployment migrates the old
archive only. Failed collection or archive retrieval never publishes a partial
replacement of the last good site.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit
from urllib.request import urlopen, Request

import bleach
import markdown

from scripts.ailina_postprocess import rewrite_digest
from scripts.ailina_previews import add_previews
from scripts.ailina_editorial import page as editorial_page
from scripts.ailina_taaft import complete_newsletter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public"
POST = re.compile(r"(\d{4}-\d{2}-\d{2})-(summary|evening)-ru\.md")
MOSCOW = timezone(timedelta(hours=3))
MAX_ARCHIVE = 60 * 1024 * 1024


def command(*args):
    return subprocess.check_output(args, cwd=ROOT, text=True)


def historical_posts():
    """Bootstrap from the versioned public archive, without a second Git clone."""
    seed = json.loads((ROOT / "data/ailina-archive-seed.json").read_text(encoding="utf-8"))
    posts = seed.get("posts", {})
    if seed.get("version") != 1 or not posts or any(
        not POST.fullmatch(k) or not isinstance(v, str) or not v.startswith("---\n")
        for k, v in posts.items()
    ):
        raise RuntimeError("Invalid AiLina archive seed")
    print(f"Loaded {len(posts)} original public issues from the repository snapshot")
    return posts


def previous_archive():
    base = os.environ.get("AILINA_ARCHIVE_URL", "").strip().rstrip("/")
    # Preview reads the public production archive, never production credentials.
    if not base and os.environ.get("VERCEL_ENV") == "preview":
        base = "https://horizon-phi-blond.vercel.app"
    if not base:
        if os.environ.get("DEEPSEEK_API_KEY") and os.environ.get("VERCEL_ENV") == "production":
            raise RuntimeError("Configure AILINA_ARCHIVE_URL with the first successful public Vercel site before enabling collection.")
        return {}
    parsed = urlsplit(base)
    if (parsed.scheme != "https" or not parsed.hostname or
        not parsed.hostname.endswith(".vercel.app") or parsed.path or
        parsed.query or parsed.fragment or parsed.username or parsed.password):
        raise ValueError("AILINA_ARCHIVE_URL must be the public Vercel production origin")
    request = Request(base + "/archive.json", headers={"User-Agent": "AiLinaArchive/1.0"})
    with urlopen(request, timeout=30) as response:
        if urlsplit(response.geturl()).hostname != parsed.hostname:
            raise RuntimeError("Archive redirect is not allowed")
        data = response.read(MAX_ARCHIVE + 1)
    if len(data) > MAX_ARCHIVE:
        raise RuntimeError("Archive exceeds safe size limit")
    archive = json.loads(data)
    if not isinstance(archive, dict) or archive.get("version") != 1 or not isinstance(archive.get("posts"), dict):
        raise ValueError("Invalid public archive manifest")
    posts = archive["posts"]
    if not posts or any(not POST.fullmatch(k) or not isinstance(v, str) or not v.startswith("---\n") for k,v in posts.items()):
        raise ValueError("Invalid archived issue")
    return posts


def collect(posts, now):
    today = now.strftime("%Y-%m-%d")
    filename = f"{today}-summary-ru.md"
    marker = (ROOT / "data/ailina-refresh-request.txt").read_text(encoding="utf-8")
    if os.environ.get("VERCEL_ENV") != "production" or not os.environ.get("DEEPSEEK_API_KEY"):
        print("Archive-only build: production collection is not enabled.")
        return
    if filename in posts:
        print("Today's issue already exists: skip DeepSeek.")
        return
    if today not in marker:
        print("Awaiting today's TAAFT refresh marker.")
        return
    # Horizon uses UTC for filenames; during the 08:00 Moscow collection
    # UTC and Moscow have the same calendar date.
    if datetime.now(timezone.utc).strftime("%Y-%m-%d") != today:
        raise RuntimeError("Daily collector is outside the supported morning window")
    subprocess.run(["uv", "run", "--no-sync", "horizon", "--config",
                    "data/config.ailina.json", "--hours", "24"],
                   cwd=ROOT, check=True, timeout=1200)
    generated = ROOT / "docs/_posts" / filename
    if not generated.is_file():
        raise RuntimeError("Collector did not generate the expected daily post")
    current = generated.read_text(encoding="utf-8")
    recent = [v for k,v in posts.items() if (now.date() - timedelta(days=3)).isoformat() <= k[:10] < today]
    revised, kept, removed = rewrite_digest(current, recent)
    if kept == 0 and removed == 0:
        raise RuntimeError("No parseable stories: keep the previous release")
    posts[filename] = revised
    print(f"Daily issue: {kept} new, {removed} repeated")


def issue_url(name):
    match = POST.fullmatch(name)
    day, part = match.groups()
    return "/" + day.replace("-", "/") + f"/{part}-ru.html"


def render_markdown(raw):
    front = re.match(r"\A---\n.*?\n---\n", raw, flags=re.S)
    body = raw[front.end():] if front else raw
    html = markdown.markdown(body, extensions=["tables", "fenced_code", "sane_lists"])
    return bleach.clean(html, tags={
        "h1","h2","h3","h4","h5","h6","p","br","hr","blockquote","ol","ul","li",
        "a","strong","b","em","i","code","pre","div","span","table","thead","tbody","tr",
        "td","th","details","summary","s","del","img",
    }, attributes={"a":["href","title","id","rel"],"div":["class","data-image"],
                   "span":["class"],"code":["class"],"img":["src","alt","title","loading"],
                   "ol":["start"],"h2":["id"],"h3":["id"]},
        protocols=["http","https","mailto"], strip=True)


def layout(title, content, issue=False):
    template = (ROOT / "docs/_layouts/ailina.html").read_text(encoding="utf-8")
    template = template.replace("{{ page.title | default: 'ИИ-радар' | escape }}", escape(title))
    template = template.replace("{% if page.date %}is-issue{% else %}is-archive{% endif %}", "is-issue" if issue else "is-archive")
    template = re.sub(r"\{\{\s*'([^']+)'\s*\|\s*relative_url\s*\}\}", lambda m:m[1], template)
    # Preserve the existing design, rather than exposing the Jekyll template.
    if "{{ content }}" not in template:
        raise ValueError("AiLina layout changed")
    return template.replace("{{ content }}", content)


def render(posts):
    OUT.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "docs/assets", OUT / "assets", dirs_exist_ok=True)
    latest = max((name for name in posts if "-summary-" in name), default=max(posts))
    # Complete only the current issue from the curated public TAAFT feed.
    now = datetime.now(MOSCOW)
    if latest[:10] == now.date().isoformat():
        previous = [body for name, body in posts.items() if name[:10] < latest[:10]]
        posts[latest] = complete_newsletter(posts[latest], (ROOT / "data/taaft-feed.xml").read_text(encoding="utf-8"), now, previous)
    # Refresh links in already-published issues without regenerating content.
    from hashlib import sha256
    from urllib.parse import quote
    from xml.etree import ElementTree as ET
    from scripts.ailina_postprocess import parse_stories, TITLE, title_key
    feed = ET.parse(ROOT / "data/taaft-feed.xml")
    links = {}
    by_title = {}
    for item in feed.findall("./channel/item"):
        guid = item.findtext("guid", "").strip()
        url = item.findtext("link", "").strip()
        title = item.findtext("title", "").strip()
        p = urlsplit(url)
        if p.scheme != "https" or not p.hostname or p.username or p.password or p.hostname in {"newsletter.theresanaiforthat.com", "link.mail.beehiiv.com"}:
            continue
        if guid:
            links["item-taaft-" + sha256(guid.encode()).hexdigest()[:18]] = url
        if title:
            by_title.setdefault(title_key(title), set()).add(url)
    for name, body in posts.items():
        for story in parse_stories(body):
            if not story.taaft:
                continue
            url = links.get(story.anchor)
            if not url:
                candidates = by_title.get(title_key(story.title), set())
                if len(candidates) == 1 and urlsplit(story.url).hostname == "newsletter.theresanaiforthat.com":
                    url = next(iter(candidates))
            if url and url != story.url:
                heading = TITLE.search(story.text)
                if heading:
                    new = story.text[:heading.start("url")] + quote(url, safe=":/?&=%#@!$*+,;~-._") + story.text[heading.end("url"):]
                    body = body.replace(story.text, new, 1)
        posts[name] = body
    # Translate English fallback titles/summaries only in the current issue.
    if latest[:10] == now.date().isoformat() and os.environ.get("VERCEL_ENV") == "production" and os.environ.get("DEEPSEEK_API_KEY"):
        from scripts.ailina_translate import translate_english, deepseek_translator
        config = json.loads((ROOT / "data/config.ailina.json").read_text(encoding="utf-8"))
        posts[latest] = translate_english(posts[latest], deepseek_translator(os.environ["DEEPSEEK_API_KEY"].strip(), config["ai"]["model"]))
    # Preserve all existing source images and attempt missing publisher metadata.
    from scripts.ailina_postprocess import parse_stories
    posts[latest], count, found = add_previews(posts[latest], limit=len(parse_stories(posts[latest])))
    print(f"Publisher previews: {found}/{count} in the latest daily issue")
    for name in posts:
        dest = OUT / issue_url(name).lstrip("/")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(editorial_page(name, posts[name], posts, issue_url, render_markdown), encoding="utf-8")
    home = editorial_page(latest, posts[latest], posts, issue_url, render_markdown)
    (OUT / "ailina").mkdir(exist_ok=True)
    (OUT / "ailina/index.html").write_text(home, encoding="utf-8")
    (OUT / "index.html").write_text(home, encoding="utf-8")
    # Only already-public editorial markdown is persisted here, not raw Gmail,
    # provider secrets, storage databases, logs or the application source.
    (OUT / "archive.json").write_text(json.dumps({"version":1,"posts":posts},ensure_ascii=False),encoding="utf-8")
    # Keep the existing feed link usable with a standards-compliant public feed.
    from xml.etree import ElementTree as ET
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss,"channel")
    base = os.environ.get("AILINA_ARCHIVE_URL") or ("https://" + os.environ.get("VERCEL_PROJECT_PRODUCTION_URL",""))
    if not base.startswith("https://") or base == "https://":
        base = "https://seililinka.github.io/Horizon"
    ET.SubElement(channel,"title").text = "AiLina — ИИ-радар"
    ET.SubElement(channel,"link").text = base + "/ailina/"
    ET.SubElement(channel,"description").text = "Ежедневные новости ИИ"
    for name in sorted(posts, reverse=True)[:30]:
        item=ET.SubElement(channel,"item")
        ET.SubElement(item,"title").text=f"AiLina — {name[:10]}"
        ET.SubElement(item,"link").text=base+issue_url(name)
        ET.SubElement(item,"guid").text=base+issue_url(name)
    ET.ElementTree(rss).write(OUT/"feed.xml",encoding="utf-8",xml_declaration=True)
    print(f"Rendered {len(posts)} public archived issues")


def main():
    posts = historical_posts()
    posts.update(previous_archive())
    if not posts:
        raise RuntimeError("Original archive is unavailable")
    collect(posts, datetime.now(MOSCOW))
    render(posts)


if __name__ == "__main__":
    main()
