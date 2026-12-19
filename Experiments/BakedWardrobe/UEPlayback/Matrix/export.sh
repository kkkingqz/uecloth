#!/usr/bin/env bash
# Bake each successful job independently of the solver, including the first standing check.
set -eo pipefail
matrix=$(cd "$(dirname "$0")" && pwd)
for block in 2 0 1;do
  for body in B T;do
    for item in W09 W21 W30 W44 W49;do
      path="$body/block$block/$item"
      if [[ -f "$path/bake.ok" ]];then continue;fi
      until [[ -s "$path/telemetry.json" ]];do
        if [[ -s "$path/exit.json" ]] && ! grep -q '"exit": 0' "$path/exit.json";then echo "Failed $path";exit 1;fi
        sleep 15
      done
      (
        source "$matrix/env.sh" "$body"
        cd "$body"
        "$py" "$matrix/bake.py" "block$block" "$item"
      ) > "$path/bake.log" 2>&1
      touch "$path/bake.ok"
      echo "$(date -u +%FT%TZ) Baked $path"
    done
  done
done
