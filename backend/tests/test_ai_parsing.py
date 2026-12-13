import pytest

from app.services.ai.json_utils import (
    AIResponseParseError,
    normalize_analysis,
    normalize_caption,
    normalize_hashtags,
    parse_json_object,
    render_prompt,
)


class TestParseJsonObject:
    def test_plain_json(self):
        assert parse_json_object('{"theme": "beach"}') == {"theme": "beach"}

    def test_code_fence(self):
        text = '```json\n{"theme": "luxury", "colors": ["gold"]}\n```'
        assert parse_json_object(text) == {"theme": "luxury", "colors": ["gold"]}

    def test_surrounding_prose(self):
        text = 'Here is the analysis:\n{"tone": "warm"}\nHope this helps!'
        assert parse_json_object(text) == {"tone": "warm"}

    def test_list_with_object_uses_first_item_and_keeps_all(self):
        parsed = parse_json_object('[{"hook": "Wow"}, {"hook": "Two"}]')
        assert parsed["hook"] == "Wow"
        assert [item["hook"] for item in parsed["items"]] == ["Wow", "Two"]

    def test_arabic_text_survives(self):
        assert parse_json_object('{"hook": "شوف الجمال ده"}')["hook"] == "شوف الجمال ده"

    @pytest.mark.parametrize("text", ["", "   ", "no json here", "{broken: json", "[1, 2, 3]"])
    def test_invalid_responses_raise(self, text):
        with pytest.raises(AIResponseParseError):
            parse_json_object(text)


def test_normalize_analysis_maps_aliases_and_fills_missing_fields():
    result = normalize_analysis(
        {"visual_theme": "desert", "target_audience": "travellers", "recommended_music_mood": "Travel", "colors": "sand, gold ,  blue"}
    )
    assert result["theme"] == "desert"
    assert result["audience"] == "travellers"
    assert result["music_mood"] == "Travel"
    assert result["colors"] == ["sand", "gold", "blue"]
    assert result["product"] is None
    assert result["location"] is None


class TestHashtags:
    def test_adds_hash_dedupes_case_insensitively_and_joins_words(self):
        assert normalize_hashtags(["travel", "#Travel", "dubai life", "#Luxury", ""]) == ["#travel", "#dubai_life", "#Luxury"]

    def test_string_input(self):
        assert normalize_hashtags("#a, b  #c") == ["#a", "#b", "#c"]

    def test_limit_and_bad_input(self):
        assert len(normalize_hashtags([f"tag{i}" for i in range(40)], limit=15)) == 15
        assert normalize_hashtags(None) == []
        assert normalize_hashtags(["#", "  "]) == []

    def test_arabic_hashtags(self):
        assert normalize_hashtags(["مصر", "سفر"]) == ["#مصر", "#سفر"]


class TestCaption:
    def test_full_response(self):
        data = {
            "hook": "Stop scrolling!",
            "caption": "Sunset in Dahab.",
            "cta": "Book now",
            "hashtags": ["dahab", "egypt"],
            "tiktok_caption": "Dahab vibes",
            "facebook_caption": "Long FB post",
        }
        result = normalize_caption(data)
        assert result["hashtags"] == ["#dahab", "#egypt"]
        assert result["tiktok_caption"] == "Dahab vibes"
        assert result["facebook_caption"] == "Long FB post"

    def test_platform_captions_fall_back_to_parts(self):
        result = normalize_caption({"hook": "Hook", "caption": "Body", "cta": "CTA"})
        assert result["tiktok_caption"] == "Hook CTA"
        assert result["facebook_caption"] == "Hook\n\nBody\n\nCTA"
        assert result["hashtags"] == []

    def test_short_tiktok_alias(self):
        assert normalize_caption({"hook": "H", "short_tiktok_caption": "short"})["tiktok_caption"] == "short"

    def test_missing_hook_and_caption_raises(self):
        with pytest.raises(AIResponseParseError):
            normalize_caption({"cta": "Buy", "hashtags": ["x"]})


def test_render_prompt():
    template = "Theme: {{ theme }} | Tags: {{tags}} | Keep: {{unknown}}"
    rendered = render_prompt(template, {"theme": "beach", "tags": ["a", "b"]})
    assert rendered == 'Theme: beach | Tags: ["a", "b"] | Keep: {{unknown}}'
