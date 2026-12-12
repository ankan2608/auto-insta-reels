"""AI scriptwriter using the official google-genai SDK (Interactions API)."""

from __future__ import annotations

import re
from typing import Any, Literal

from google import genai
from pydantic import BaseModel, Field

from .research import TopicCandidate


class ScenePlan(BaseModel):
    """Single visual beat aligned directly to a spoken segment."""

    spoken_segment: str = Field(
        description="One concise conversational sentence (12-22 words) spoken during this scene."
    )
    stock_query: str = Field(
        description="2-4 simple English search words for Pexels vertical B-roll video (no punctuation)."
    )
    on_screen_label: str = Field(
        description="Short 2-4 word uppercase badge describing this beat (e.g. 'QUANTUM TUNNELING')."
    )
    accent_color: Literal["cyan", "gold", "emerald", "crimson"] = Field(
        default="cyan",
        description="Semantic accent palette for visual emphasis.",
    )


class ReelScript(BaseModel):
    """Structured Instagram Reel script and metadata."""

    title: str = Field(description="Short internal title for tracking.")
    hook_banner: str = Field(
        description="Punchy 3-6 word uppercase hook banner displayed in the first 3 seconds."
    )
    scenes: list[ScenePlan] = Field(
        min_length=4,
        max_length=6,
        description="4-6 sequential visual scenes totaling 80-115 spoken words (~32-40s).",
    )
    caption: str = Field(
        description="Engaging 2-3 line Instagram Reels caption ending with a short question CTA."
    )
    hashtags: list[str] = Field(
        min_length=5,
        max_length=10,
        description="5-10 relevant Instagram hashtags without spaces.",
    )
    source_title: str = Field(description="Title of the chosen researched story.")
    source_url: str = Field(description="URL of the chosen researched story.")

    @property
    def narration(self) -> str:
        """Full spoken narration joined cleanly across scenes."""
        return " ".join(s.spoken_segment.strip() for s in self.scenes if s.spoken_segment.strip())

    def full_instagram_caption(self) -> str:
        """Format final caption with normalized hashtags."""
        tags = []
        for raw in self.hashtags:
            clean = re.sub(r"[^a-zA-Z0-9_]", "", raw.lstrip("#"))
            if clean:
                tags.append(f"#{clean.lower()}")
        tag_line = " ".join(dict.fromkeys(tags))
        return f"{self.caption.strip()}\n\n{tag_line}".strip()


