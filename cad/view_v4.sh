#!/usr/bin/env bash
# Start the cadgen viewer server (memory-capped) and print one browser link per model or file.
#   cad/view_v4.sh               the ASSEMBLED robot (cad/show_v4.py): every part in place, grouped outer_shell /
#                                inner_frame / electronics. In the page: part tree = hide / show / isolate, Explode slider.
#                                Also the hand-tuned exploded model and the interior on the bench stand.
#   cad/view_v4.sh plates        print plates as they lie on the bed (exports/v4/3MF/*.3mf)
#   cad/view_v4.sh parts         every printed part on its own (exports/v4/STL/*.stl)
#   cad/view_v4.sh check         printability heatmaps (run `uv run cad/printcheck_v4.py` first):
#                                blue = on the bed, orange = overhang > 45 deg, red = flat ceiling, grey = fine
#   cad/view_v4.sh FILE ...      any STL / 3MF / STEP / GLB / xbf
#   cad/view_v4.sh stop          stop the server (frees its memory)
# A model page follows every later run of the model, a file page every rewrite of the file: keep the tab open.
# The server listens on this PC only (127.0.0.1); the links carry an access token.
set -euo pipefail
cd "$(dirname "$0")/.."
CADGEN="$HOME/.local/bin/cadgen +0.8.2"
cap() { systemd-run --user --scope -q -p MemoryMax="$1" -p MemorySwapMax=0 "${@:2}"; }   # the engine keeps the cap of the scope it starts in

case "${1:-assembly}" in
  assembly)
    # if memory is short, run `cad/view_v4.sh stop` first (not done here: it would also kill a check or export that is running)
    cap 3500M $CADGEN run cad/show_v4.py 2>&1 | awk '
      /^(built|took)/ { split($2, a, "::"); name = a[2] }
      /^  view:/      { printf "%-20s %s\n", name, $2 }
      /rror|failed/   { print }'
    exit ;;
  plates) files=(exports/v4/3MF/*.3mf) ;;
  parts)  files=(exports/v4/STL/*.stl) ;;
  check)  files=(exports/v4/printcheck/*.3mf)
          [ -e "${files[0]}" ] || { echo "no heatmaps yet: run  uv run cad/printcheck_v4.py"; exit 1; } ;;
  stop)   exec $CADGEN stop ;;
  *)      files=("$@") ;;
esac

cap 2800M $CADGEN viewer --json "${files[@]}" | python3 -c '
import json, sys
for line in sys.stdin:
    try:
        d = json.loads(line)
    except ValueError:
        print(line, end=""); continue
    docs = d.get("documents") or []
    for doc in docs:
        name = (doc.get("file") or doc.get("id") or "?").split("/")[-1]
        url = doc.get("url"); print(f"{name:32s} {url}")
    if not docs:
        print(json.dumps(d, indent=1))
'
