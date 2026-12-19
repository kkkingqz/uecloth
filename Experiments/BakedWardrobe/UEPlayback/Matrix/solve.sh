#!/usr/bin/env bash
# Start from the matrix result directory. One Vellum solver at a time.
set -eo pipefail
matrix=$(cd "$(dirname "$0")" && pwd)
for block in 2 0 1;do
  for body in B T;do
    for item in W09 W21 W30 W44 W49;do
      path="$body/block$block/$item"
      if [[ -s "$path/trajectory.npz" && -s "$path/telemetry.json" ]];then continue;fi
      if [[ -d "$path" ]];then echo "Incomplete $path";exit 1;fi
      echo "$(date -u +%FT%TZ) Start $path"
      (
        source "$matrix/env.sh" "$body"
        cd "$body/block$block"
        test -f targets.npz
        python3 -u "$v/launch.py" "$item" --threads 16
      )
      echo "$(date -u +%FT%TZ) Done $path"
    done
  done
done
