import re
from scripts.ailina_editorial import page, items

RAW = """---
date: 2026-11-30
---

<a id="item-ailina-1"></a>
### [Новый инструмент](https://example.com/a) ⭐️ 8.0/10

<div class="ailina-preview-data" data-image="https://example.com/a.png?x=1&amp;y=2"></div>

Описание инструмента.

rss · TAAFT · Nov 30, 08:00

**Практичность:** 9/10

**Темы**: #инструменты

---

<a id="item-ailina-2"></a>
### [Исследование LLM](https://example.org/b) ⭐️ 6.0/10

Описание исследования.

rss · arXiv · Nov 30, 08:00

**Практичность:** 5/10
"""

def test_real_data_and_direct_image():
    entries = items(RAW)
    assert len(entries) == 2
    assert entries[0]["image"] == "https://example.com/a.png?x=1&y=2"
    assert entries[0]["practical"] == "9/10"
    assert entries[0]["summary"] == "Описание инструмента."
    assert entries[0]["taaft"] is True
    name = "2026-11-30-summary-ru.md"
    html = page(name, RAW, {name: RAW}, lambda n: "/issue.html", lambda s: "")
    assert html.count('class="story ') == 2
    assert html.count('id="item-ailina-1"') == 1
    assert 'src="https://example.com/a.png?x=1&amp;y=2"' in html
    assert 'data-cat="Инструменты"' in html
    assert 'data-cat="Исследования"' in html
    assert 'href="/issue.html"' in html
