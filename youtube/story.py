"""Claude researches trending keywords, then writes an animated, SEO-friendly story Short."""

import json
import random
from pathlib import Path
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

HISTORY_FILE = Path(__file__).parent / "history.json"
MODEL = "claude-opus-5-5"

GENRES = [
    "mystery with a twist ending",
    "sci-fi with a mind-bending reveal",
    "survival against impossible odds",
    "clever heist told from the thief's side",
    "eerie, unsettling (not gory) suspense",
    "heartwarming story with an unexpected turn",
    "a small choice that changes everything",
    "a strange job with one very weird rule",
    "a kid who discovers something adults missed",
    "a time loop or second chance",
]

Setting = Literal["day_outdoor", "night_outdoor", "city_day", "city_night", "room", "forest",
                  "sea", "desert", "space", "office", "school", "road", "cave", "snow"]
Action = Literal["stand", "walk", "run", "talk", "point", "shocked", "sit", "wave", "cry",
                 "jump", "look_around", "fall", "celebrate", "scared", "think", "sneak", "sleep"]
Expression = Literal["neutral", "happy", "sad", "angry", "scared", "shocked", "thinking", "smirk"]
Prop = Literal["none", "phone", "flashlight", "briefcase", "sign", "key", "letter", "umbrella", "bag", "sword"]
Obj = Literal["house", "tree", "door", "lighthouse", "car", "moon", "sun", "clock", "money", "box",
              "ghost", "ufo", "building", "window", "table", "bed", "question_mark", "exclamation",
              "heart", "star", "fire", "computer", "boat", "mountain", "rock", "chest", "portal"]
Camera = Literal["static", "zoom_in", "zoom_out", "pan_left", "pan_right", "shake"]
Position = Literal["far_left", "left", "center", "right", "far_right"]


class Character(BaseModel):
    name: str = Field(description="Short name, shown nowhere, used for consistency between scenes")
    position: Position
    action: Action
    expression: Expression
    facing: Literal["left", "right"]
    color: str = Field(description="Hex accent colour for this character's shirt, keep the same every scene")
    hat: Literal["none", "cap", "top_hat", "beanie", "hair_long", "hair_spiky", "bow"]
    prop: Prop
    speech: str = Field(description="Optional 1-4 word speech bubble text, or empty string")


class SceneObject(BaseModel):
    kind: Obj
    position: Position
    size: Literal["small", "medium", "large"]


class Scene(BaseModel):
    speaker: str = Field(description="'narrator', or the exact name of the character who says this line out loud")
    narration: str = Field(description="The spoken line for this scene: 1-2 short, punchy sentences (no quote marks)")
    setting: Setting
    characters: list[Character] = Field(description="0-3 stick figures")
    objects: list[SceneObject] = Field(description="0-4 objects that make the moment readable")
    camera: Camera


class Story(BaseModel):
    title: str = Field(description="SEO YouTube title under 70 chars: front-load the main search keyword, spark curiosity, honest")
    hook: str = Field(description="On-screen hook text for the first 2 seconds, max 7 words, e.g. 'He ignored ONE rule...'")
    scenes: list[Scene] = Field(description="12-18 scenes. Scene 1's line IS the spoken hook. Total spoken words 150-200")
    description: str = Field(description="SEO description: first line repeats main keyword naturally; 3-4 sentences; end with a question to drive comments")
    tags: list[str] = Field(description="12-15 YouTube tags mixing broad and long-tail search phrases")
    hashtags: list[str] = Field(description="3-5 hashtags without the # sign, first one 'shorts'")
    background_color: str = Field(description="Hex mood colour used to tint scenes")


