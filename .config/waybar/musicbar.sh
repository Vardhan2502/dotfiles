#!/usr/bin/env bash
WIDTH=26                 # characters shown at once
SEP="   ·   "            # gap between the end and the restart of a scrolling title

pick() {
  PL=""
  for p in $(playerctl -l 2>/dev/null | grep -Ei 'firefox|zen'); do
    if [ "$(playerctl -p "$p" status 2>/dev/null)" = "Playing" ]; then PL="$p"; return; fi
    [ -z "$PL" ] && PL="$p"
  done
}
pc() { [ -n "$PL" ] && playerctl -p "$PL" "$@"; }

# prints nothing when no song is loaded, which hides the module
active() {
  pick
  st=$(pc status 2>/dev/null)
  t=$(pc metadata xesam:title 2>/dev/null)
  [ -n "$st" ] && [ "$st" != "Stopped" ] && [ -n "$t" ]
}

case "$1" in
  prev)   pick; pc previous ;;
  next)   pick; pc next ;;
  toggle)
    pick
    if [ -n "$PL" ]; then
      pc play-pause
    else
      setsid -f zen-browser https://music.apple.com >/dev/null 2>&1
    fi ;;
  open)
    pick
    t=$(pc metadata xesam:title 2>/dev/null)
    info=$(hyprctl clients -j | jq -r --arg t "$t" '
      [ .[] | select(.class | test("zen|firefox"; "i")) ]
      | (map(select(.title | test("Apple Music"; "i")))
         + map(select($t != "" and (.title | contains($t))))
         + .)
      | first | "\(.address) \(.workspace.id)"' 2>/dev/null)
    addr=${info%% *}
    ws=${info##* }
    if [ -z "$addr" ] || [ "$addr" = "null" ]; then
      notify-send "Music" "No browser window found"
      exit 0
    fi
    hyprctl dispatch "hl.dsp.focus({ workspace = $ws })" >/dev/null 2>&1
    hyprctl dispatch "hl.dsp.focus({ window = \"address:$addr\" })" >/dev/null 2>&1 ;;
  btn)
    if ! active; then echo ""; exit 0; fi
    case "$2" in
      prev) printf '\xef\x81\x88\n' ;;
      next) printf '\xef\x81\x91\n' ;;
      play) if [ "$st" = "Playing" ]; then printf '\xef\x81\x8c\n'; else printf '\xef\x81\x8b\n'; fi ;;
    esac ;;
  title)
    pos=0; tick=0; text=""
    while true; do
      if [ $((tick % 4)) -eq 0 ]; then        # refresh about once a second
        if active; then
          new="$t"
          a=$(pc metadata xesam:artist 2>/dev/null)
          [ -n "$a" ] && new="$t - $a"
        else
          new=""
        fi
        if [ "$new" != "$text" ]; then text="$new"; pos=0; fi
      fi
      len=${#text}
      if [ "$len" -eq 0 ]; then
        echo ""
      elif [ "$len" -le "$WIDTH" ]; then
        echo "$text"                           # short titles stay still
      else
        loop="$text$SEP$text"
        echo "${loop:$pos:$WIDTH}"
        pos=$(( (pos + 1) % (len + ${#SEP}) ))
      fi
      tick=$((tick + 1))
      sleep 0.25
    done ;;
esac