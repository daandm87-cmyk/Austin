"""Celposities van ECMWF's Europa-ensembles in het Open-Meteo-archief.

`data_run/ecmwf_ifs_europe_ensemble` (O1280, ~9 km) en `data_run/ecmwf_aifs_europe_ensemble`
(N320, ~31 km) staan op een gereduceerd Gaussisch rooster, als platte lijst cellen zonder
lat/lon. Volgorde: rij per rij van noord naar zuid, binnen een rij van west (-11°) naar
oost (37°). Gecontroleerd tegen het 2m-temperatuurveld van ecmwf_ifs025: RMSE ~0,5 °C,
tegen 6-9 °C bij elke andere volgorde.
"""
import numpy as np

LON0, LON1 = -11.0, 37.0
AREA = {"ifs": (1280, 33.005, 70.967), "aifs": (320, 33.0211, 70.9601)}
N_CELLS = {"ifs": 157257, "aifs": 14747}


def points_per_row(model):
    n = AREA[model][0]
    if model == "ifs":  # octaëdrisch: 20 punten aan de pool, +4 per rij
        return [20 + 4 * min(i, 2 * n - 1 - i) for i in range(2 * n)]
    import eccodes  # klassiek N320-rooster: tabel uit ECMWF's eigen pakket
    h = eccodes.codes_grib_new_from_samples("reduced_gg_pl_320_grib2")
    return eccodes.codes_get_array(h, "pl")


def cells(model):
    """(lat, lon) per cel, in de volgorde van de .om-bestanden."""
    n, la0, la1 = AREA[model]
    x, _ = np.polynomial.legendre.leggauss(2 * n)
    lats, lons = [], []
    for la, nl in zip(np.degrees(np.arcsin(x))[::-1], points_per_row(model)):
        if not la0 - 0.01 <= la <= la1 + 0.01:
            continue
        lo = np.arange(nl) * 360 / nl
        lo = np.where(lo > 180, lo - 360, lo)
        lo = np.sort(lo[(lo >= LON0 - 1e-4) & (lo <= LON1 + 1e-4)])
        lats.append(np.full(len(lo), la)); lons.append(lo)
    lat, lon = np.concatenate(lats), np.concatenate(lons)
    assert len(lat) == N_CELLS[model], "rooster klopt niet meer: %d cellen" % len(lat)
    return lat, lon
