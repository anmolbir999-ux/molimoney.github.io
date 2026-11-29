"""The story engine: Claude researches keywords, pitches and scores premises, writes a storyboarded,
high-energy story built on curiosity and surprise, then a separate 'retention editor' pass tightens it.

Why it is built this way (see RETENTION.md for sources):
- Curiosity is an information gap (Loewenstein 1994). The brain treats closing it like a reward:
  dopamine neurons respond to information much as they do to food or money.
- Dopamine spikes on *prediction errors*: an outcome better or different than expected. So the
  story must keep setting up expectations and then breaking them.
- Anticipating a reward is itself pleasurable, so promising a payoff and delaying it keeps people watching.
- Curious brains remember more (Gruber et al. 2014), so a curious viewer also remembers the channel.
"""

import json
import random
from pathlib import Path
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

HISTORY_FILE = Path(__file__).parent / "history.json"
MODEL = "claude-opus-5-5"

GENRES = [
    "a high-stakes bet or challenge that goes wrong in the strangest way",
    "a mystery where the answer was hidden in plain sight",
    "someone gets an impossible amount of money with one weird condition",
    "survival against impossible odds with a clever escape",
    "a heist told from the inside, with a double-cross",
    "a job or rule that seems normal until it really isn't",
    "a time loop or second chance with a gut-punch reveal",
    "a kid who notices what every adult missed",
    "a stranger's tiny favour that comes back years later",
    "an eerie (not gory) discovery in an ordinary place",
    "two rivals forced to team up with everything on the line",
    "a prank or lie that snowballs out of control",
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
Beat = Literal["hook", "context", "escalation", "twist", "false_relief", "cliffhanger", "reveal", "loop_back"]


class Character(BaseModel):
    name: str = Field(description="Short first name; identical spelling in every scene")
    position: Position
    action: Action
    expression: Expression
    facing: Literal["left", "right"]
    color: str = Field(description="Hex shirt colour, bold and saturated, the same for this character in every scene")
    hat: Literal["none", "cap", "top_hat", "beanie", "hair_long", "hair_spiky", "bow"]
    prop: Prop
    speech: str = Field(description="Speech-bubble punchline, 1-4 words (e.g. 'NO WAY', 'I QUIT'), or empty")


class SceneObject(BaseModel):
    kind: Obj
    position: Position
    size: Literal["small", "medium", "large"]


class Scene(BaseModel):
    beat: Beat = Field(description="The job this scene does in the retention structure")
    speaker: str = Field(description="'narrator', or the exact name of the character saying this line")
    narration: str = Field(description="The spoken line: 1-2 short punchy sentences, max ~16 words, no quote marks")
    sfx_text: str = Field(description="Comic onomatopoeia for big moments only (BAM!, KNOCK KNOCK, CRASH!, GASP!, DING!), else empty")
    setting: Setting
    characters: list[Character] = Field(description="0-3 characters")
    objects: list[SceneObject] = Field(description="0-4 objects that make the moment readable at a glance")
    camera: Camera


class Story(BaseModel):
    title: str = Field(description="SEO YouTube title under 70 chars: front-load the main search phrase, open a curiosity gap, honest")
    hook: str = Field(description="On-screen hook text for the first 2.5 seconds, max 7 words")
    core_question: str = Field(description="The single question the viewer needs answered, opened in the first line")
    payoff: str = Field(description="How that question is finally answered (the twist)")
    scenes: list[Scene] = Field(description="12-18 scenes, 110-160 spoken words in total")
    description: str = Field(description="SEO description: first line holds the main keyword naturally; 2-3 sentences; ends with a question that invites comments")
    tags: list[str] = Field(description="12-15 tags mixing broad and long-tail search phrases")
    hashtags: list[str] = Field(description="3-5 hashtags without #, first is 'shorts'")
    background_color: str = Field(description="Hex accent colour that fits the mood")


# ---- "cozy room" style: the story is told through pop-up cards over a 3D room, with a cartoon host

Shot = Literal["desk_wide", "laptop", "phone_desk", "bookshelf", "door", "lamp_corner", "room_overview",
               "window_light", "poster_wall", "desk_topdown"]


class Message(BaseModel):
    sender: str = Field(description="Who sends it (a character's first name)")
    text: str = Field(description="Short text message, max ~12 words, written like a real text")
    mine: bool = Field(description="True if sent by the phone's owner (blue bubble on the right)")


class Card(BaseModel):
    type: Literal["chat", "post", "notification", "note", "stat", "document", "price", "search"]
    title: str = Field(description="chat: contact name; notification: title; document: heading; price: item name; else empty")
    text: str = Field(description="post/notification/note/document/price: the body text; search: the search query. Short!")
    sender: str = Field(description="post: author's display name, else empty")
    handle: str = Field(description="post: made-up @handle without @, else empty")
    value: str = Field(description="stat: the big number e.g. '$1,000,000' or '72 HOURS'; price: price e.g. '$0'; post: likes e.g. '48.2K'; else empty")
    label: str = Field(description="stat: caption under the number; notification: app name; document: rubber stamp word (DENIED, TOP SECRET); price: pill text; post: replies count; else empty")
    messages: list[Message] = Field(description="chat only: 2-5 messages that appear one by one; else empty list")


class Host(BaseModel):
    visible: bool = Field(description="Show the cartoon narrator reacting in the corner")
    expression: Literal["neutral", "star_eyes", "shocked", "laughing", "scared", "thinking", "smug", "sad"]


class CozyScene(BaseModel):
    beat: Beat
    speaker: str = Field(description="'narrator', or the exact name of the character speaking this line aloud")
    narration: str = Field(description="The spoken line: 1-2 short punchy sentences, max ~16 words")
    shot: Shot = Field(description="Which camera shot of the cozy room plays behind this scene")
    cards: list[Card] = Field(description="0-4 cards. Usually 1. Use 2-4 only for a reveal grid of the same type")
    host: Host


class CozyStory(BaseModel):
    title: str = Field(description="SEO YouTube title under 70 chars: front-load the main search phrase, open a curiosity gap, honest")
    hook: str = Field(description="On-screen hook text for the first 2.5 seconds, max 7 words")
    core_question: str = Field(description="The single question the viewer needs answered, opened in the first line")
    payoff: str = Field(description="How that question is finally answered (the twist)")
    scenes: list[CozyScene] = Field(description="12-18 scenes, 110-160 spoken words in total")
    description: str = Field(description="SEO description: first line holds the main keyword naturally; 2-3 sentences; ends with a question that invites comments")
    tags: list[str] = Field(description="12-15 tags mixing broad and long-tail search phrases")
    hashtags: list[str] = Field(description="3-5 hashtags without #, first is 'shorts'")
    background_color: str = Field(description="Hex accent colour that fits the mood")


COZY_STORYBOARD = """VISUAL FORMAT: "COZY ROOM"
The video plays over a warm, cozy 3D desk room. The story is SHOWN through clean UI cards that pop up
on screen, like evidence: phone chats, social posts, notifications, sticky notes, documents with rubber
stamps, big-number stat cards, price tags and search bars. A cartoon narrator with round glasses reacts in the corner.
- Cards SHOW what the narration doesn't say: the actual text message, the leaked post, the contract clause,
  the number. Never just repeat the narration word for word.
- Keep card text tiny: readable in 2 seconds. Chats have 2-5 short real-sounding texts.
- Most scenes have exactly 1 card. Use a grid of 2-4 cards of the same type only for a big reveal.
- Leave 2-3 scenes card-free so the room breathes (the host reacts or the camera moves).
- Pick the shot that fits: phone_desk for texts/calls, laptop for posts and searches, desk_topdown for
  notes and documents, door for arrivals and knocks, poster_wall for deadlines, window_light for time
  passing, lamp_corner for late-night moments, bookshelf for research and secrets, room_overview and
  desk_wide for setups. Don't use the same shot twice in a row.
- Host visible in about half of the scenes, reacting: star_eyes on money or wins, shocked on twists,
  laughing on irony, scared on threats, thinking on clues, smug when someone gets what they deserve.
"""


class Premise(BaseModel):
    logline: str = Field(description="One sentence premise")
    hook_line: str = Field(description="The exact first spoken sentence")
    twist: str = Field(description="The ending twist")
    curiosity: int = Field(description="1-10: how badly would someone need to know the answer after the first line?")
    stakes: int = Field(description="1-10: how big, concrete and personal are the stakes?")
    surprise: int = Field(description="1-10: how unpredictable yet fair is the twist?")
    novelty: int = Field(description="1-10: how fresh is this compared to typical story Shorts?")


class Pitches(BaseModel):
    premises: list[Premise] = Field(description="6 very different premises")


RETENTION_RULES = """THE RETENTION PLAYBOOK (based on how curiosity, dopamine and attention work)

1. CURIOSITY GAP IN SECOND ONE. The first spoken line opens one specific, burning question (core_question)
   without answering it. Start mid-action, at the most extreme moment. Never "Once upon a time", never a greeting.
   Good: "I had 24 hours to spend $1,000,000 or lose all of it." Bad: "This is a story about a man."
2. PREDICTION ERRORS = DOPAMINE. Dopamine fires when an outcome breaks an expectation. Every 3-4 scenes,
   set up an expectation and break it (beat = twist or false_relief). The ending twist must be surprising but
   fair: re-reading the start should make it obvious.
3. ANTICIPATION. Promise the payoff early and make the viewer wait for it ("And what was behind that door
   changed everything."). Use countdowns, deadlines and specific numbers ($10,000, 3 days, 1 rule).
4. OPEN LOOPS (Zeigarnik effect). Open a new question before closing the previous one. Never let every
   question be answered until the final 2 scenes.
5. BUT / THEREFORE, NEVER "AND THEN". Each scene is caused by the previous one, or reverses it.
6. ESCALATION. Stakes must rise every few scenes: more money, less time, more danger, more people watching.
7. RE-HOOK EVERY ~8 SECONDS with a mini-cliffhanger line ("But that was nothing.", "Then my phone buzzed.").
8. NOVELTY EVERY 2-3 SECONDS. Each scene must look different from the last: new setting, action, camera or object.
   The brain's orienting response re-engages on visual change.
9. PEAK-END. The best moment is near the end. The final line loops back to the first line, so a rewatch makes sense.
10. DELIVERY: high-energy challenge-YouTuber storytelling. Fast, loud, specific, zero filler, short sentences,
    big emotions. About half of the lines are spoken by characters (speaker = their name): arguing, panicking,
    bargaining. The narrator ties it together. Never name or imitate a real YouTuber; the energy is the style.
11. LENGTH: 110-160 words, which is about 35-50 seconds. Shorter beats longer if every line earns its place.
"""

SYSTEM = f"""You are the head writer of a hit animated comic-book story Shorts channel.

{RETENTION_RULES}
STORYBOARD
- Use only the given enum values. Each character keeps the same name, colour and hat in every scene.
- When a character speaks a line they appear in that scene, usually acting (talk, point, shocked, celebrate, scared).
- sfx_text only on 3-5 big moments. Use objects to make each moment readable in one glance with the sound off.
- Vary the camera: shake on shocks, zoom_in on tension, pan on movement.

SEO
- Use the keyword research: the strongest search phrase goes naturally in the title and the description's first line.

CONTENT
Original ideas only: no existing characters, franchises, games, brands or real people. General audience:
no gore, no sexual content, no real-world dangerous instructions. Fiction is fine; never present it as a true news event."""


def load_history() -> list[str]:
    try:
        return json.loads(HISTORY_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(titles: list[str]) -> None:
    HISTORY_FILE.write_text(json.dumps(titles[-300:], indent=2) + "\n")


def research_keywords(client: anthropic.Anthropic, genre: str) -> str:
    """Claude + web search: what story Shorts people search for right now. Never fatal."""
    try:
        messages = [{"role": "user", "content": (
            f"Search the web for what's trending right now in animated story YouTube Shorts, especially "
            f"'{genre}'. Give me: 8 high-intent search phrases, 3 title patterns that work now, 2 story angles "
            f"nobody has overdone yet. Plain bullet list, under 200 words.")}]
        for _ in range(3):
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


def _parse(client, content: str, schema, effort="high", style="comic"):
    system = SYSTEM if style == "comic" else SYSTEM.replace(
        "You are the head writer of a hit animated comic-book story Shorts channel.",
        "You are the head writer of a hit animated story Shorts channel.") + "\n\n" + COZY_STORYBOARD
    response = client.beta.messages.parse(
        model=MODEL, max_tokens=32000, system=system, output_config={"effort": effort},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        messages=[{"role": "user", "content": content}], output_format=schema,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"Claude did not return {schema.__name__} (stop_reason={response.stop_reason})")
    return response.parsed_output


def pick_premise(client, genre, research, recent) -> Premise:
    pitches = _parse(client, (
        f"Pitch 6 very different premises for today's Short. Theme: {genre}.\n\n"
        f"Keyword research:\n{research or '(none)'}\n\nAlready published, avoid similar ideas:\n{recent}\n\n"
        "Score each one honestly and harshly against the playbook (most ideas are a 5)."), Pitches, effort="medium")
    best = max(pitches.premises, key=lambda p: p.curiosity * 1.4 + p.surprise * 1.3 + p.stakes + p.novelty)
    print(f"Premise: {best.logline}  [c{best.curiosity} s{best.surprise} st{best.stakes} n{best.novelty}]")
    return best


def write_story(style: str = "cozy"):
    history = load_history()
    genre = random.choice(GENRES)
    recent = "\n".join(f"- {t}" for t in history[-60:]) or "(none yet)"

    client = anthropic.Anthropic()
    research = research_keywords(client, genre)
    print(f"Theme: {genre}\nResearch:\n{research or '(none)'}\n")
    premise = pick_premise(client, genre, research, recent)

    schema = CozyStory if style == "cozy" else Story
    draft = _parse(client, (
        f"Write and storyboard this Short.\nPremise: {premise.logline}\nOpening line: {premise.hook_line}\n"
        f"Twist: {premise.twist}\n\nKeyword research:\n{research or '(use evergreen phrases: story, animated story, plot twist)'}"),
        schema, style=style)

    story = _parse(client, (
        "You are now the RETENTION EDITOR. Here is a draft storyboard as JSON. Audit it line by line against "
        "every rule in the playbook. Find where a viewer would get bored and swipe away: slow lines, "
        "answered questions, predictable beats, 'and then' links, repeated visuals, weak hook, flat ending. "
        "Then return the improved storyboard in the same format. Cut words rather than add them. Keep what "
        "already works.\n\n" + draft.model_dump_json()), schema, style=style)

    save_history(history + [story.title])
    return story


if __name__ == "__main__":
    print(write_story().model_dump_json(indent=2))
