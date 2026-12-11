"""Static AiLina editorial UI. All cards originate from published digest data."""
from collections import Counter
from datetime import date
from html import escape, unescape
import re
from urllib.parse import urlsplit
from scripts.ailina_postprocess import parse_stories, TITLE, normalized_url, title_key
from scripts.ailina_taaft import newsletter_date, APP_RUBRICS
from scripts.ailina_previews import MARKER

CATS = ("Модели", "Агенты", "Исследования", "Инструменты", "Бизнес", "Другое")

def esc(value):
    return escape(str(value), quote=True)

def safe_url(value, image=False):
    try:
        value = unescape(value).strip()
        p = urlsplit(value)
        if p.scheme not in (("https",) if image else ("https","http")) or not p.hostname or p.username or p.password:
            return ""
        return value
    except ValueError:
        return ""

def category(story, source):
    tags = re.search(r"(?m)^\*\*Темы\*\*:\s*(.+)", story.text)
    t = (story.title + " " + (tags[1] if tags else "")).casefold()
    if re.search(r"arxiv|исследован|препринт|benchmark|бенчмарк|research|научн", t) or "arxiv" in source.casefold():
        return "Исследования"
    if re.search(r"промпт|prompt|инструмент|tool|гайд|плагин|tutorial|sdk", t):
        return "Инструменты"
    if re.search(r"агент|agent|оркестрац|mcp", t):
        return "Агенты"
    if re.search(r"модел|model|llm|claude|gemini|gpt|deepseek|нейросет", t):
        return "Модели"
    if re.search(r"бизнес|рынок|инвест|компани|регулир|эконом|финанс", t):
        return "Бизнес"
    return "Другое"

def taaft_rubric(s):
    match = re.search(r"(?m)^\*\*Рубрика TAAFT:\*\*\s*(.+)$", s.text)
    if match:
        return match[1].strip()
    if not s.taaft:
        return ""
    t = s.title.casefold()
    if re.search(r"промпт дня|prompt of the day|практический промпт", t):
        return "Промпт дня"
    if re.search(r"гаджет|робот|устройств|клипса|экзоскелет|наушник|диктофон|очки|сенсор|hardware", t):
        return "Устройства с ИИ"
    if category(s,"TAAFT") == "Инструменты":
        return "Приложения и инструменты"
    return "Новости"

def items(raw):
    out = []
    for s in parse_stories(raw):
        meta = re.search(r"(?m)^(rss|telegram|reddit|github|hackernews|hn)\s*·\s*([^·\n]+)", s.text, re.I)
        url = safe_url(s.url)
        source = meta[2].strip() if meta else (urlsplit(url).hostname or "Источник")
        image = re.search(r'<div class="ailina-preview-data" data-image="([^"]*)"></div>', s.text)
        practical = re.search(r"\*\*Практичность:\*\*\s*([\d.]+/10)", s.text)
        tail = TITLE.sub("", s.text, count=1)
        tail = re.sub(r'^<a id="[^"]*"></a>\s*', "", tail)
        tail = MARKER.sub("", tail).strip()
        tail = re.sub(r'<div class="ailina-preview-data" data-image="[^"]*"></div>', "", tail).strip()
        excerpt = next((p.strip() for p in re.split(r"\n\s*\n", tail) if p.strip() and not p.strip().startswith(("*", "<", "rss ·", "telegram ·", "github ·", "hackernews ·", "reddit ·"))), "")
        summary = unescape(re.sub(r"[*\x60]", "", excerpt))
        # The visible excerpt is not additional content. Keep only distinct
        # editorial paragraphs and useful references in the expandable panel.
        detail_parts = []
        seen = {title_key(unescape(excerpt))}
        for paragraph in re.split(r"\n\s*\n", tail):
            paragraph = paragraph.strip()
            if not paragraph or paragraph == excerpt:
                continue
            if re.match(r"(?i)^(?:rss|telegram|reddit|github|hackernews|hn)\s*·", paragraph):
                continue
            if re.match(r"^\*\*(?:Практичность|Рубрика TAAFT|Выпуск TAAFT|Порядок TAAFT|Темы)\b", paragraph):
                continue
            if paragraph == "Редакционный пересказ рассылки.":
                continue
            key = title_key(unescape(paragraph))
            if not key or key in seen:
                continue
            seen.add(key)
            detail_parts.append(paragraph)
        detail_body = "\n\n".join(detail_parts)
        out.append(dict(anchor=s.anchor,title=unescape(s.title),url=url,source=source,score=s.score,
                        rank=float(s.score.split("/")[0]) if s.score.endswith("/10") else -1, practical=practical[1] if practical else "",
                        cat=category(s,source),taaft=s.taaft,
                        rubric=taaft_rubric(s),
                        newsletter_day=newsletter_date(s),
                        order=int(pos[1]) if (pos := re.search(r"(?m)^\*\*Порядок TAAFT:\*\*\s*(\d+)", s.text)) else len(out),
                        image=safe_url(image[1],True) if image else "",
                        summary=summary,body=tail,detail_body=detail_body))
    return out

