from scripts.ailina_translate import translate_english, needs_russian
def test_translation_preserves_urls_ids_and_scores():
    raw = '<a id="item-1"></a>\n### [A new model for agents](https://example.com/news) ⭐️ 7/10\n\nA new model is available.\n\nrss · Example · Dec 08, 19:00\n\n---\n'
    result=translate_english(raw,lambda rows:[{"id":"item-1","title":"Новая модель для агентов","summary":"Новая модель доступна."}])
    assert "Новая модель для агентов" in result
    assert "Новая модель доступна." in result
    assert "https://example.com/news" in result and "⭐️ 7/10" in result
    assert translate_english(result,lambda _: (_ for _ in ()).throw(AssertionError("unneeded"))) == result
    assert not needs_russian("Claude Code: новые инструменты")
