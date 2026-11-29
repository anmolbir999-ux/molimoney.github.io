#!/data/data/com.termux/files/usr/bin/bash
# Home-screen button (Termux:Widget): make and upload a Short right now.
termux-toast "Making a Short… you'll get a notification when it's done"
nohup "$HOME/shorts-bot/youtube/termux/run_bot.sh" >/dev/null 2>&1 &