def doc(title, body):
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#f5f6f8"><title>{esc(title)} · AiLina</title>
<link rel="icon" href="/assets/ailina-favicon.svg"><link rel="stylesheet" href="/assets/css/ailina-editorial.css">
<link rel="alternate" type="application/rss+xml" href="/feed.xml">
<script defer src="/assets/js/ailina-editorial.js"></script></head><body>
<header class="mast"><div class="mast-inner"><a class="brand" href="/ailina/"><span>✳</span> AiLina</a>
<span class="brand-sub">AI Intelligence Radar</span><nav aria-label="Навигация">
<a href="/ailina/">Главная</a><a href="#signals">Сигналы</a><a href="#research">Исследования</a>
<a href="#toolbox">Инструменты</a><a href="#taaft">TAAFT</a><a href="#devices">Устройства</a><a href="#apps">Приложения</a><a href="#archive">Архив</a>
</nav><a class="subscribe" href="https://t.me/newsAILina" rel="noopener noreferrer">Telegram ↗</a></div></header>
<main class="shell">{body}</main><footer class="foot">AiLina · ИИ понятным языком <a href="/feed.xml">RSS</a> <a href="https://github.com/Seililinka/Horizon" rel="noopener noreferrer">О проекте ↗</a></footer></body></html>"""

def story_card(s, render_md, featured=False):
    image = (f'<figure class="cover"><img src="{esc(s["image"])}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"></figure>' if s["image"] else "")
    tags = f'<span class="tag">{esc(s["cat"])}</span>' + ('<span class="tag taaft">TAAFT</span>' if s["taaft"] else "")
    score_label = "Значимость " + s["score"] if s["rank"] >= 0 else "Без оценки ИИ"
    meta = f'<span>{esc(s["source"])}</span><span class="score">{esc(score_label)}</span>'
    if s["practical"]:
        meta += f'<span>Практичность {esc(s["practical"])}</span>'
    href = esc(s["url"])
    source_link = f'<a href="{href}" target="_blank" rel="noopener noreferrer">Первоисточник ↗</a>' if href else ""
    extra = s.get("detail_body", "").strip()
    details = f'<details><summary>Подробнее</summary><div class="detail">{render_md(extra)}</div></details>' if extra else ""
    return f"""<article class="story {'featured' if featured else ''}" id="{esc(s['anchor'])}" data-cat="{esc(s['cat'])}" data-taaft="{int(s['taaft'])}">
{image}<div class="story-content"><div class="tags">{tags}</div>
<h3>{esc(s['title'])}</h3><p class="excerpt">{esc(s['summary'])}</p>
<div class="meta">{meta}</div><div class="actions">{source_link}<button type="button" class="copy">Копировать</button></div>
{details}
</div></article>"""


def app_row(s):
    href = esc(s["url"])
    host = urlsplit(s["url"]).hostname
    link = f'<a href="{href}" target="_blank" rel="noopener noreferrer">{esc(s["title"])} ↗</a>' if href and host != "newsletter.theresanaiforthat.com" else esc(s["title"])
    img = f'<figure class="cover app-icon"><img src="{esc(s["image"])}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"></figure>' if s["image"] else ""
    return f'<li class="story app-row" id="{esc(s["anchor"])}" data-cat="{esc(s["cat"])}" data-taaft="1">{img}<div class="app-text"><h3>{link}</h3><p class="excerpt">{esc(s["summary"])}</p></div></li>'

def newsletter(stories, render_md):
    if not stories:
        return ""
    editions = {}
    for s in stories:
        editions.setdefault(s["newsletter_day"] or "Архивный выпуск", []).append(s)
    result = []
    for i,(day, entries) in enumerate(sorted(editions.items(),reverse=True)):
        entries.sort(key=lambda s:s["order"])
        day_label = date.fromisoformat(day).strftime("%d.%m.%Y") if re.fullmatch(r"\d{4}-\d{2}-\d{2}",day) else day
        suffix = "" if i==0 else f"-{i}"
        blocks = []
        for ident,label,rubric in (("news","Новости","Новости"),("devices","Устройства с ИИ","Устройства с ИИ")):
            chosen = [s for s in entries if s["rubric"]==rubric]
            if chosen:
                blocks.append(f'<div id="{ident}{suffix}" class="newsletter-rubric"><h3 class="rubric-title">{label} <small>{len(chosen)}</small></h3><div class="cards">{"".join(story_card(s,render_md) for s in chosen)}</div></div>')
        apps = [s for s in entries if s["rubric"] in APP_RUBRICS]
        if apps:
            lists = []
            for rubric,label in (("Приложения и инструменты","Рекомендуемые приложения"),("Бесплатные инструменты","Бесплатные инструменты"),("Open source","Открытый код")):
                chosen = [s for s in apps if s["rubric"]==rubric]
                if chosen:
                    lists.append(f'<h4>{label}</h4><ul class="app-list">{"".join(app_row(s) for s in chosen)}</ul>')
            blocks.append(f'<div id="apps{suffix}" class="newsletter-rubric app-block"><h3 class="rubric-title">Подборка приложений <small>{len(apps)}</small></h3>{"".join(lists)}</div>')
        prompts = [s for s in entries if s["rubric"]=="Промпт дня"]
        if prompts:
            blocks.append(f'<div id="prompts{suffix}" class="newsletter-rubric"><h3 class="rubric-title">Промпт дня</h3><div class="cards">{"".join(story_card(s,render_md) for s in prompts)}</div></div>')
        other = [s for s in entries if s["rubric"] not in APP_RUBRICS|{"Новости","Устройства с ИИ","Промпт дня"}]
        if other:
            blocks.append('<div class="newsletter-rubric"><h3 class="rubric-title">Другие материалы</h3><div class="cards">'+''.join(story_card(s,render_md) for s in other)+'</div></div>')
        result.append(f'<div class="newsletter-edition"><div class="edition-head"><h3>{esc(day_label)}</h3><span>{len(entries)} материалов</span></div>{"".join(blocks)}</div>')
    return '<section id="taaft" class="editorial-section newsletter"><div class="section-head"><div><h2>TAAFT · Главное из рассылки</h2><p>Все редакционные позиции на русском, по датам и рубрикам.</p></div></div>'+''.join(result)+'</section>'


def page(name, raw, posts, issue_url, render_md):
    stories = items(raw)
    canonical = [s for s in stories if s["taaft"] and s["newsletter_day"]]
    if canonical:
        # The canonical RSS edition is the source of truth. Original generated
        # analyses remain intact in archive.json, but not duplicated on screen.
        stories = [s for s in stories if not s["taaft"] or s["newsletter_day"]]
    taaft = [s for s in stories if s["taaft"]]
    taaft_urls = {normalized_url(s["url"]) for s in taaft if normalized_url(s["url"])}
    taaft_titles = {title_key(s["title"]) for s in taaft}
    stories = [s for s in stories if s["taaft"] or
               (normalized_url(s["url"]) not in taaft_urls and title_key(s["title"]) not in taaft_titles)]
    latest = max((key for key in posts if "-summary-" in key), default=name)
    omitted = 0
    if name == latest:
        direct_arxiv = [s for s in stories if not s["taaft"] and s["source"].casefold().startswith("arxiv")]
        selected_arxiv = sorted((s for s in direct_arxiv if s["rank"] >= 7), key=lambda s:s["rank"], reverse=True)[:3]
        allowed = {s["anchor"] for s in selected_arxiv}
        omitted = len(direct_arxiv) - len(selected_arxiv)
        stories = [s for s in stories if s not in direct_arxiv or s["anchor"] in allowed]
    ranked = sorted(stories,key=lambda s:(s["rank"],float(s["practical"].split("/")[0]) if s["practical"] else 0),reverse=True)
    top = [s for s in ranked if not s["taaft"]][:5]
    top_ids = {s["anchor"] for s in top}
    rest = [s for s in stories if s["anchor"] not in top_ids and not s["taaft"]]
    # Every story is rendered exactly once. Sections are editorial tags, not inferred trends.
    sections = [
        ("research","Must Read","Исследования и научные материалы",lambda s:s["cat"]=="Исследования"),
        ("toolbox","AI Toolbox","Инструменты и практические материалы",lambda s:s["cat"]=="Инструменты"),
        ("feed","AI Signals","Другие события и публикации выпуска",lambda s:True),
    ]
    groups = []
    for ident,title,sub,predicate in sections:
        chosen = [s for s in rest if predicate(s)]
        chosen_ids = {s["anchor"] for s in chosen}
        rest = [s for s in rest if s["anchor"] not in chosen_ids]
        cards = "".join(story_card(s,render_md) for s in chosen)
        groups.append(f'<section id="{ident}" class="editorial-section"><div class="section-head"><div><h2>{title}</h2><p>{sub}</p></div><span class="count">{len(chosen)}</span></div><div class="cards">{cards}</div></section>' if chosen else f'<section id="{ident}" class="editorial-section empty-section"><h2>{title}</h2><p>В этой рубрике нет дополнительных материалов.</p></section>')
    if omitted:
        groups.append(f'<p class="editorial-note">В текущей подборке arXiv показаны только три лучших исследования с оценкой от 7/10. Скрыто менее значимых материалов: {omitted}. Исходный архив сохранён.</p>')
    source_counts = Counter(s["source"] for s in stories)
    cat_counts = Counter(s["cat"] for s in stories)
    date_label = date.fromisoformat(name[:10]).strftime("%d.%m.%Y")
    edition = "Вечерний выпуск" if "-evening-" in name else "Ежедневный выпуск"
    archives = []
    for key in sorted(posts,key=lambda k:(k[:10],"-evening-" not in k),reverse=True):
        label = "Вечерний" if "-evening-" in key else "Утренний"
        archives.append(f'<a class="archive-link" href="{esc(issue_url(key))}" {"aria-current=true" if key==name else ""}><span>{date.fromisoformat(key[:10]).strftime("%d.%m.%Y")}</span><small>{label}</small><span>↗</span></a>')
    breakdown = "".join(f'<div class="mix-row"><div><span>{esc(k)}</span><b>{v}</b></div><meter min="0" max="{max(1,len(stories))}" value="{v}">{v}</meter></div>' for k,v in source_counts.most_common())
    filters = "".join(f'<button type="button" data-filter="{esc(c)}">{esc(c)} <small>{cat_counts[c]}</small></button>' for c in CATS if cat_counts[c])
    top_html = "".join(story_card(s,render_md,i==0) for i,s in enumerate(top))
    taaft_count = sum(s["taaft"] for s in stories)
    high = sum(s["rank"]>=7 for s in stories)
    body = f"""<div class="issue-kicker"><span>AI INTELLIGENCE / ЕЖЕДНЕВНАЯ РЕДАКЦИЯ</span><time datetime="{name[:10]}">{date_label} · {edition}</time></div>
