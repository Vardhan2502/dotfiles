#!/usr/bin/env bash
eww open splash
# wait until the bar and wallpaper are up (12 s at most), then give them a moment to draw
for i in $(seq 1 48); do
  if pgrep -x waybar >/dev/null && pgrep -x swaybg >/dev/null; then break; fi
  sleep 0.25
done
sleep 1
eww close splash
