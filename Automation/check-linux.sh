#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
log="$PWD/../TRP-check-$(date -u +%Y%m%dT%H%M%S%NZ).log"
echo "$log"
timeout --kill-after=15s "${TRP_TIMEOUT:-180s}" ./TRP.sh \
    -TRPSmoke -stdout -FullStdOutLogOutput -unattended -nosound -windowed "$@" \
    2>&1 | tee "$log"
grep -Fq "TRP_DROP_PLUGIN_READY" "$log"
grep -Fq 'TRP_SMOKE_READY map=Entry' "$log"
grep -Fq 'LogExit: Exiting.' "$log"
if grep -E '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$log"; then
    exit 1
fi
echo 'TRP check passed'
