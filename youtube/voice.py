"""Text-to-speech with word timings, for captions.

- Default: Microsoft Edge neural voices (free). Only the most natural "Multilingual" voices are used,
  at a natural pace and without pitch tricks.
- Optional: ElevenLabs (paid, very realistic). Set ELEVENLABS_API_KEY to switch. You can choose your own
  voices with ELEVENLABS_VOICES="narratorVoiceId,characterId1,characterId2,...".
"""

import asyncio
import base64
import json
import os
import urllib.request
from pathlib import Path

import edge_tts

# Natural-sounding Edge voices (the "Multilingual" ones are the newest and least robotic)
EDGE_NARRATORS = ["en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural", "en-US-AvaMultilingualNeural"]
EDGE_CHARACTERS = ["en-US-EmmaMultilingualNeural", "en-US-AvaMultilingualNeural", "en-US-AndrewMultilingualNeural",
                   "en-US-BrianMultilingualNeural", "en-AU-WilliamMultilingualNeural", "en-GB-SoniaNeural",
                   "en-GB-RyanNeural", "en-US-ChristopherNeural", "en-US-JennyNeural"]

# ElevenLabs premade voices (override with ELEVENLABS_VOICES)
ELEVEN_DEFAULT = ["pNInz6obpgDQGcFmaJgB",  # Adam (narrator)
                  "21m00Tcm4TlvDq8ikWAM",  # Rachel
                  "ErXwobaYiN019PkySvjV",  # Antoni
                  "EXAVITQu4vr4xnSDxMaL",  # Bella
                  "TxGEqnHWrfWFTfGW9XCX"]  # Josh


def backend() -> str:
    return "elevenlabs" if os.environ.get("ELEVENLABS_API_KEY") else "edge"


def cast_voices(names: list[str], seed: int) -> tuple[str, dict]:
    """Pick a narrator voice and a different voice for each character."""
    import random
    r = random.Random(seed)
    if backend() == "elevenlabs":
        ids = [v.strip() for v in os.environ.get("ELEVENLABS_VOICES", "").split(",") if v.strip()] or ELEVEN_DEFAULT
        narrator, pool = ids[0], ids[1:] or ids
    else:
        narrator = r.choice(EDGE_NARRATORS)
        pool = [v for v in EDGE_CHARACTERS if v != narrator]
        r.shuffle(pool)
    return narrator, {n: pool[i % len(pool)] for i, n in enumerate(names)}


async def _edge(text: str, voice: str, rate: int, mp3: Path) -> list[dict]:
    words = []
    comm = edge_tts.Communicate(text, voice, rate=f"+{rate}%", boundary="WordBoundary")
    with mp3.open("wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"text": chunk["text"], "start": chunk["offset"] / 1e7,
                              "end": (chunk["offset"] + chunk["duration"]) / 1e7})
    return words


def _eleven(text: str, voice_id: str, mp3: Path) -> list[dict]:
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps({"text": text, "model_id": "eleven_multilingual_v2",
                         "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.35}}).encode(),
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    al = data.get("alignment") or {}
    chars, starts, ends = al.get("characters", []), al.get("character_start_times_seconds", []), al.get("character_end_times_seconds", [])
    words, cur, s0, e0 = [], "", None, None
    for ch, s, e in zip(chars, starts, ends):  # group characters into words for the captions
        if ch.isspace():
            if cur:
                words.append({"text": cur.strip(".,!?;:\"'"), "start": s0, "end": e0})
            cur, s0 = "", None
            continue
        if s0 is None:
            s0 = s
        cur += ch
        e0 = e
    if cur:
        words.append({"text": cur.strip(".,!?;:\"'"), "start": s0, "end": e0})
    return [w for w in words if w["text"]]


def _retry(fn, tries=4):
    """The free voice service sometimes returns nothing; a short wait and retry fixes it."""
    import time
    for i in range(tries):
        try:
            return fn()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))


def speak(text: str, voice: str, rate: int, mp3: Path) -> list[dict]:
    """Write speech to `mp3` and return word timings. Retries, then falls back to a safe Edge voice."""
    try:
        if backend() == "elevenlabs":
            return _retry(lambda: _eleven(text, voice, mp3), tries=2)
        return _retry(lambda: asyncio.run(_edge(text, voice, rate, mp3)))
    except Exception as e:  # removed voice, quota, outage: never lose the whole video over one line
        print(f"Voice '{voice}' failed ({e}); using a backup voice for this line")
        for backup in ("en-US-AndrewMultilingualNeural", "en-US-ChristopherNeural", "en-US-JennyNeural"):
            try:
                return _retry(lambda: asyncio.run(_edge(text, backup, rate, mp3)), tries=3)
            except Exception:
                continue
        raise
