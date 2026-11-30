"""Complete the current TAAFT edition from the public, curated RSS snapshot."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import escape
from pathlib import Path
import re
from urllib.parse import urlsplit, quote
from xml.etree import ElementTree as ET
from scripts.ailina_postprocess import parse_stories, title_key, normalized_url

RUBRICS = {"taaft-device":"Устройства с ИИ", "taaft-app":"Приложения и инструменты",
           "taaft-prompt":"Промпт дня", "taaft":"Новости"}

def complete_newsletter(raw, feed, now, previous=()):
    """Keep original AI analysis, add omitted editorial entries without inventing scores."""
    rows = []
    for item in ET.fromstring(feed).findall("./channel/item"):
        try:
            stamp = parsedate_to_datetime(item.findtext("pubDate", ""))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            continue
        if not now-timedelta(hours=40) <= stamp <= now:
            continue
        title = " ".join(item.findtext("title","").split())
        desc = " ".join(item.findtext("description","").split())
        link = item.findtext("link","").strip()
        p = urlsplit(link)
        if not title or not desc or p.scheme != "https" or not p.hostname or p.username or p.password:
            continue
        guid = item.findtext("guid","").strip() or title
        category = item.findtext("category","taaft")
        rows.append((stamp,title,desc,link,guid,RUBRICS.get(category,"Новости")))
    if not rows:
        return raw
    # The newest newsletter belongs to this morning's issue; previous editions
    # already published are not recycled. Multiple newly arrived letters are retained.
    past = [s for body in previous for s in parse_stories(body) if s.taaft]
    existing = [s for s in parse_stories(raw) if s.taaft]
    url_counts = Counter(normalized_url(row[3]) for row in rows)
    seen_guids = set()
    used = set()
    for stamp,title,desc,link,guid,rubric in sorted(rows, key=lambda row:row[0], reverse=True):
        anchor = "item-taaft-" + sha256(guid.encode()).hexdigest()[:18]
        if guid in seen_guids:
            continue
        seen_guids.add(guid)
        key = normalized_url(link)
        def matches(s):
            return s.anchor == anchor or title_key(s.title) == title_key(title) or bool(
                key and url_counts[key] == 1 and normalized_url(s.url) == key)
        match = next((s for s in existing if s.anchor not in used and matches(s)),None)
        if match:
            used.add(match.anchor)
            if "**Рубрика TAAFT:**" not in match.text:
                raw = raw.replace(match.text,match.text + "\n\n**Рубрика TAAFT:** " + rubric,1)
            continue
        if any(matches(s) for s in past):
            continue
        # RSS contains public editorial paraphrases, not original private email.
        # Escape markdown and HTML syntax in titles and source text.
        label = escape(title).replace("[","&#91;").replace("]","&#93;")
        url = quote(link,safe=":/?&=%#@!$*+,;~-._")
        text = escape(desc)
        raw = raw.rstrip() + "\n\n---\n\n" + (
            f'<a id="{anchor}"></a>\n### [{label}]({url}) ⭐️ без оценки\n\n'
            f'{text}\n\nrss · TAAFT · {stamp:%b %d, %H:%M}\n\n'
            f'**Рубрика TAAFT:** {rubric}\n\n'
            'Пересказ рассылки; оценка ИИ не выставлена.\n\n---\n'
        )
        existing = [s for s in parse_stories(raw) if s.taaft]
    return raw
