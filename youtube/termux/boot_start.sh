#!/data/data/com.termux/files/usr/bin/bash
# Runs at phone startup (via Termux:Boot) so the 4-a-day schedule survives reboots.
termux-wake-lock
pgrep -x crond >/dev/null || crond
