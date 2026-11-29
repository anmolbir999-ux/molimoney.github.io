---
name: youtube-shorts
description: Make, review and improve the automatic YouTube Shorts in youtube/ - story writing for retention, visual pacing, captions, audio, SEO, and a render-and-check loop. Use whenever the task is about the Shorts bot, a video's quality, its story, look, sound, captions, titles or upload.
---

# Making good Shorts with this repo

The bot lives in `youtube/`:
- `story.py` writes the story.
- `render.py` handles the voice, audio mix, captions and encoding.
- `cozy.py` (the default style) and `comic.py` draw the pictures.
- `templates.py` sets the per-video look.
- `upload.py` posts to YouTube.
- `.github/workflows/youtube-short.yml` runs it all 4 times a day.

Read `youtube/RETENTION.md` before changing how stories are written.

## 1. Story: what makes people keep watching
Check every script against these rules before you think about visuals:
- **Hook in the first line.** Start at the most extreme moment and open one specific question (`core_question`). Never start with a greeting, "so", "once upon a time" or context.
- **A broken expectation every 3–4 scenes.** Dopamine fires on surprise, not on rewards people saw coming. Use the `twist` and `false_relief` beats.
- **Open loops.** Open the next question before answering the current one. Don't answer everything until the last 2 scenes.
- **"But" and "therefore", never "and then".** Every scene is caused by the one before it, or reverses it.
- **Rising stakes, with specific numbers** ($10,000, 72 hours, 1 rule).
- **A re-hook about every 8 seconds** ("But that was nothing.").
- **Peak at the end.** The final line loops back to the first, so a rewatch makes sense.
- **Length: 110–160 spoken words** (about 35–50 seconds). Cut words before adding them.
- **Characters speak about half the lines,** in their own voices. Keep the energy high and the sentences short.
- **Content rules:** original ideas only (no real people, brands, franchises or games), suitable for a general audience, and fiction is never presented as real news.

## 2. Visuals: change something every 2–3 seconds
- **Every scene must look different from the one before:** a new shot, card, expression or camera move. Never use the same `shot` twice in a row.
- **Cards show evidence the narration doesn't say:** the text message, the post, the clause, the number. Card text must be readable in 2 seconds, and chats hold 2–5 short texts.
- **One card per scene is the default.** Use grids of 2–4 cards only for reveals, and leave 2–3 scenes with no cards so the shot has room to breathe.
- **The host reacts in about half the scenes:** star eyes on wins, shocked on twists, thinking on clues.
- **Keep the key area clear.** The top 150 px and the right-hand 140 px are covered by YouTube's interface, so keep important text out of them.

## 3. Sound and captions
- **Captions are always on, highlighting each word as it's spoken,** because many people watch with the sound off. Never let a caption group span two scenes.
- **Sound effects:** a whoosh on cuts and a hit on twists and reveals. Voice must always be the loudest track, and music sits at about 7–13% volume.
- **Music:** only use tracks you have the rights to, placed in `youtube/music/`.

## 4. SEO
- **Title:** under 70 characters, with the main search phrase near the start. It should open a curiosity gap without lying.
- **Description:** the first line contains the keyword naturally, and the last line asks a question to drive comments.
- **Tags:** 12–15, mixing broad terms and long-tail phrases. Use 3–5 hashtags, starting with `shorts`.
- **Disclosure:** every upload must set `containsSyntheticMedia: true`.

## 5. Render and check every change
Never call a visual change done without looking at frames.
```bash
cd youtube
# render a hand-written CozyStory/Story (no API key needed): build the model in a small script, then
#   render.render_cozy(story, Path(out), random_template(seed))
ffprobe -v error -show_entries format=duration -of csv=p=0 OUT/short.mp4
# contact sheet: one frame per scene
for t in 1 4 7 10 13 16 19 22; do ffmpeg -v error -y -ss $t -i OUT/short.mp4 -frames:v 1 -vf scale=270:-1 OUT/g$t.png; done
ffmpeg -v error -y -pattern_type glob -i 'OUT/g*.png' -vf tile=4x2 OUT/grid.png
```
Look at `grid.png` and check:
- Captions are readable and don't overlap cards or the host's face.
- The hook is visible in the first frame.
- No card is clipped off-screen.
- Every scene looks different.
- The progress bar moves.

Then send the MP4 to the user. Try 2 template seeds before approving a template change.

In this sandbox, edge-tts needs the proxy CA. For local tests only, never in committed code, patch `certifi.where` to return `/root/.ccr/ca-bundle.crt` and pass `proxy=$HTTPS_PROXY` to `edge_tts.Communicate`.

## 6. Common fixes
| Symptom | Fix |
|---|---|
| Cairo "out of memory" | A scale or radius near 0. Skip drawing when the scale is below 0.02. |
| A voice fails ("No audio received") | The voice name isn't in `edge_tts.list_voices()`. Fix the list in `templates.py`. |
| Captions in the wrong font | The font is missing from `youtube/fonts/` or fontconfig. `render._install_fonts()` copies it, and libass uses `fontsdir`. |
| The video feels slow | Cut narration words, split long scenes, and add a card or camera change. |
| Comments say "fake" or "lie" | Make it clearer that the story is fiction. Never present invented events as true. |

## 7. The 3D room (cozy style)
`youtube/room/build_room.py` renders the room shots in Blender 4.2: `blender -b --python ... -- --samples 16 --res 540 --fps 15`. After that, `room/smooth_shots.py` upscales them and smooths them to 30 fps.

Rendering is slow on CPU, about 11 seconds per frame at 540p, so render only the shots you need (`--shots name1,name2`) and commit the MP4s. Until the shots exist, `render_cozy` falls back to `desk_wide.mp4`, which must also exist. If no shots exist at all, use `VIDEO_STYLE=comic`.