SYSTEM = """You write and storyboard original animated stick-figure story Shorts (~60 seconds narrated).

DELIVERY: HIGH-ENERGY CREATOR STYLE
- Talk like a hyped-up challenge/stunt YouTuber: fast, loud, punchy. Short sentences. Zero filler.
- Big, specific stakes and numbers: "$10,000", "100 days", "24 hours", "only 1 of them survives", countdowns.
- Escalate constantly: every few scenes the stakes go UP ("But that was nothing.", "And then it got WAY worse.").
- Re-hook every ~8 seconds with a mini cliffhanger so nobody swipes away.
- Characters talk! About 40-50% of scenes are spoken by a character (speaker = their name) as dialogue,
  reacting, arguing, bargaining, panicking. The narrator ties it together. Characters' speech bubbles carry
  2-4 word punchlines ("NO WAY", "I QUIT", "RUN!").
- Do not mention or imitate any real YouTuber by name; the energy is the style, not a person.

RETENTION RULES
- Scene 1 narration is the hook: a single shocking or intriguing sentence that creates an open question in under 3 seconds. Never start with "Once upon a time" or a greeting.
- A new scene every 3-5 seconds (1-2 short sentences). Each scene shows something visually different.
- Open loops: tease the payoff early ("That was my first mistake."), escalate every few scenes, and hold the reveal until the last 2-3 scenes.
- End with a twist, and make the last line connect back to the first so viewers rewatch. No "subscribe", no moral lecture.
- Short spoken sentences, concrete details, plain English.

STORYBOARD RULES
- Use the given enums only. Keep each character's name, color and hat identical across scenes.
- The characters are chunky blocky game-style avatars; give them bold distinct shirt colours.
- When a character is the speaker, they must appear in that scene, usually with action "talk", "point", "shocked" or "celebrate".
- Pick actions and expressions that act out the narration (shocked on the reveal, run when fleeing, etc.).
- Objects make the scene readable at a glance (a lighthouse for a lighthouse story, a question_mark for a mystery beat).
- Vary the camera: zoom_in on tension, shake on shocks, static for calm beats.

SEO RULES
- Use the provided keyword research: the title and the first line of the description contain the strongest relevant search phrase, naturally.
- Tags mix broad terms (story, animated story) and long-tail phrases.

CONTENT
Everything must be your own original idea: no existing characters, franchises, games, brands or real private people.
Suitable for a general audience: no graphic violence or sexual content."""


def load_history() -> list[str]:
    try:
        return json.loads(HISTORY_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(titles: list[str]) -> None:
    HISTORY_FILE.write_text(json.dumps(titles[-300:], indent=2) + "\n")


def research_keywords(client: anthropic.Anthropic, genre: str) -> str:
    """Use Claude + web search to find what story Shorts people search for right now. Never fatal."""
    try:
        messages = [{
            "role": "user",
            "content": (
                f"Search the web for what is currently trending for animated story YouTube Shorts in the genre "
                f"'{genre}'. Give me: 8 high-intent search phrases people type, 3 title patterns that are working "
                f"now, and 1 fresh story angle. Plain bullet list, under 200 words."
            ),
        }]
        for _ in range(3):  # continue if the server pauses a long search turn
            response = client.messages.create(
                model=MODEL, max_tokens=8000, output_config={"effort": "low"},
                tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 4}],
                messages=messages,
            )
            if response.stop_reason != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": response.content}]
        return "\n".join(b.text for b in response.content if b.type == "text").strip()
    except anthropic.APIError as e:
        print(f"Keyword research skipped: {e}")
        return ""


def write_story() -> Story:
    history = load_history()
    genre = random.choice(GENRES)
    recent = "\n".join(f"- {t}" for t in history[-60:]) or "(none yet)"

    client = anthropic.Anthropic()
    research = research_keywords(client, genre)
    print(f"Genre: {genre}\nResearch:\n{research or '(none)'}\n")

    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=32000,
        system=SYSTEM,
        output_config={"effort": "high"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{
            "role": "user",
            "content": (
                f"Write and storyboard today's Short. Genre: {genre}.\n\n"
                f"Keyword research:\n{research or '(unavailable: use evergreen phrases like story, animated story, scary story, plot twist)'}\n\n"
                f"Already published (do not reuse these premises):\n{recent}"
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
