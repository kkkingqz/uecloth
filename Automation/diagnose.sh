#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/ue-env.sh
mkdir -p Artifacts/G0-01
exec > >(tee "Artifacts/G0-01/environment-$(date -u +%Y%m%dT%H%M%S%NZ).txt") 2>&1
date -u
uname -smr
grep PRETTY_NAME /etc/os-release
LC_ALL=C lscpu | grep -E '^Model name:|^CPU\(s\):'
free -h
df -h .
git --version
git rev-parse --verify HEAD 2>/dev/null || echo 'No commit yet'
git status --short
bin="$UE_ROOT/Engine/Binaries/Linux"
cat "$bin/UnrealEditor.version"
echo
sha256sum "$bin/UnrealEditor" "$bin/libUnrealEditor-Core.so" "$bin/libUnrealEditor-Engine.so"
for f in Linux/Build.sh RunUAT.sh; do test -x "$UE_ROOT/Engine/Build/BatchFiles/$f"; done
test -x "$bin/UnrealEditor"
ldd "$bin/libUnrealEditor-MeshUtilities.so" | grep -E 'not found|embree|libtbb' || true
if [[ ! -x "$bin/UnrealPak" ]]; then echo 'UnrealPak has not been built yet'; fi
if ! nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv; then echo 'NVIDIA unavailable in this session'; fi
env -u DISPLAY -u WAYLAND_DISPLAY vulkaninfo --summary 2>&1 | grep -E 'ERROR|deviceName|deviceType|driverName' || true
