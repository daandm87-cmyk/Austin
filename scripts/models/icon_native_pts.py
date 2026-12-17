"""Puntwaarden uit een ICON native-grid .om-bestand van Open-Meteo (ongestructureerd rooster).

Sinds december 2026 staan ICON-D2, ICON-EU en ICON globaal in het Open-Meteo-archief als
`dwd_icon_*_native`: elke variabele is een platte lijst cellen op DWD's driehoeksrooster,
zonder lat/lon in het bestand zelf. De celposities staan in
`data/<model>/static/coordinates.om`, de modelhoogte per cel in `static/HSURF.om`
(ophalen met fetch_icon_grid.sh). Per plaats nemen we de dichtstbijzijnde cel.

Gebruik: python icon_native_pts.py <grid_dir> <bestand.om> <model> <tijdstempel>
Uitvoer: CSV-regels model,stamp,punt,<VARS...>,hsurf
"""
import sys

import numpy as np
import omfiles

PTS = {"Botrange": (50.50, 6.09), "Elsenborn": (50.47, 6.19), "Malmedy": (50.43, 6.03),
       "Spa": (50.49, 5.87), "Bastenaken": (50.00, 5.72), "Ukkel": (50.80, 4.35),
       "Oostende": (51.23, 2.92), "Antwerpen": (51.22, 4.40), "Hasselt": (50.93, 5.34)}
VARS = ["snowfall_water_equivalent", "precipitation", "temperature_2m", "snow_depth",
        "temperature_850hPa", "freezing_level_height"]


def nearest_cells(grid_dir):
    c = omfiles.OmFileReader.from_path(grid_dir + "/coordinates.om")
    lat = c.get_child_by_name("lat")[:].ravel()
    lon = c.get_child_by_name("lon")[:].ravel()
    hs = omfiles.OmFileReader.from_path(grid_dir + "/HSURF.om")[:].ravel()
    idx = {}
    for nm, (pla, plo) in PTS.items():
        d2 = (lat - pla) ** 2 + ((lon - plo) * np.cos(np.radians(pla))) ** 2
        idx[nm] = int(np.argmin(d2))
    return idx, hs


def main(grid_dir, src, model, stamp):
    idx, hs = nearest_cells(grid_dir)
    r = omfiles.OmFileReader.from_path(src)
    names = {r.get_child_by_index(i).name for i in range(r.num_children)}
    arr = {v: r.get_child_by_name(v)[:].ravel() for v in VARS if v in names}
    for nm, i in idx.items():
        vals = ["" if v not in arr or np.isnan(arr[v][i]) else "%.3f" % arr[v][i] for v in VARS]
        print(",".join([model, stamp, nm] + vals + ["%.0f" % hs[i]]))


if __name__ == "__main__":
    main(*sys.argv[1:5])
