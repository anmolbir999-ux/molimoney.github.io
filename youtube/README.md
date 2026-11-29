# YouTube Shorts bot: animated blocky-avatar stories

GitHub Actions runs `.github/workflows/youtube-short.yml` **4 times a day**. Each run:

1. **Researches keywords.** Claude uses web search to find what people are searching for in that story genre right now.
2. **Writes and storyboards a story.** Claude writes an original story of about 60 seconds, split into 10–16 scenes. Each scene lists the setting, the stick figures (their action, expression, hat, prop and speech bubble), the objects and the camera move. Claude also writes an SEO title, description, tags and hashtags, and an on-screen hook line. It reads `history.json` so it never repeats a premise.
3. **Voices each scene** with free Microsoft Edge neural voices (`edge-tts`), so the animation cuts exactly when the narration moves on.
4. **Animates it** (`animate.py`, Cairo) with chunky, blocky game-style avatars: cube heads and block limbs in 3D shading, soft shadows and a perspective floor. Every character has its own voice. It adds parallax camera moves (zoom, pan, shake), pop-in animation, scene-cut flashes, a top progress bar, and a big hook line for the first 2.5 seconds. Captions highlight each word as it is spoken.
5. **Uploads to YouTube** with the SEO metadata, marked as AI-generated (`containsSyntheticMedia`). The MP4 is also kept as a workflow download for 14 days.

**Every video uses a different random template** (`templates.py`, saved to `template.json`): caption font, size, colour, words per caption, boxed or outlined style and tilt; hook style; scene transitions (flash, zoom punch, wipe, dip to black); camera energy; progress bar; vignette and colour grade; narrator voice and speed; character voices; and sound-effect volume. Whoosh effects play on every cut, and a hit plays on the hook.

The dialogue is high-energy: big specific stakes, escalation, a re-hook every few seconds, and characters who argue and react in their own voices.

Retention tricks built in: a hook within the first 3 seconds, a new scene every 3–5 seconds, open loops, a twist at the end, and a last line that loops back to the first.

## One-time setup

### 1. Claude API key
Create a key at https://console.anthropic.com. Then go to GitHub → repo **Settings → Secrets and variables → Actions → New repository secret** and add it as `ANTHROPIC_API_KEY`.
Each video costs a few US cents in Claude usage (keyword research plus the story).

### 2. YouTube upload access
1. Go to https://console.cloud.google.com and create a project. Enable **YouTube Data API v3**.
2. Open **OAuth consent screen**. Choose "External", add yourself as a test user, then click **Publish app**. While the app stays in "Testing" mode, refresh tokens expire after 7 days.
3. Open **Credentials → Create credentials → OAuth client ID → Desktop app**, and download the JSON file.
4. On your computer, run:
   ```
   pip install google-auth-oauthlib
   python youtube/get_refresh_token.py client_secret.json
   ```
5. Add the three values it prints as GitHub secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN`.

> **Important:** Google locks videos uploaded by an unverified API project to **private**. To post publicly, submit the project for the YouTube API audit at
> https://support.google.com/youtube/contact/yt_api_form. Until it passes, the videos still upload, but they stay private.

### 3. Run it
Go to **Actions → YouTube Shorts bot → Run workflow**. Untick "Upload" if you only want to download and check the video first.
After that, it runs by itself 4 times a day. To change the times or the number of runs, edit the `cron` lines in the workflow file.
YouTube's free API quota allows about 6 uploads a day, so don't go above 6 runs.

## Options
- **Background music:** put royalty-free `.mp3` files you have the rights to in `youtube/music/`. A random one is mixed in quietly under the voice.
- **Look and feel:** settings, objects, actions and expressions are all drawn in `animate.py`. Change `STAGE_ZOOM` to make the characters bigger or smaller.
- **Privacy:** set a repository *variable* named `YT_PRIVACY` to `private` or `unlisted` (the default is `public`).
- **Genres:** edit `GENRES` in `story.py`.

## Run locally
```
pip install -r youtube/requirements.txt   # also needs ffmpeg and libcairo2-dev
cd youtube && ANTHROPIC_API_KEY=... python make_video.py --no-upload
```

## Good to know
YouTube won't monetize "mass-produced or repetitive" content. Fully templated daily uploads are at risk there, so vary the genres, voice and backgrounds over time.
