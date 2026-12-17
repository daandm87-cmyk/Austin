#!/bin/bash
# Haal de rooster-bestanden van een ICON native-model op (celposities + modelhoogte).
# Gebruik: scripts/models/fetch_icon_grid.sh dwd_icon_eu_native [doelmap]
set -euo pipefail
M=$1; OUT=${2:-data/icon_grid}/$M
mkdir -p "$OUT"
for f in coordinates.om HSURF.om meta.json; do
  curl -sS -m 300 --retry 3 -o "$OUT/$f" "https://openmeteo.s3.amazonaws.com/data/$M/static/$f"
done
ls -la "$OUT"
