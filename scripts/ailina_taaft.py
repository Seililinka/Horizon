"""Keep complete dated Russian editorial paraphrases of TAAFT, independent of ranking."""
from collections import Counter
from datetime import timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import escape, unescape
import re
from urllib.parse import urlsplit, quote, urlunsplit
from xml.etree import ElementTree as ET
from scripts.ailina_postprocess import parse_stories, title_key, normalized_url

RUBRICS = {"taaft-device":"Устройства с ИИ", "taaft-app":"Приложения и инструменты",
           "taaft-free":"Бесплатные инструменты", "taaft-open":"Open source",
           "taaft-prompt":"Промпт дня", "taaft":"Новости"}
APP_RUBRICS = {"Приложения и инструменты","Бесплатные инструменты","Open source"}

def newsletter_date(story):
    match = re.search(r"(?m)^\*\*Выпуск TAAFT:\*\*\s*(\d{4}-\d{2}-\d{2})", story.text)
    return match[1] if match else ""

def source_stamp(story):
    match = re.search(r"(?m)^rss · TAAFT · ([A-Za-z]{3} \d{1,2}, \d{2}:\d{2})", story.text)
    return match[1] if match else ""

def rubric_for(category,title):
    if category == "taaft-app":
        if re.match(r"(?i)^(open source|открытый код)\s*:",title):
            return "Open source"
        if re.match(r"(?i)^(бесплатный инструмент|free tool)\s*:",title):
            return "Бесплатные инструменты"
    return RUBRICS.get(category,"Новости")

def newsletter_image(value):
    """Only shared Beehiiv editorial assets, without recipient or tracking data."""
    try:
        p = urlsplit(unescape(value.strip()))
        if p.scheme != "https" or p.netloc != "media.beehiiv.com":
            return ""
        # Strictly accept public asset paths, not tracking or redirect endpoints.
        # Keep only ordinary image filenames and UUID-shaped asset directories.
        if not re.fullmatch(r"/(?:cdn-cgi/image/[A-Za-z0-9=,_.-]+/)?uploads/asset/file/[0-9a-fA-F-]{36}/[A-Za-z0-9_.%~-]+\.(?:jpe?g|png|webp|gif|avif)", p.path, re.I):
            return ""
        return urlunsplit(("https","media.beehiiv.com",p.path,"",""))
    except (ValueError, AttributeError):
        return ""

def complete_newsletter(raw, feed, now, previous=()):
    rows = []
    for index,item in enumerate(ET.fromstring(feed).findall("./channel/item")):
        try:
            stamp = parsedate_to_datetime(item.findtext("pubDate", ""))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
        if not now-timedelta(hours=40) <= stamp <= now:
            continue
        stamp = stamp.astimezone(timezone.utc)
        title = " ".join(item.findtext("title","").split())
        desc = " ".join(item.findtext("description","").split())
        link = item.findtext("link","").strip()
        p = urlsplit(link)
        if not title or not desc or p.scheme != "https" or not p.hostname or p.username or p.password:
            continue
        guid = item.findtext("guid","").strip() or f"{stamp.isoformat()}:{title}"
        rubric = rubric_for(item.findtext("category","taaft"),title)
        try:
            position = int(item.findtext("position",str(index)))
        except ValueError:
            position = index
        image = newsletter_image(item.findtext("image", ""))
        rows.append((stamp,title,desc,link,guid,rubric,position,image))
    if not rows:
        return raw
    past = [s for body in previous for s in parse_stories(body) if s.taaft]
    existing = [s for s in parse_stories(raw) if s.taaft]
    # An edition is identified by its actual newsletter timestamp, not by the
    # app's URL or title. Different editions may legitimately mention one app.
    prior_days = {newsletter_date(s) for s in past if newsletter_date(s)}
    prior_stamps = {source_stamp(s) for s in past if not newsletter_date(s)}
    current_days = {newsletter_date(s) for s in existing if newsletter_date(s)}
    selected = [row for row in rows if row[0].date().isoformat() in current_days or
                (row[0].date().isoformat() not in prior_days and
                 row[0].strftime("%b %d, %H:%M") not in prior_stamps)]
    if not selected:
        return raw
    url_counts = Counter((row[0],normalized_url(row[3])) for row in selected)
    seen = set()
    seen_guids = set()
    used = set()
    for stamp,title,desc,link,guid,rubric,position,image in sorted(selected,key=lambda row:(-row[0].timestamp(),row[6])):
        day = stamp.date().isoformat()
        anchor = "item-taaft-" + sha256(guid.encode()).hexdigest()[:18]
        product = re.sub(r"(?i)^(open source|бесплатный инструмент|free tool)\s*:\s*","",title)
        identity = (day,title_key(product.split(":",1)[0] if rubric in APP_RUBRICS else product))
        if identity in seen or guid in seen_guids:
            continue
        seen.add(identity)
        seen_guids.add(guid)
        key = normalized_url(link)
        canonical = next((s for s in existing if s.anchor==anchor and newsletter_date(s)),None)
        match = canonical or next((s for s in existing if s.anchor not in used and
            source_stamp(s)==stamp.strftime("%b %d, %H:%M") and
            (title_key(s.title)==title_key(title) or
             bool(key and url_counts[(stamp,key)]==1 and normalized_url(s.url)==key))),None)
        if match:
            used.add(match.anchor)
        score = match.score if match else "без оценки"
        preview = re.search(r'<div class="ailina-preview-data" data-image="[^"]*"></div>',match.text) if match else None
        practical = re.search(r"(?m)^\*\*Практичность:\*\* [\d.]+/10",match.text) if match else None
        preview_html = ('<div class="ailina-preview-data" data-image="' + escape(image, quote=True) + '"></div>') if image else (preview[0] if preview else "")
        label = escape(title).replace("[","&#91;").replace("]","&#93;")
        url = quote(link,safe=":/?&=%#@!$*+,;~-._")
        # Keep source-authored Russian paraphrase, never substitute a generated
        # English title, and do not fabricate an analysis score.
        block = (f'<a id="{anchor}"></a>\n### [{label}]({url}) ⭐️ {score}\n\n'
                 + (preview_html+"\n\n" if preview_html else "")
                 + f'{escape(desc)}\n\nrss · TAAFT · {stamp:%b %d, %H:%M}\n\n'
                 + f'**Рубрика TAAFT:** {rubric}\n\n**Выпуск TAAFT:** {day}\n\n'
                 + f'**Порядок TAAFT:** {position}\n\n'
                 + (practical[0]+"\n\n" if practical else "")
                 + "Редакционный пересказ рассылки.")
        if canonical:
            if canonical.text != block:
                raw = raw.replace(canonical.text,block,1)
        else:
            # Legacy AI analysis stays in the archive; the canonical newsletter
            # is rendered once by the editorial UI.
            raw = raw.rstrip() + "\n\n---\n\n" + block + "\n\n---\n"
    return raw
