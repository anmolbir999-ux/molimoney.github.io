# YouTube Shorts bot: animated story Shorts

GitHub Actions runs `.github/workflows/youtube-short.yml` **4 times a day**. Each run:

1. **Researches keywords.** Claude searches the web for what people are searching for right now.
2. **Picks a premise.** Claude pitches 6 premises and scores each one for curiosity, surprise, stakes and novelty. The code keeps the best one.
3. **Writes the story to a retention playbook,** based on how curiosity, dopamine and attention work (see [RETENTION.md](RETENTION.md)). It uses a hook in the first second, broken expectations, open loops, rising stakes, re-hooks and a twist that loops back to the start. The delivery is high energy, and the characters speak their own lines.
4. **Edits for retention.** A second Claude pass cuts anything a viewer would swipe away on.
5. **Animates it.** There are two styles, chosen with the repository variable `VIDEO_STYLE`:
   - **`cozy` (default): a cozy 3D room with pop-up story cards.** The background is a warm, Blender-rendered desk room (`room/`). The story is shown through UI cards that pop up over it (`cozy.py`): phone chats with typing dots, social posts, notifications, sticky notes, documents with rubber stamps, count-up number cards, price tags and searches that type themselves. A cartoon narrator with round glasses reacts in the corner.
   - **`comic`: comic-book panels** (`comic.py`). Ink-outlined characters, halftone dots, speed lines, slam-in panels and onomatopoeia.
6. **Voices it.** There's a narrator plus a different voice for each character, with whooshes on every cut and hits on the big moments.
7. **Uploads it** with SEO metadata, marked as AI-generated.

**Every video uses a different random template** (`templates.py`, saved to `template.json`): caption size, colour and style; hook style; camera energy; progress bar; colour grade; voices; and sound-effect volume.

## The 3D room
`room/build_room.py` builds the room in Blender and renders 10 camera shots into `room/shots/*.mp4`: desk_wide, laptop, phone_desk, bookshelf, door, lamp_corner, room_overview, window_light, poster_wall and desk_topdown. They're rendered once and committed. Each video cuts, reverses and re-times them to fit its scenes. To change the room or add shots, edit the script and run:
```
blender -b --python youtube/room/build_room.py -- --samples 16 --res 540 --fps 15 --seconds 4
python youtube/room/smooth_shots.py      # upscale to 1080x1920 and smooth to 30 fps
```

Fonts: [Poppins](fonts/OFL-Poppins.txt), [Caveat](fonts/OFL-Caveat.txt) and [Bangers](fonts/OFL-Bangers.txt), all under the SIL Open Font License.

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
