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
    assert "Устройства с ИИ" in html and "Подборка приложений" in html
    assert html.count('class="app-list"') == 1
    assert "29.11.2026" in html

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


def test_full_current_edition_wins_over_legacy_analysis_and_other_sources():
    legacy = RAW + '<a id="item-legacy"></a>\n### [Duplicate English headline](https://example.org/app) ⭐️ 6/10\n\nOld AI text.\n\nrss · TAAFT · Nov 29, 19:00\n\n---\n'
    legacy += '<a id="item-other"></a>\n### [Same app](https://example.org/app) ⭐️ 8/10\n\nAnother source.\n\nrss · Blog · Nov 29, 19:00\n\n---\n'
    updated = complete_newsletter(legacy, FEED, NOW)
    key = "2026-11-30-summary-ru.md"
    html = page(key,updated,{key:updated},lambda _:"/issue.html",lambda _:"")
    assert "Duplicate English headline" not in html
    assert "Same app" not in html
    assert "Новое приложение" in html
    assert html.count('class="story app-row"') == 1
    assert "Duplicate English headline" in updated
    assert complete_newsletter(updated,FEED,NOW)==updated

def test_same_app_in_new_edition_is_not_lost():
    older = complete_newsletter(RAW,FEED,NOW)
    new_feed = FEED.replace("Sun, 29 Nov 2026","Mon, 30 Nov 2026").replace("app-1","app-2").replace("device-1","device-2")
    tomorrow = datetime(2026,12,1,5,tzinfo=timezone.utc)
    updated = complete_newsletter(RAW,new_feed,tomorrow,[older])
    assert len(items(updated)) == 2
    assert all(s["newsletter_day"]=="2026-11-30" for s in items(updated))


def test_newsletter_image_removes_tracking_and_preserves_mapping():
    from scripts.ailina_taaft import newsletter_image
    from scripts.ailina_editorial import items
    asset = "https://media.beehiiv.com/uploads/asset/file/f48a953c-74a6-423d-ac22-8f73a7e1f44e/example.jpg"
    assert newsletter_image(asset + "?t=tracking#private") == asset
    assert not newsletter_image("https://link.mail.beehiiv.com/ss/o/secret")
    assert not newsletter_image("https://media.beehiiv.com.example.org/uploads/asset/file/f48a953c-74a6-423d-ac22-8f73a7e1f44e/example.jpg")
    assert not newsletter_image("https://media.beehiiv.com/redirect?to=private")
    feed = FEED.replace("<category>taaft-device</category>", "<category>taaft-device</category><image>" + asset + "?t=tracking</image>")
    result = complete_newsletter(RAW, feed, NOW)
    assert asset in result
    assert "?t=tracking" not in result
    assert [s["image"] for s in items(result) if s["rubric"] == "Устройства с ИИ"] == [asset]
    assert complete_newsletter(result, feed, NOW) == result
