#!/usr/bin/env bash
url=$(playerctl -p chromium,chrome metadata mpris:artUrl 2>/dev/null)
f=/tmp/am-art.jpg
if [ -n "$url" ] && [ "$url" != "$(cat /tmp/am-art.url 2>/dev/null)" ]; then
  curl -s -o "$f" "$url" && echo "$url" > /tmp/am-art.url
fi
echo "$f"