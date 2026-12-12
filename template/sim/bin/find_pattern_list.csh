#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
find "$root/sim/pattern" -mindepth 2 -maxdepth 2 -name ptn.sv -print | while IFS= read -r p; do basename "$(dirname "$p")"; done | sort
