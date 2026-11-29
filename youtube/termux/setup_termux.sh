#!/data/data/com.termux/files/usr/bin/bash
# One-time setup to run the Shorts bot on an Android phone with Termux.
#
# Before running this, install these from F-Droid (not the Play Store):
#   Termux, Termux:API, Termux:Boot, Termux:Widget
# Then open Termux and run:
#   curl -fsSLO https://raw.githubusercontent.com/anmolbir999-ux/molimoney.github.io/main/youtube/termux/setup_termux.sh
#   bash setup_termux.sh
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/anmolbir999-ux/molimoney.github.io.git}"
BRANCH="${BRANCH:-main}"
APP_DIR="$HOME/shorts-bot"
ENV_FILE="$HOME/.shorts_bot.env"

say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

say "1/7 Allow storage access (for saving videos to your phone's Movies folder)"
termux-setup-storage || true

say "2/7 Install system packages (this can take 10+ minutes the first time)"
pkg update -y
pkg install -y python git ffmpeg libcairo pkg-config clang make ninja binutils rust \
  fontconfig ttf-dejavu freetype libffi openssl procps cronie termux-services termux-api

say "3/7 Download the bot"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch origin "$BRANCH" && git -C "$APP_DIR" checkout "$BRANCH" && git -C "$APP_DIR" pull --ff-only
else
  git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

say "4/7 Install Python packages (Rust-based ones compile on the phone: be patient)"
# Rust packages (pydantic-core, jiter) need to know the Android API level to build.
export ANDROID_API_LEVEL="$(getprop ro.build.version.sdk)"
pip install wheel setuptools   # (Termux forbids upgrading pip itself)
pip install -r "$APP_DIR/youtube/requirements.txt"
python - <<'EOF'
import anthropic, cairo, edge_tts, googleapiclient, pydantic
print("Python packages OK")
EOF

say "5/7 Save your keys (stored only on this phone, in $ENV_FILE)"
if [ ! -f "$ENV_FILE" ]; then
  read -r -s -p "Anthropic API key: " AK; echo
  read -r -p "YouTube client ID (leave empty to skip uploads): " YCI
  read -r -s -p "YouTube client secret: " YCS; echo
  read -r -s -p "YouTube refresh token: " YRT; echo
  read -r -p "Upload as public, unlisted or private? [public]: " YP
  umask 077
  cat > "$ENV_FILE" <<EOF
export ANTHROPIC_API_KEY='${AK}'
export YT_CLIENT_ID='${YCI}'
export YT_CLIENT_SECRET='${YCS}'
export YT_REFRESH_TOKEN='${YRT}'
export YT_PRIVACY='${YP:-public}'
EOF
  chmod 600 "$ENV_FILE"
else
  echo "Keeping existing $ENV_FILE (delete it and re-run to change keys)"
fi

say "6/7 Schedule 4 videos a day, start the scheduler on boot, add a home-screen button"
chmod +x "$APP_DIR/youtube/termux/"*.sh
# 4:07, 10:07, 16:07, 22:07 in the phone's own time zone
( crontab -l 2>/dev/null | grep -v 'shorts-bot' || true
  echo "7 4,10,16,22 * * * $APP_DIR/youtube/termux/run_bot.sh # shorts-bot" ) | crontab -
mkdir -p "$HOME/.termux/boot" "$HOME/.shortcuts"
cp "$APP_DIR/youtube/termux/boot_start.sh" "$HOME/.termux/boot/start-shorts-bot"
cp "$APP_DIR/youtube/termux/make_short_now.sh" "$HOME/.shortcuts/Make Short"
chmod +x "$HOME/.termux/boot/start-shorts-bot" "$HOME/.shortcuts/Make Short"
pgrep -x crond >/dev/null || crond

say "7/7 Done!"
cat <<EOF

The bot will make and upload a Short 4 times a day while the phone is on.
  - Make one right now:  bash $APP_DIR/youtube/termux/run_bot.sh
  - Or add the "Make Short" widget to your home screen (Termux:Widget).
  - Log file:            ~/shorts_bot.log
  - Videos are copied to your phone's Movies/Shorts folder.

IMPORTANT
  1. Open Termux:Boot once so it can start the scheduler after a reboot.
  2. Settings > Apps > Termux > Battery > "Unrestricted" (or Android may stop it).
  3. Don't run the GitHub Actions schedule at the same time, or you'll post double:
     on GitHub, go to Actions > YouTube Shorts bot > "..." > Disable workflow.
EOF
