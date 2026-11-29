# YouTube Shorts bot: animated story Shorts

GitHub Actions runs `.github/workflows/youtube-short.yml` **4 times a day**. Each run:

1. **Researches keywords.** Claude searches the web for what people are searching for right now.
2. **Picks a premise.** Claude pitches 6 premises and scores each one for curiosity, surprise, stakes and novelty. The code keeps the best one.
3. **Writes the story to a retention playbook,** based on how curiosity, dopamine and attention work (see [RETENTION.md](RETENTION.md)). It uses a hook in the first second, broken expectations, open loops, rising stakes, re-hooks and a twist that loops back to the start. The delivery is high energy, and the characters speak their own lines.
4. **Edits for retention.** A second Claude pass cuts anything a viewer would swipe away on.
5. **Animates it in comic-book style** (`comic.py`): ink-outlined, cel-shaded characters, halftone dots, speed lines, panels that slam in, close-up panels partway through each scene, onomatopoeia starbursts and comic speech bubbles.
6. **Voices it.** There's a narrator plus a different voice for each character, with whooshes on every cut and hits on the big moments.
7. **Uploads it** with SEO metadata, marked as AI-generated.

**Every video uses a different random template** (`templates.py`, saved to `template.json`): caption size, colour and style; hook style; camera energy; progress bar; colour grade; voices; and sound-effect volume.

Comic font: [Bangers](fonts/OFL-Bangers.txt), under the SIL Open Font License.

## Control page: make and post videos whenever you want
Open **`https://anmolbir999-ux.github.io/molimoney.github.io/shorts/`** on your phone. GitHub Pages must be on: repo **Settings → Pages → Deploy from branch → main / (root)**.
1. Create a **fine-grained GitHub token** limited to this repo, with **Actions: Read and write** and **Contents: Read-only**. Paste it once; it stays only in your browser.
2. Pick **how many** videos (1–6) and a **style** (Mix, Comic or Real footage), then tap **Make videos**.
3. The page shows each run's progress and a list of every posted video, with links.

## Optional upgrades (add as repository secrets)
- **`PEXELS_API_KEY`** (free from pexels.com/api) turns on the **real stock-footage** style. In Mix mode, the bot alternates comic and footage videos.
- **`ELEVENLABS_API_KEY`** (paid) switches to very realistic ElevenLabs voices. Pick your own voices with a repository variable `ELEVENLABS_VOICES` = `narratorId,characterId1,characterId2`. Without it, the bot uses Microsoft's most natural free voices at a natural pace.

## One-time setup

### 1. Claude API key
Create a key at https://console.anthropic.com. Then go to GitHub → repo **Settings → Secrets and variables → Actions → New repository secret** and add it as `ANTHROPIC_API_KEY`.
Each video makes 4 Claude calls (research, pitches, story, edit), which comes to roughly 10–25 US cents.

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
- **Look and feel:** characters and panels are drawn in `comic.py`, and settings and objects in `animate.py`.
- **Privacy:** set a repository *variable* named `YT_PRIVACY` to `private` or `unlisted` (the default is `public`).
- **Genres:** edit `GENRES` in `story.py`.

## Run locally
```
pip install -r youtube/requirements.txt   # also needs ffmpeg, libcairo2-dev and fonts-comic-neue
cd youtube && ANTHROPIC_API_KEY=... python make_video.py --no-upload
```

## Good to know
YouTube won't monetize "mass-produced or repetitive" content. Fully templated daily uploads are at risk there, so vary the genres, voice and backgrounds over time.

## Run it on your Android phone (optional)
Instead of using GitHub Actions, the bot can run on your phone with [Termux](https://github.com/termux/termux-app).
1. Install **Termux**, **Termux:API**, **Termux:Boot** and **Termux:Widget** from F-Droid. Don't use the Play Store versions; they're outdated.
2. Open Termux and run:
   ```
   curl -fsSLO https://raw.githubusercontent.com/anmolbir999-ux/molimoney.github.io/main/youtube/termux/setup_termux.sh
   bash setup_termux.sh
   ```
   The script installs everything, asks for your keys (stored only on the phone), schedules 4 videos a day, starts the scheduler again after a reboot, and adds a **Make Short** home-screen button. The first install compiles some packages and can take 20–40 minutes.
3. Open Termux:Boot once. Set Termux's battery setting to **Unrestricted**.
4. Disable the GitHub Actions workflow so the two schedules don't double-post.

Videos are copied to `Movies/Shorts`, the log is at `~/shorts_bot.log`, and you get a notification after each run. Rendering on a phone is slower and uses battery, so keep the phone charging.
