#!/usr/bin/env bash
set -euo pipefail
# Local copy of the placement tool. Preserve draped details by skipping guide smoothing.
sed 's/if(pass<300 \&\& pass%2==0)/if(false)/' Automation/shirt-placement.cpp > "$1/finish.cpp"
grep -q 'if(false)' "$1/finish.cpp"
g++ -O3 -std=c++17 -fPIC -shared -IAutomation "$1/finish.cpp" -o "$1/finish.so"
