#!/usr/bin/env bash
# One-command refresh of release dates and events from the running emulator.
#   tools/android/refresh-events.sh   pull, unpack, export, import into src/data/generated/
# Needs the running emulator with the Global client; open the game once and visit the lobby first.
# CN is optional: without an installed CN client the CN dates and version of the last run are kept.
set -euo pipefail
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$TOOLS/../.." && pwd)"
DATA="${ANDROID_DATA_DIR:-$HOME/Downloads/Sites/android}"
RUN="$TOOLS/run.sh"
DATE="$(date +%Y%m%d)"
D="out/emu_pull/$DATE"
X="${D}_plain"

step() { printf '\n==> %s\n' "$*"; }

step "1/5 emulator status and version"
status="$("$RUN" emu_status.py)"
echo "$status" | grep -E '^\[|versionName' || { echo "emulator not reachable" >&2; exit 1; }
cn_version="$(echo "$status" | awk '/^\[/{f=/^\[cn\]/} f&&/versionName=/{sub(/.*versionName=/,""); print; exit}')"

step "2/5 pull -> $D"
[[ -e "$DATA/$D" ]] && { echo "$DATA/$D exists, remove it or run again tomorrow" >&2; exit 1; }
"$RUN" emu_status.py --pull --out "$D" | tail -4
# emu_status nests the files as <label>/files/; the other scripts expect <label>/
for label in global cn; do
  if [[ -d "$DATA/$D/$label/files" ]]; then
    mv "$DATA/$D/$label/files" "$DATA/$D/$label.tmp" && rmdir "$DATA/$D/$label" && mv "$DATA/$D/$label.tmp" "$DATA/$D/$label"
  fi
done
global_version="v$(ls "$DATA/$D/global/download" | grep -E '^[0-9]+$' | sort -n | tail -1)"
cn_args=()
if [[ -d "$DATA/$D/cn" ]]; then
  [[ -n "$cn_version" ]] || { echo "CN pulled but version not found" >&2; exit 1; }
  cn_args=(--cn "$X/x_cn" --client-cn "$cn_version")
  echo "Global $global_version, CN $cn_version"
else
  echo "Global $global_version, CN not installed (keeping previous CN data)"
fi

step "3/5 unpack config"
"$RUN" unpack_config.py "$D/global" | tail -1
if ((${#cn_args[@]})); then "$RUN" unpack_config.py "$D/cn" | tail -1; fi

step "4/5 export"
"$RUN" export_hero_releases.py --global "$X/x_global" --client-global "$global_version" ${cn_args[@]+"${cn_args[@]}"} | head -1
"$RUN" export_events.py --global "$X/x_global" --heroes out/site_data/hero_releases.json | head -1

step "5/5 import and validate"
cd "$REPO"
npm run --silent import:game-data
echo
git status --short src/data/generated
git diff --stat -- src/data/generated
echo
echo "Next: read the warnings above, npm run build, commit src/data/generated/."
