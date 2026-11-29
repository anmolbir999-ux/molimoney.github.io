"""Ask Claude for a fresh, original short story for a YouTube Short."""

import json
import random
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

HISTORY_FILE = Path(__file__).parent / "history.json"

GENRES = [
    "mystery with a twist ending",
    "sci-fi with a mind-bending reveal",
    "survival against impossible odds",
    "clever heist told from the thief's side",
    "eerie, unsettling (not gory) suspense",
    "heartwarming story with an unexpected turn",
    "a small choice that changes everything",
    "a strange job with one very weird rule",
]


class Story(BaseModel):
    title: str = Field(description="YouTube title, under 70 characters, curiosity-driven, no clickbait lies")
    hook: str = Field(description="First spoken sentence; must grab attention in under 3 seconds")
    narration: str = Field(description="The full narration INCLUDING the hook at the start, 140-190 words")
    description: str = Field(description="2-3 sentence YouTube description")
    tags: list[str] = Field(description="8-12 YouTube tags")
    palette: list[str] = Field(description="3 hex colours like #1a2b3c matching the story's mood, dark enough for white captions")


SYSTEM = """You write original short stories narrated over YouTube Shorts (about 60 seconds spoken).
The bar: genuinely interesting. Concrete details, a hook in the first line, rising tension, and an ending
that recontextualises everything. No filler, no "subscribe" lines, no moralising.
Write in first person or close third person, plain spoken English, short sentences that read aloud well.
Everything must be your own original idea: no existing characters, franchises, games, brands or real
private people. Keep it suitable for a general audience (no graphic violence or sexual content)."""


def load_history() -> list[str]:
    try:
        return json.loads(HISTORY_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(titles: list[str]) -> None:
    HISTORY_FILE.write_text(json.dumps(titles[-200:], indent=2) + "\n")


def write_story() -> Story:
    history = load_history()
    genre = random.choice(GENRES)
    recent = "\n".join(f"- {t}" for t in history[-40:]) or "(none yet)"

    client = anthropic.Anthropic()
    response = client.beta.messages.parse(
        model="claude-opus-5-5",
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": "high"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{
            "role": "user",
            "content": (
                f"Write today's story. Genre: {genre}.\n\n"
                f"Already published (do not repeat these premises):\n{recent}"
            ),
        }],
        output_format=Story,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Claude did not return a story (stop_reason={response.stop_reason})")

    story = response.parsed_output
    save_history(history + [story.title])
    return story


if __name__ == "__main__":
    print(write_story().model_dump_json(indent=2))
