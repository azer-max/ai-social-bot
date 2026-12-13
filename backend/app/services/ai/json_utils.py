"""Parse and normalize model JSON output."""

import json
import re
from typing import Any

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class AIResponseParseError(ValueError):
    pass


def parse_json_object(text: str) -> dict[str, Any]:
    """Extract the first JSON object from model text (tolerates code fences and prose)."""

    if not text or not text.strip():
        raise AIResponseParseError("Model returned an empty response")
    cleaned = _FENCE.sub("", text.strip()).strip()
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise AIResponseParseError(f"No JSON object in model response: {text[:200]}") from None
        try:
            value = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise AIResponseParseError(f"Invalid JSON from model: {exc}") from exc
    if isinstance(value, list) and value and isinstance(value[0], dict):
        # Bare arrays: expose the first object's keys and the full list under "items".
        value = {**value[0], "items": value}
    if not isinstance(value, dict):
        raise AIResponseParseError("Model response JSON is not an object")
    return value


def normalize_hashtags(raw: Any, limit: int = 15) -> list[str]:
    if isinstance(raw, str):
        raw = re.split(r"[\s,]+", raw)
    if not isinstance(raw, list):
        return []
    tags: list[str] = []
    seen: set[str] = set()
    for item in raw:
        tag = re.sub(r"\s+", "_", str(item).strip()).strip("_,")
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = f"#{tag}"
        key = tag.lower()
        if key in seen or tag == "#":
            continue
        seen.add(key)
        tags.append(tag)
    return tags[:limit]


ANALYSIS_FIELDS = [
    "theme",
    "subject",
    "style",
    "colors",
    "location",
    "product",
    "audience",
    "content_angle",
    "tone",
    "music_mood",
]


def normalize_analysis(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    aliases = {"target_audience": "audience", "recommended_tone": "tone", "recommended_music_mood": "music_mood", "visual_theme": "theme", "possible_content_angle": "content_angle"}
    for key, value in data.items():
        result[aliases.get(key, key)] = value
    for name in ANALYSIS_FIELDS:
        result.setdefault(name, None)
    if isinstance(result.get("colors"), str):
        result["colors"] = [c.strip() for c in result["colors"].split(",") if c.strip()]
    return result


def normalize_caption(data: dict[str, Any]) -> dict[str, Any]:
    hook = str(data.get("hook") or "").strip()
    caption = str(data.get("caption") or "").strip()
    cta = str(data.get("cta") or "").strip()
    hashtags = normalize_hashtags(data.get("hashtags") or [])
    tiktok = str(data.get("tiktok_caption") or data.get("short_tiktok_caption") or "").strip()
    facebook = str(data.get("facebook_caption") or "").strip()
    if not caption and not hook:
        raise AIResponseParseError("Caption response is missing both 'hook' and 'caption'")
    if not tiktok:
        tiktok = " ".join(part for part in (hook, cta) if part)
    if not facebook:
        facebook = "\n\n".join(part for part in (hook, caption, cta) if part)
    return {
        "hook": hook,
        "caption": caption,
        "cta": cta,
        "hashtags": hashtags,
        "tiktok_caption": tiktok,
        "facebook_caption": facebook,
    }


def render_prompt(template: str, variables: dict[str, Any]) -> str:
    """Replace {{name}} placeholders. Unknown placeholders are left untouched."""

    def _sub(match: re.Match[str]) -> str:
        key = match.group(1).strip()
        if key not in variables:
            return match.group(0)
        value = variables[key]
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)

    return re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", _sub, template)
