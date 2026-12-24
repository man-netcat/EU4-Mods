#!/bin/sh
# Run EU4 with Dynamic Tag Identity shim + your enabled mod set (dlc_load.json).
#
# Usage:
#   ./run.sh                 build (if needed) + launch
#   ./run.sh --no-build      launch only
#   ./run.sh --clear-cache   delete flag atlas cache first (after flag/TGA changes)
#   ./run.sh <eu4 args...>   extra args passed to the game
#
# The .so must live at a path without spaces (ld.so splits LD_PRELOAD on
# spaces); it is copied to ~/libdynname_core.so.
set -eu

MOD_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
# Game dir: EU4_GAME env wins, else paths.ini [paths] eu4_game, else error.
if [ -z "${EU4_GAME:-}" ]; then
  EU4_GAME=$(MOD_DIR="$MOD_DIR" python3 - <<'PY' 2>/dev/null || true
import configparser, os
cfg = configparser.ConfigParser()
cfg.read(os.path.join(os.environ["MOD_DIR"], "paths.ini"))
print(cfg.get("paths", "eu4_game", fallback="").strip())
PY
)
fi
GAME_DIR="${EU4_GAME:?set EU4_GAME env or paths.ini eu4_game}"
SO_DST="$HOME/libdynname_core.so"
CACHE_DIR="$HOME/.local/share/Paradox Interactive/Europa Universalis IV/gfx/flags"

BUILD=1
CLEAR=0
for a in "$@"; do
  case "$a" in
    --no-build) BUILD=0 ;;
    --clear-cache) CLEAR=1 ;;
  esac
done

if [ "$BUILD" = 1 ]; then
  if [ ! -f "$MOD_DIR/shim/libdynname_core.so" ] || \
     [ -n "$(find "$MOD_DIR/shim" "$MOD_DIR/../shim_common" -maxdepth 1 \( -name '*.cpp' -o -name '*.h' -o -name '*.S' -o -name build.sh \) \
         -newer "$MOD_DIR/shim/libdynname_core.so")" ]; then
    echo "building shim..."
    (cd "$MOD_DIR/shim" && ./build.sh >/dev/null)
  fi
fi

cp "$MOD_DIR/shim/libdynname_core.so" "$SO_DST"
SO2_DST="$HOME/libconsole_commands.so"
CC_SRC="$MOD_DIR/../Console-Commands/shim/libconsole_commands.so"
[ -f "$CC_SRC" ] && cp "$CC_SRC" "$SO2_DST" || SO2_DST=""

if [ "$CLEAR" = 1 ]; then
  echo "clearing flag atlas cache..."
  rm -f "$CACHE_DIR"/flagfiles.txt "$CACHE_DIR"/flagfilescolor.txt "$CACHE_DIR"/flagfiles_*.tga
fi

if pgrep -x eu4 >/dev/null 2>&1; then
  echo "eu4 already running, quit it first"
  exit 1
fi

# Ensure the data mod is in the enabled set (launcher/Irony may drop it).
python3 - <<'PY'
import json, os, shutil
p = os.path.expanduser("~/.local/share/Paradox Interactive/Europa Universalis IV/dlc_load.json")
try:
    d = json.load(open(p))
except Exception:
    d = {}
mods = d.setdefault("enabled_mods", [])
if "mod/Dynamic Tag Identity.mod" not in mods:
    shutil.copy(p, p + ".bak")
    mods.append("mod/Dynamic Tag Identity.mod")
    json.dump(d, open(p, "w"), indent=1)
    print("added Dynamic Tag Identity to enabled mods")
else:
    print("Dynamic Tag Identity already enabled")
PY

echo "launching EU4 with dynname-core (mods from dlc_load.json)..."
cd "$GAME_DIR"
if [ -n "$SO2_DST" ]; then
  LD_PRELOAD="$SO_DST:$SO2_DST" exec ./eu4 "$@"
else
  LD_PRELOAD="$SO_DST" exec ./eu4 "$@"
fi
