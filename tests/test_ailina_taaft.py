from datetime import datetime, timezone
from scripts.ailina_taaft import complete_newsletter
from scripts.ailina_editorial import items, page

FEED = """<rss version="2.0"><channel>
<item><title>Новое приложение</title><link>https://example.org/app</link><guid>app-1</guid><pubDate>Sun, 29 Nov 2026 19:00:00 +0000</pubDate><category>taaft-app</category><description>Инструмент для работы.</description></item>
<item><title>Новый гаджет</title><link>https://example.org/device</link><guid>device-1</guid><pubDate>Sun, 29 Nov 2026 19:00:00 +0000</pubDate><category>taaft-device</category><description>Устройство с ИИ.</description></item>
</channel></rss>"""
NOW = datetime(2026,11,30,5,tzinfo=timezone.utc)
RAW = "---\ndate: 2026-11-30\n---\n\n"

def test_full_newsletter_does_not_fabricate_scores_or_duplicate():
    updated = complete_newsletter(RAW, FEED, NOW)
    entries = items(updated)
    assert len(entries) == 2
    assert all(s["rank"] == -1 and s["taaft"] for s in entries)
    assert {s["rubric"] for s in entries} == {"Приложения и инструменты", "Устройства с ИИ"}
    assert complete_newsletter(updated, FEED, NOW) == updated
    assert complete_newsletter(RAW, FEED, NOW, [updated]) == RAW
    key = "2026-11-30-summary-ru.md"
    html = page(key, updated, {key: updated}, lambda _: "/issue.html", lambda _: "")
    assert html.count('class="story ') == 2
    assert "Без оценки ИИ" in html
    assert "AI Devices" in html and "AI Apps" in html

def test_current_arxiv_is_at_most_three_and_taaft_is_exempt():
    stories = []
    for i, score in enumerate([9,8,7,7,6]):
        stories.append(f'<a id="item-a-{i}"></a>\n### [Research {i}](https://arxiv.org/abs/{i}) ⭐️ {score}/10\n\nText.\n\nrss · arXiv — Machine Learning · Nov 30, 03:00\n\n---\n')
    stories.append('<a id="item-t-1"></a>\n### [Newsletter paper](https://arxiv.org/abs/999) ⭐️ 5/10\n\nText.\n\nrss · TAAFT · Nov 30, 03:00\n\n---\n')
    raw = RAW + "\n".join(stories)
    key = "2026-11-30-summary-ru.md"
    html = page(key,raw,{key:raw},lambda _: "/issue.html",lambda _: "")
    assert html.count('class="story ') == 4
    assert "Newsletter paper" in html
    assert "Research 4" not in html
