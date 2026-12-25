#!/usr/bin/env bash
if eww active-windows | grep -q lyrics; then
  eww close lyrics
  pgrep -x waybar >/dev/null || setsid -f waybar >/dev/null 2>&1
else
  pkill -x waybar
  sleep 0.15
  eww open lyrics
fi