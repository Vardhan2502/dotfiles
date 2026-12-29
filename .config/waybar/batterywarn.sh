#!/usr/bin/env bash
notified=0
for b in /sys/class/power_supply/BAT*; do
  bat="$b"
  break
done
[ -n "$bat" ] || exit 0

while sleep 60; do
  read -r cap < "$bat/capacity" || continue
  read -r status < "$bat/status" || continue

  if [ "$status" = "Discharging" ] && [ "$cap" -le 20 ]; then
    if [ "$notified" -eq 0 ]; then
      notify-send -u critical "Battery low" "${cap}% remaining. Plug in the charger."
      notified=1
    fi
  else
    notified=0
  fi
done
