#!/data/data/com.termux/files/usr/bin/bash
# Make (and upload) one Short. Called by cron 4x a day, by the widget, or by hand.
APP_DIR="$HOME/shorts-bot"
LOG="$HOME/shorts_bot.log"
LOCK="$HOME/.shorts_bot.lock"

exec >>"$LOG" 2>&1
echo "===== $(date) ====="

# one run at a time
if ! mkdir "$LOCK" 2>/dev/null; then
  echo "Another run is still going; skipping."
  exit 0
fi
trap 'rmdir "$LOCK"; termux-wake-unlock' EXIT
termux-wake-lock   # keep the CPU awake while rendering

# shellcheck disable=SC1090
source "$HOME/.shorts_bot.env"
export PATH="/data/data/com.termux/files/usr/bin:$PATH"

cd "$APP_DIR" && git pull --ff-only --quiet || echo "git pull failed; using the code already on the phone"
cd "$APP_DIR/youtube" || exit 1

if python make_video.py; then
  latest="$(ls -td output/*/ | head -1)"
  mkdir -p "$HOME/storage/movies/Shorts" 2>/dev/null && cp "$latest/short.mp4" "$HOME/storage/movies/Shorts/$(basename "$latest").mp4" 2>/dev/null
  title="$(python -c "import json,sys; print(json.load(open('$latest/story.json'))['title'])" 2>/dev/null)"
  url="$(python -c "import json; print(json.load(open('$latest/upload.json'))['url'])" 2>/dev/null || echo "not uploaded")"
  termux-notification --id shorts-bot --title "Short ready ✅" --content "$title  $url"
  # keep only the last 10 runs to save space
  ls -td output/*/ | tail -n +11 | xargs -r rm -rf
else
  termux-notification --id shorts-bot --title "Short failed ❌" --content "See ~/shorts_bot.log"
fi
