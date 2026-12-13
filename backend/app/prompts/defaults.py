"""Seed prompts. Inserted into `ai_prompts` once; the dashboard is the source of truth after that.

Placeholders use {{name}} syntax and are filled by render_prompt().
"""

from app.models.enums import PromptType

DEFAULT_PROMPTS: list[dict[str, str]] = [
    {
        "type": PromptType.IMAGE_ANALYSIS,
        "name": "Image batch analysis",
        "prompt": """You are a senior social-media creative director.
You receive {{image_count}} photos that will become one short vertical video for TikTok and Facebook Reels.

Analyze the batch as a whole and return ONLY a JSON object with these keys:
- "theme": overall visual theme (short phrase)
- "subject": main subject
- "style": photographic / aesthetic style
- "colors": array of 3-5 dominant colors
- "location": likely location or setting (null if unknown)
- "product": product shown, if any (null if none)
- "audience": target audience
- "content_angle": the most engaging content angle for a short video
- "tone": recommended tone of voice
- "music_mood": one of [Luxury, Travel, Energetic, Cinematic, Chill, Fashion, Business, Arabic, Trending, Dramatic]
- "summary": one sentence describing the content

Be specific and grounded in what is actually visible.""",
    },
    {
        "type": PromptType.CAPTION,
        "name": "Full caption package",
        "prompt": """You write viral short-form social copy.

Language: {{language}}
- "Arabic Egyptian" = natural Egyptian colloquial Arabic (عامية مصرية).
- "Modern Arabic" = clear Modern Standard Arabic (فصحى مبسطة).
- "English" = English only.
- "Mixed Arabic/English" = Egyptian Arabic with natural English words, the way young Egyptians post.

Visual analysis of the video content:
{{analysis}}

The video contains {{image_count}} images.

Return ONLY a JSON object:
{
  "hook": "a scroll-stopping first line (max 12 words)",
  "caption": "2-4 short engaging sentences",
  "cta": "a clear call to action",
  "hashtags": ["8-12 relevant hashtags mixing broad (#fyp, #اكسبلور) and niche tags"],
  "tiktok_caption": "short TikTok caption under 150 characters including 1-2 emojis",
  "facebook_caption": "Facebook caption: hook + caption + cta, 2-3 short paragraphs"
}
Do not invent facts that are not supported by the analysis.""",
    },
    {
        "type": PromptType.HOOK,
        "name": "Hook only",
        "prompt": """Write a new scroll-stopping hook for a short vertical video.
Language: {{language}}
Visual analysis: {{analysis}}
Current caption: {{caption}}
Make it different from the current hook: {{current_hook}}
Return ONLY JSON: {"hook": "..."}""",
    },
    {
        "type": PromptType.HASHTAGS,
        "name": "Hashtags only",
        "prompt": """Generate 8-12 hashtags for a TikTok / Facebook Reel.
Language preference: {{language}}
Visual analysis: {{analysis}}
Caption: {{caption}}
Mix high-reach tags (#fyp, #اكسبلور, #viral) with niche tags for this content.
Return ONLY JSON: {"hashtags": ["#tag1", "#tag2"]}""",
    },
    {
        "type": PromptType.MUSIC_SELECTION,
        "name": "Music recommendation",
        "prompt": """Pick the best background music for a short vertical video.
Visual analysis: {{analysis}}
Available tracks (JSON array with id, title, mood, genre, tags):
{{tracks}}

Return ONLY JSON: {"track_id": "<id from the list or null>", "mood": "<one mood>", "reason": "<short reason>"}""",
    },
    {
        "type": PromptType.CONTENT_STRATEGY,
        "name": "Content strategy",
        "prompt": """Given this visual analysis: {{analysis}}
Suggest a content strategy for TikTok and Facebook Reels in {{language}}.
Return ONLY JSON: {"angle": "...", "posting_tips": ["..."], "best_time": "...", "series_ideas": ["..."]}""",
    },
    {
        "type": PromptType.IMAGE_ENHANCEMENT,
        "name": "Photo enhancement",
        "prompt": """Enhance this photo for a premium social-media video.
Improve lighting, color balance, clarity and sharpness. Make colors vivid but natural.
Keep the exact same composition, people, faces, objects, text and location.
Do not add or remove any objects. Do not add text or watermarks.
Context: {{analysis}}""",
    },
    {
        "type": PromptType.IMAGE_DETAILS,
        "name": "Per-image editing details",
        "prompt": """You prepare photo-editing instructions for a clothing catalog.
You receive {{image_count}} photos in order: the first photo is number 1.
For EACH photo describe exactly what an image editor must keep and what it must remove.

Return ONLY JSON:
{"images": [{"index": 1, "subject": "model", "scene": "...", "keep": "...", "remove": "..."}]}

Rules:
- subject: "model" if a person wears the clothes, otherwise "clothing".
- scene: one short sentence about pose / layout (e.g. "man standing facing camera, hands clasped at waist").
- keep: every garment with its exact color, fabric, fit and wash, and any text or graphic printed ON the clothes, quoted exactly (e.g. rust-colored sweatshirt with distressed "RENEW your mind starkman" print, light blue jeans). For a person also say: same face, hair and pose.
- remove: every logo, watermark, brand name, sticker, caption or text that is NOT printed on the clothes, with its position (e.g. "CRAVT Menswear logo in the top-left corner"), plus clutter such as feet, floor tiles, bags, hangers or price tags. Write "nothing" if there is none.
- Write in English. Return one entry per photo, in order.""",
    },
]
