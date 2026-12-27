#!/bin/bash
# Haal ECMWF-ensemblebestanden (51 leden) op uit het Open-Meteo-archief.
# Gebruik: scripts/models/fetch_ecmwf_ens.sh ifs|aifs RUN [doelmap] [variabele ...]
#   bv.   scripts/models/fetch_ecmwf_ens.sh ifs 2026/12/27/0000Z
# De 00Z-run van IFS gaat 15 dagen vooruit, de 06Z-run maar 6 dagen.
# IFS heeft snow_depth_water_equivalent (~95 MB); AIFS heeft snowfall_water_equivalent (~14 MB).
set -euo pipefail
M=$1; RUN=$2; OUT=${3:-data/ens_raw}/$M; shift; shift; shift || true
if [ "$M" = ifs ]; then DEF=snow_depth_water_equivalent; else DEF=snowfall_water_equivalent; fi
mkdir -p "$OUT"
for v in "${@:-$DEF}"; do
  curl -fsS --retry 3 -o "$OUT/$v.om" \
    "https://openmeteo.s3.amazonaws.com/data_run/ecmwf_${M}_europe_ensemble/$RUN/$v.om" &
done
wait
ls -la "$OUT"
