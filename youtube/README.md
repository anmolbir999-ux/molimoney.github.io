# Automatic story Shorts

Every day, GitHub Actions runs `.github/workflows/youtube-short.yml`, which:

1. **Writes a story.** Claude writes an original story of about 60 seconds, with a hook and a twist. It reads `history.json` so it doesn't repeat a premise.
2. **Records a voiceover** with free Microsoft Edge neural voices (`edge-tts`).
3. **Renders a 1080×1920 Short** with ffmpeg: a moving colour background and big captions that highlight each word as it is spoken.
4. **Uploads it to YouTube**, marked as AI-generated (`containsSyntheticMedia`), and keeps the MP4 as a workflow download for 14 days.

## One-time setup

### 1. Claude API key
Create a key at https://console.anthropic.com. Then go to GitHub → repo **Settings → Secrets and variables → Actions → New repository secret** and add it as `ANTHROPIC_API_KEY`.
Each story costs about one or two US cents.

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
Go to **Actions → Daily YouTube Short → Run workflow**. Untick "Upload" if you only want to download and check the video first.
After that, it runs by itself every day at 12:37 UTC. To change the time, edit `cron` in the workflow file.

## Options
- **Your own background footage:** put `.mp4` clips in `youtube/backgrounds/`, such as your own gameplay recordings. A random clip is used each day in place of the colour gradient.
- **Privacy:** set a repository *variable* named `YT_PRIVACY` to `private` or `unlisted` (the default is `public`).
- **Genres:** edit `GENRES` in `story.py`.

## Run locally
```
pip install -r youtube/requirements.txt   # also needs ffmpeg
cd youtube && ANTHROPIC_API_KEY=... python make_video.py --no-upload
```

## Good to know
YouTube won't monetize "mass-produced or repetitive" content. Fully templated daily uploads are at risk there, so vary the genres, voice and backgrounds over time.
