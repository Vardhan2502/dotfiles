#!/usr/bin/env bash
DIR="$HOME/Pictures/Wallpapers"
STATE="$HOME/.cache/current-wallpaper"
LOCK_STATE="$HOME/.cache/current-lock-wallpaper"
LOCK_BG="/usr/share/sddm/themes/pill-login/background.jpg"
LOCK_MIRROR="$HOME/pill-login/background.jpg"

set_wall() {
  pkill swaybg
  setsid -f swaybg -i "$1" -m fill
  echo "$1" > "$STATE"
}

set_lock() {
  local src="$1"
  local tmp
  tmp="$(mktemp --suffix=.jpg)"
  trap 'rm -f "$tmp"; trap - RETURN' RETURN

  case "${src,,}" in
    *.jpg|*.jpeg)
      cp -f "$src" "$tmp"
      ;;
    *)
      if command -v magick >/dev/null 2>&1; then
        magick "$src" -quality 95 "$tmp" || {
          notify-send -u critical "Wallpaper" "Failed to convert image to JPEG"
          return 1
        }
      else
        notify-send -u critical "Wallpaper" "ImageMagick (magick) is required for non-JPEG lock screen wallpapers"
        return 1
      fi
      ;;
  esac
  chmod 644 "$tmp"

  if [ -w "$LOCK_BG" ]; then
    cat "$tmp" > "$LOCK_BG" || {
      notify-send -u critical "Wallpaper" "Failed to update lock screen wallpaper"
      return 1
    }
  elif command -v pkexec >/dev/null 2>&1 && pgrep -af 'polkit.*agent' >/dev/null 2>&1; then
    if ! pkexec install -m 644 "$tmp" "$LOCK_BG"; then
      notify-send -u normal "Wallpaper" "Lock screen update cancelled"
      return 1
    fi
  else
    notify-send -u critical "Wallpaper" "Permission needed for $LOCK_BG. Run once: sudo chown $USER:$USER $LOCK_BG"
    return 1
  fi

  if [ -d "$(dirname "$LOCK_MIRROR")" ] && [ -w "$(dirname "$LOCK_MIRROR")" ]; then
    cp -f "$tmp" "$LOCK_MIRROR" 2>/dev/null || true
  fi
  echo "$src" > "$LOCK_STATE"
  notify-send "Wallpaper" "Lock screen updated"
}

# on login: re-apply the last wallpaper you picked
if [ "$1" = "--restore" ]; then
  [ -f "$STATE" ] && [ -f "$(cat "$STATE")" ] && set_wall "$(cat "$STATE")"
  exit 0
fi

# Single menu: pick wallpaper + click/press Home screen (Enter/Alt+1), Lock screen (Alt+2), or Both (Alt+3)
current=""
[ -f "$STATE" ] && current="$(cat "$STATE")"

mapfile -t files < <(
  find "$DIR" -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.webp' \) | sort
)

selected_row=0
for i in "${!files[@]}"; do
  if [ "${files[$i]}" = "$current" ]; then
    selected_row=$i
    break
  fi
done

choice=$(
  for f in "${files[@]}"; do
    printf '%s\0icon\x1f%s\n' "${f#"$DIR"/}" "$f"
  done |
  rofi -dmenu -i -show-icons -p "Wallpaper" \
    -selected-row "$selected_row" \
    -theme "$HOME/.config/rofi/wallpaper.rasi" \
    -kb-row-up "Up,Left,Control+p" \
    -kb-row-down "Down,Right,Control+n" \
    -kb-move-char-back "Control+b" \
    -kb-move-char-forward "Control+f" \
    -kb-custom-1 "Alt+1" \
    -kb-custom-2 "Alt+2" \
    -kb-custom-3 "Alt+3"
)
rc=$?

[ -z "$choice" ] && exit 0
selected="$DIR/$choice"

case "$rc" in
  0|10) set_wall "$selected" ;;
  11)   set_lock "$selected" ;;
  12)
    set_wall "$selected"
    set_lock "$selected"
    ;;
esac
