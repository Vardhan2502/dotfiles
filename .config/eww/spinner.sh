#!/usr/bin/env bash
frames=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏)
echo "${frames[$(( $(date +%s%N) / 100000000 % 10 ))]}"
