#!/bin/bash
# Puntwaarden voor alle tijdstappen van één ICON native-run, als CSV op stdout.
# Gebruik: scripts/models/run_icon_points.sh MODEL RUN REGEX [GRID_DIR]
#   bv.   scripts/models/run_icon_points.sh dwd_icon_eu_native 2026/12/17/0600Z '2026-12-2[12]T'
# Rooster eerst ophalen met fetch_icon_grid.sh. PYTHON kiest de interpreter.
set -uo pipefail
M=$1; RUN=$2; RE=$3; GRID=${4:-data/icon_grid}/$M
PY=${PYTHON:-python3}
HERE=$(cd "$(dirname "$0")" && pwd)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
export M RUN GRID PY HERE TMP
curl -sS "https://openmeteo.s3.amazonaws.com/?list-type=2&prefix=data_spatial/$M/$RUN/&max-keys=1000" \
 | grep -oE "[0-9-]{10}T[0-9]{4}\.om" | sed 's/\.om$//' | sort -u | grep -E "$RE" \
 | xargs -P 4 -I{} bash -c 'f={}; t=$TMP/$f.om
     curl -sS -m 900 --retry 2 -o "$t" "https://openmeteo.s3.amazonaws.com/data_spatial/$M/$RUN/$f.om" \
     && "$PY" "$HERE/icon_native_pts.py" "$GRID" "$t" "$M" "$f"; rm -f "$t"'
