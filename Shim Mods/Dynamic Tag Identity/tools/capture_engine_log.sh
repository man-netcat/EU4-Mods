#!/bin/sh
# Ask the real game: start EU4 at each bookmark, record the flag and name of
# every living country on the first day in tests/engine_picks/<bookmark>.tsv,
# and compare them with the simulator.
#
# Usage: tools/capture_engine_log.sh [bookmark ...]     (all twelve without one)
#        JOBS=2 (default) games at once; each needs about 3 GB and 2-5 minutes.
#        CAP_SAVE=1 also writes a save game, which lists every country's
#        government, reforms, rank and ideas.
#
# Nothing appears on screen and nothing of yours is touched: the game runs on a
# virtual display (xvfb-run), without network, in a sandbox (bwrap) where
# everything is read-only and an empty folder stands in for EU4's user folder.
# Only Historical European Tags and Dynamic Tag Identity are enabled. The logs
# stay in the temporary folder that is printed at the end.
set -eu
MOD=$(cd "$(dirname "$0")/.." && pwd -P)
: "${EU4_GAME:=$(sed -n 's/^eu4_game *= *//p' "$MOD/paths.ini")}"
for tool in xvfb-run bwrap g++; do command -v $tool >/dev/null || { echo "needs $tool" >&2; exit 1; }; done

MAP_OPTIONS="draw_terrain draw_water draw_borders draw_trees draw_rivers draw_lakes draw_postfx draw_sky
    draw_bloom draw_tooltips draw_hires_terrain draw_citysprawl draw_shadows draw_reflections
    draw_ambient_objects draw_particles moving_units minimap_units draw_terrain_in_uncolonized
    draw_state_borders use_compact_battle_result"

if [ "${1:-}" = --one ]; then # bookmark, date: called below
    user=$(getent passwd "$(id -u)" | cut -d: -f6)"/.local/share/Paradox Interactive/Europa Universalis IV"
    for try in 1 2 3; do # now and then the game quits while it loads
        run="$WORK/$2.$try"
        mkdir -p "$run/home" "$run/user/mod"
        printf '{"disabled_dlcs":[],"enabled_mods":["mod/Historical European Tags.mod","mod/Dynamic Tag Identity.mod"]}' \
            > "$run/user/dlc_load.json"
        { # the processor draws everything here, so as little as possible
            echo 'force_pow2_textures=no language="l_english"'
            echo 'graphics={ size={ x=1280 y=720 } min_gui={ x=1280 y=720 } fullScreen=no borderless=no'
            echo 'shadows=no shadowSize=512 multi_sampling=0 maxanisotropy=0 vsync=no }'
            echo "mapRenderingOptions={ $(printf '%s=no ' $MAP_OPTIONS)}"
        } > "$run/user/settings.txt"
        xvfb-run -a -s "-screen 0 1280x720x24" timeout 900 bwrap --unshare-net --die-with-parent \
            --ro-bind / / --dev-bind /dev /dev --proc /proc --bind "$run" "$run" \
            --bind "$run/user" "$user" --ro-bind "$user/mod" "$user/mod" --unsetenv WAYLAND_DISPLAY \
            --setenv HOME "$run/home" --setenv CAP_DATE "$3" --setenv CAP_TAG TUR \
            --setenv SDL_AUDIODRIVER dummy --setenv LIBGL_ALWAYS_SOFTWARE 1 --setenv LP_NUM_THREADS 2 --chdir "$EU4_GAME" \
            env LD_PRELOAD="$WORK/libdyn.so:$WORK/driver.so" ./eu4 -gdpr-compliant > "$run/out.log" 2>&1 || true
        if grep -q '\[capture\].* done' "$run/out.log"; then
            python3 "$MOD/tools/verify_all_tags.py" --write "$run/home/dynname_core.log" "$2" || true
            exit 0
        fi
        echo "$2: the game stopped early (try $try)"
    done
    exit 1
fi

WORK=$(mktemp -d "${TMPDIR:-/tmp}/dti-capture.XXXXXX")
export EU4_GAME WORK
"$MOD/shim/build.sh" >/dev/null
cp "$MOD/shim/libdynname_core.so" "$WORK/libdyn.so" # LD_PRELOAD splits at spaces
g++ -O1 -std=c++17 -Wall -Wextra -fPIC -shared -I"$MOD/shim" -I"$MOD/../shim_common" \
    "$MOD/shim/capture/driver.cpp" -o "$WORK/driver.so"
status=0
python3 -c 'import sys; sys.path.insert(0, sys.argv[1] + "/tools")
import golden
for mark in sys.argv[2:] or golden.DATES:
    print(mark, ".".join(map(str, golden.DATES[mark])))' "$MOD" "$@" |
    xargs -P "${JOBS:-2}" -L 1 "$MOD/tools/capture_engine_log.sh" --one || status=1
echo "logs: $WORK"
exit $status
