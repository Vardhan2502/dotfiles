#!/usr/bin/env bash
THEME="$HOME/.config/rofi/power.rasi"

choice=$(printf "Sleep\nReboot\nShutdown\nLog out\n" | rofi -dmenu -i -no-custom -p "Power" -theme "$THEME")

confirm() {
  [ "$(printf "No\nYes\n" | rofi -dmenu -i -no-custom -p "$1?" -theme "$THEME")" = "Yes" ]
}

case "$choice" in
  "Sleep")    systemctl suspend ;;
  "Reboot")   confirm "Reboot"   && systemctl reboot ;;
  "Shutdown") confirm "Shutdown" && systemctl poweroff ;;
  "Log out")  confirm "Log out"  && loginctl terminate-user "$USER" ;;
esac