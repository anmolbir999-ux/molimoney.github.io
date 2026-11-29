"""A random 'template' per video, so no two uploads look or sound exactly alike."""

import random
from dataclasses import asdict, dataclass, field

NARRATOR_VOICES = ["en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural",
                   "en-US-ChristopherNeural", "en-US-GuyNeural", "en-US-EricNeural"]
CHARACTER_VOICES = ["en-US-AvaMultilingualNeural", "en-US-EmmaMultilingualNeural", "en-US-JennyNeural",
                    "en-US-AriaNeural", "en-US-RogerNeural", "en-US-SteffanNeural", "en-US-AnaNeural",
                    "en-GB-RyanNeural", "en-GB-SoniaNeural", "en-AU-WilliamMultilingualNeural", "en-GB-ThomasNeural", "en-US-MichelleNeural"]

# ASS colours are &HBBGGRR
HIGHLIGHTS = {"yellow": "&H0000F5FF", "green": "&H0040FF5A", "cyan": "&H00FFE600",
              "pink": "&H00B45AFF", "orange": "&H00208CFF", "red": "&H004040FF"}
RGB = {"yellow": (1, 0.96, 0.0), "green": (0.35, 1, 0.25), "cyan": (0, 0.9, 1),
       "pink": (1, 0.35, 0.7), "orange": (1, 0.55, 0.12), "red": (1, 0.25, 0.25)}
SKINS = [(1.0, 0.84, 0.22), (0.98, 0.84, 0.70), (0.86, 0.66, 0.50), (0.66, 0.46, 0.32),
         (0.45, 0.31, 0.22), (0.99, 0.91, 0.82)]
PANTS = [(0.16, 0.36, 0.75), (0.2, 0.2, 0.24), (0.3, 0.55, 0.3), (0.55, 0.4, 0.28), (0.45, 0.45, 0.5), (0.5, 0.2, 0.55)]
HAIR = [(0.15, 0.1, 0.07), (0.35, 0.2, 0.1), (0.85, 0.65, 0.25), (0.6, 0.15, 0.1), (0.1, 0.1, 0.12), (0.95, 0.95, 0.95)]


@dataclass
class Template:
    seed: int
    # characters
    head_scale: float
    stage_zoom: float
    outline: float
    # captions
    caption_font: str
    caption_size: int
    caption_words: int
    caption_margin: int
    caption_box: bool
    caption_tilt: bool
    highlight: str
    # hook
    hook_color: str
    hook_box: bool
    # motion and look
    transition: str
    camera_energy: float
    progress: str
    progress_color: str
    vignette: float
    saturation: float
    contrast: float
    # audio
    narrator_voice: str
    voice_rate: int
    sfx_volume: float
    music_volume: float
    character_voices: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def random_template(seed: int | None = None) -> Template:
    seed = seed if seed is not None else random.randrange(1 << 30)
    r = random.Random(seed)
    hl = r.choice(list(HIGHLIGHTS))
    voices = CHARACTER_VOICES[:]
    r.shuffle(voices)
    return Template(
        seed=seed,
        head_scale=r.uniform(0.95, 1.12),
        stage_zoom=r.uniform(1.25, 1.42),
        outline=r.uniform(4, 7),
        caption_font=r.choice(["Bangers", "Bangers", "Comic Neue"]),
        caption_size=r.randint(88, 104),
        caption_words=r.choice([1, 2, 2, 3, 3]),
        caption_margin=r.randint(250, 420),
        caption_box=r.random() < 0.3,
        caption_tilt=r.random() < 0.4,
        highlight=hl,
        hook_color=r.choice([c for c in HIGHLIGHTS if c != hl]),
        hook_box=r.random() < 0.5,
        transition=r.choice(["flash", "punch", "wipe", "blackdip", "flash_punch"]),
        camera_energy=r.uniform(0.75, 1.4),
        progress=r.choice(["top", "top", "bottom", "none"]),
        progress_color=r.choice(list(RGB)),
        vignette=r.uniform(0.15, 0.45),
        saturation=r.uniform(1.0, 1.3),
        contrast=r.uniform(1.0, 1.08),
        narrator_voice=r.choice(NARRATOR_VOICES),
        voice_rate=r.randint(4, 10),  # natural pace; faster sounded rushed and robotic
        sfx_volume=r.uniform(0.25, 0.45),
        music_volume=r.uniform(0.07, 0.13),
        character_voices=voices,
    )


def look_for(name: str, seed: int):
    """Stable skin, pants and hair colour for a character within one video."""
    r = random.Random(f"{seed}:{name.lower()}")
    return r.choice(SKINS), r.choice(PANTS), r.choice(HAIR)
