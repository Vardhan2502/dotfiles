#!/usr/bin/env bash
PL=""
pick() {
  PL=""
  for p in $(playerctl -l 2>/dev/null | grep -Ei 'firefox|zen'); do
    if [ "$(playerctl -p "$p" status 2>/dev/null)" = "Playing" ]; then PL="$p"; return; fi
    [ -z "$PL" ] && PL="$p"
  done
}
pc() { [ -n "$PL" ] && playerctl -p "$PL" "$@"; }
pick

case "$1" in
  title)
    t=$(pc metadata xesam:title 2>/dev/null)
    echo "${t:-Press play to start}" ;;
  artist)
    pc metadata xesam:artist 2>/dev/null ;;
  album)
    pc metadata xesam:album 2>/dev/null ;;
  icon)
    if [ "$(pc status 2>/dev/null)" = "Playing" ]; then echo "⏸"; else echo "▶"; fi ;;
  art)
    url=$(pc metadata mpris:artUrl 2>/dev/null)
    fallback="$HOME/.local/share/icons/music.png"
    case "$url" in
      "") echo "$fallback" ;;
      file://*) echo "${url#file://}" ;;
      *)
        f="/tmp/am-art-$(echo "$url" | md5sum | cut -c1-8).jpg"
        [ -s "$f" ] || curl -s -L -o "$f" "$url"
        if [ -s "$f" ]; then echo "$f"; else echo "$fallback"; fi ;;
    esac ;;
  progress)
    pos=$(pc position 2>/dev/null || echo 0)
    len=$(pc metadata mpris:length 2>/dev/null || echo 0)
    awk -v p="$pos" -v l="$len" 'BEGIN{ if (l>0) printf "%d", (p/(l/1000000))*100; else print 0 }' ;;
  elapsed)
    pos=$(pc position 2>/dev/null || echo 0)
    awk -v p="$pos" 'BEGIN{ printf "%d:%02d", p/60, p%60 }' ;;
  total)
    len=$(pc metadata mpris:length 2>/dev/null || echo 0)
    awk -v l="$len" 'BEGIN{ s=l/1000000; printf "%d:%02d", s/60, s%60 }' ;;
  seek)
    len=$(pc metadata mpris:length 2>/dev/null || echo 0)
    s=$(awk -v l="$len" -v v="$2" 'BEGIN{ printf "%.1f", (l/1000000)*(v/100) }')
    pc position "$s" ;;
  prev) pc previous ;;
  next) pc next ;;
  toggle)
    if [ -n "$PL" ]; then
      pc play-pause
    else
      setsid -f zen-browser https://music.apple.com >/dev/null 2>&1
    fi ;;
esac