#!/usr/bin/env bash
DIR="$HOME/Pictures/Wallpapers"
STATE="$HOME/.cache/current-wallpaper"

set_wall() {
  pkill swaybg
  setsid -f swaybg -i "$1" -m fill
  echo "$1" > "$STATE"
}

# on login: re-apply the last wallpaper you picked
if [ "$1" = "--restore" ]; then
  [ -f "$STATE" ] && [ -f "$(cat "$STATE")" ] && set_wall "$(cat "$STATE")"
  exit 0
fi

choice=$(
  find "$DIR" -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' \) | sort |
  while read -r f; do
    printf '%s\0icon\x1f%s\n' "${f#"$DIR"/}" "$f"
  done |
  rofi -dmenu -i -show-icons -p "Wallpaper" \
    -theme "$HOME/.config/rofi/wallpaper.rasi" \
    -kb-row-up "Up,Left,Control+p" \
    -kb-row-down "Down,Right,Control+n" \
    -kb-move-char-back "Control+b" \
    -kb-move-char-forward "Control+f"
)

[ -z "$choice" ] && exit 0
set_wall "$DIR/$choice"