#!/usr/bin/env bash
notified=0
bat=$(ls -d /sys/class/power_supply/BAT* | head -1)

while sleep 60; do
  cap=$(cat "$bat/capacity")
  status=$(cat "$bat/status")

  if [ "$status" = "Discharging" ] && [ "$cap" -le 20 ]; then
    if [ "$notified" -eq 0 ]; then
      notify-send -u critical "Battery low" "${cap}% remaining. Plug in the charger."
      notified=1
    fi
  else
    notified=0
  fi
done