def _sanitize_spoken_text(text: str) -> str:
    """Clean markdown symbols or stray brackets so TTS reads naturally."""
    cleaned = re.sub(r"[*_`~#\[\]]", "", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def _build_offline_script(
    candidate: TopicCandidate,
    niche: str,
    language: str = "en",
) -> ReelScript:
    """Deterministic fallback script for offline / --mock verification runs."""
    if language.lower().startswith("hi"):
        return ReelScript(
            title=candidate.title[:70],
            hook_banner="2NM CHIPS का सच",
            scenes=[
                ScenePlan(
                    spoken_segment=(
                        "आजकल के modern computer chips दो nanometer तक छोटे हो रहे हैं, "
                        "और वहाँ physics की एक अजीब दीवार आ गई है।"
                    ),
                    stock_query="microchip circuit macro",
                    on_screen_label="2NM PHYSICS WALL",
                    accent_color="cyan",
                ),
                ScenePlan(
                    spoken_segment=(
                        "इतने छोटे size पर electrons solid दीवार से भी आर-पार निकल जाते हैं, "
                        "जिसे quantum tunneling कहते हैं।"
                    ),
                    stock_query="futuristic glowing particles",
                    on_screen_label="QUANTUM TUNNELING",
                    accent_color="crimson",
                ),
                ScenePlan(
                    spoken_segment=(
                        "इसी वजह से extra power गर्मी में बदलती है, और भारी load पर "
                        "आपका phone गरम होकर slow हो जाता है।"
                    ),
                    stock_query="server data center",
                    on_screen_label="THERMAL THROTTLING",
                    accent_color="gold",
                ),
                ScenePlan(
                    spoken_segment=(
                        "अब engineers silicon के नीचे से power दे रहे हैं और chips को "
                        "skyscrapers की तरह ऊपर stack कर रहे हैं।"
                    ),
                    stock_query="modern neon skyscraper",
                    on_screen_label="3D CHIP STACKING",
                    accent_color="emerald",
                ),
                ScenePlan(
                    spoken_segment=(
                        "रोज़ ऐसी ही Hindi tech facts के लिए follow करें और comment में "
                        "बताएं अगला topic कौन सा हो।"
                    ),
                    stock_query="technology abstract neon",
                    on_screen_label="FOLLOW FOR MORE",
                    accent_color="cyan",
                ),
            ],
            caption=(
                f"{candidate.title}\n\n"
                "Modern chips अब सिर्फ छोटे नहीं हो रहे, बल्कि उन्हें 3D इमारतों की तरह ऊपर stack किया जा रहा है।\n\n"
                "क्या आप भी tech और AI से जुड़ी ऐसी stories रोज़ देखना चाहेंगे?"
            ),
            hashtags=["techhindi", "hindifacts", "aihindi", "futuretech", "reelsindia", "sciencehindi"],
            source_title=candidate.title,
            source_url=candidate.url,
        )

    return ReelScript(
        title=candidate.title[:70],
        hook_banner="THE HIDDEN TECH LIMIT",
        scenes=[
            ScenePlan(
                spoken_segment=(
                    "Modern computer chips are shrinking to two nanometers, "
                    "and they just hit a weird physics wall."
                ),
                stock_query="microchip circuit macro",
                on_screen_label="2NM PHYSICS WALL",
                accent_color="cyan",
            ),
            ScenePlan(
                spoken_segment=(
                    "At that microscopic scale, electrons actually leak straight "
                    "through solid barriers using quantum tunneling."
                ),
                stock_query="futuristic glowing particles",
                on_screen_label="QUANTUM TUNNELING",
                accent_color="crimson",
            ),
            ScenePlan(
                spoken_segment=(
                    "That leakage wastes energy as intense heat, which is why your "
                    "phone throttles when pushed hard."
                ),
                stock_query="server data center",
                on_screen_label="THERMAL THROTTLING",
                accent_color="gold",
            ),
            ScenePlan(
                spoken_segment=(
                    "So engineers started routing power from underneath the silicon "
                    "and stacking chips vertically like skyscrapers."
                ),
                stock_query="modern neon skyscraper",
                on_screen_label="3D CHIP STACKING",
                accent_color="emerald",
            ),
            ScenePlan(
                spoken_segment=(
                    f"Follow for daily {niche.split(',')[0].lower()} breakdowns "
                    "and comment what tech mystery we should decode next."
                ),
                stock_query="technology abstract neon",
                on_screen_label="FOLLOW FOR MORE",
                accent_color="cyan",
            ),
        ],
        caption=(
            f"{candidate.title}\n\n"
            "Instead of just making chips faster horizontally, engineers are building silicon "
            "skyscrapers from the bottom up.\n\n"
            "Would you upgrade every year if chips stayed cool under load?"
        ),
        hashtags=["techfacts", "ai", "semiconductors", "engineering", "futuretech", "reels"],
        source_title=candidate.title,
        source_url=candidate.url,
    )


def generate_reel_script(
    candidates: list[TopicCandidate],
    config: dict[str, Any],
    api_key: str,
    mock: bool = False,
) -> ReelScript:
    """Pick the strongest candidate and generate a structured Reel script via Gemini API."""
    language = str(config.get("language", "en")).strip().lower()
    if mock or not api_key:
        if not mock and not api_key:
            print("[scriptwriter] GEMINI_API_KEY missing; falling back to local template script.")
        return _build_offline_script(candidates[0], config.get("niche", "Tech & AI"), language)

    niche = config.get("niche", "Tech, AI & Future Facts")
    target_sec = int(config.get("target_duration_seconds", 35))
    models = config.get("llm", {}).get(
        "models", ["gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-3.1-flash-lite"]
    )
    temperature = float(config.get("llm", {}).get("temperature", 0.7))

    candidate_lines = "\n".join(
        f"{idx + 1}. Title: {c.title}\n   Source: {c.source} ({c.url})\n   Summary: {c.summary}"
        for idx, c in enumerate(candidates)
    )

    if language.startswith("hi"):
        lang_rules = (
            "- Write spoken_segment in natural conversational Hindi/Hinglish as Indian creators speak: "
            "write Hindi words in pure Devanagari script (e.g., 'आज के', 'लेकिन', 'बताते हैं'), and keep "
            "common English tech/brand terms in Roman English (e.g., 'AI', 'chip', 'iPhone', 'NASA', 'GPU').\n"
            "- Write numbers in spoken Hindi words (e.g., 'दो', 'पचास प्रतिशत') so TTS reads smoothly.\n"
            "- Write hook_banner in 3-5 catchy words (Hindi or Hinglish).\n"
            "- Keep on_screen_label in crisp Roman English/Hinglish uppercase (2-4 words, e.g., 'AI BREAKTHROUGH') "
            "so scene cards stay clean.\n"
            "- Write caption in engaging Hindi/Hinglish with a question CTA, and include relevant Hindi/Indian tech hashtags."
        )
    else:
        lang_rules = (
            "- Write conversational, human-sounding English sentences meant to be read aloud (no bullet points, "
            "no emojis or markdown in spoken_segment, write numbers as spoken words like 'two' or 'ninety percent').\n"
            "- Keep stock_query and on_screen_label in clean English."
        )

    system_instruction = (
        f"You are an expert short-form scriptwriter for an Instagram Reels page in the '{niche}' niche. "
        "Select the single most fascinating, accurate story from the candidates and turn it into a "
        f"{target_sec}-second spoken Reel script (85-110 words total across 4-6 scenes).\n"
        "Writing rules:\n"
        "- Open Scene 1 with an irresistible hook that stops scrolling in under 2 seconds.\n"
        "- Do not include emojis, markdown, or square-bracket audio tags in spoken_segment.\n"
        f"{lang_rules}\n"
        "- Escalate with one surprising concrete detail, explain why it matters, and end with a punchy "
        "loopable takeaway or quick follow CTA.\n"
        "- Stick strictly to verified facts present in the chosen candidate summary.\n"
        "- Keep stock_query simple (2-4 English visual nouns like 'astronaut space station' or 'robotic arm lab')."
    )

    prompt = (
        "Choose the best candidate below and return a valid JSON ReelScript matching the schema:\n\n"
        f"{candidate_lines}"
    )

    client = genai.Client(api_key=api_key)
    last_err: Exception | None = None

    for model_name in models:
        try:
            print(f"[scriptwriter] Generating script with {model_name}...")
            interaction = client.interactions.create(
                model=model_name,
                input=prompt,
                system_instruction=system_instruction,
                generation_config={"temperature": temperature},
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": ReelScript.model_json_schema(),
                },
            )
            script = ReelScript.model_validate_json(interaction.output_text)
            for scene in script.scenes:
                scene.spoken_segment = _sanitize_spoken_text(scene.spoken_segment)
                scene.on_screen_label = scene.on_screen_label.upper()[:32]
            script.hook_banner = script.hook_banner.upper()[:42]
            return script
        except Exception as exc:
            print(f"[scriptwriter] Model {model_name} failed: {exc}")
            last_err = exc

    raise RuntimeError(f"All Gemini models failed: {last_err}")