<div class="stats"><div><small>Материалов в выпуске</small><b>{len(stories)}</b></div><div><small>Значимость от 7/10</small><b>{high}</b></div><div><small>Из TAAFT</small><b>{taaft_count}</b></div><div><small>Источников в выпуске</small><b>{len(source_counts)}</b></div></div>
<div class="layout"><div class="primary"><div class="heading"><h1>Ежедневный ИИ-радар</h1><p>Модели, исследования, продукты и практика — по материалам выпуска за {date_label}.</p></div>
<div class="filterbar"><label for="search">Поиск по выпуску</label><input id="search" type="search" placeholder="Тема, заголовок, источник…"><div class="filters"><button type="button" data-filter="all" aria-pressed="true">Все</button>{filters}<button type="button" data-filter="taaft">TAAFT</button></div><p id="result-count" role="status"></p></div>
{newsletter(taaft,render_md)}<section id="signals" class="editorial-section"><div class="section-head"><div><h2>Главные сигналы ИИ</h2><p>Лучшие материалы других источников</p></div></div><div class="top-grid">{top_html}</div></section>{''.join(groups)}</div>
<aside><section class="sidebox"><h2>Микс источников</h2><p>Количество отобранных материалов по источникам.</p>{breakdown}</section>
<section class="sidebox"><h2>О выпуске</h2><p>Оценки значимости и практичности формируются при анализе новостей. Рубрики интерфейса определяются по заголовкам и темам.</p><p>Сбор начинается в 08:00 МСК. Публикация — после обработки.</p><p>Изображения — из метаданных источников, если они доступны.</p></section>
<section id="archive" class="sidebox"><h2>Архив</h2>{''.join(archives)}</section></aside></div>"""
    if not stories:
        body = f'<h1>Выпуск {date_label}</h1><div class="legacy">{render_md(raw)}</div><section id="archive" class="sidebox"><h2>Архив</h2>{"".join(archives)}</section>'
    return doc(f"{edition} · {date_label}",body)
