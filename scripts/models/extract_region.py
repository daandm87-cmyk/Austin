"""Uurvelden (druk, neerslag, sneeuw, windstoten) van één of twee bestanden per tijdstap
uit het Open-Meteo-archief, omgezet naar een regelmatig rooster voor animaties.

Gebruik: python extract_region.py <uit.npz> <lon0,lon1,lat0,lat1> <start> <eind> <model@run> [model@run]
  bv. ... data/eric/gfs.npz -8,11,47.5,55 2026-12-31T23:00 2027-01-02T05:00 \
        ncep_gfs013@2026/12/30/1200Z ncep_gfs025@2026/12/30/1200Z
Neerslag en sneeuw zijn mm in het voorgaande uur, windstoten km/u (max. van dat uur), druk hPa.
Werkt voor gewone lat/lon-roosters, het O1280-rooster van ecmwf_ifs (wereldwijd) en ICON *_native
(zet dan ICON_GRID=<map> met coordinates.om, zie fetch_icon_grid.sh). STEP=<graden> kiest de fijnheid.
Stopt als een uur ontbreekt: hoeveelheden gelden per stap, een gat geeft te lage totalen.
"""
import os
import re
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import numpy as np
import omfiles
from scipy.spatial import Delaunay

B = "https://openmeteo.s3.amazonaws.com/data_spatial"
VARS = {"pressure_msl": "msl", "precipitation": "precip", "snowfall_water_equivalent": "snow", "wind_gusts_10m": "gust",
        "temperature_2m": "t2m", "snow_depth": "depth"}
STEP = float(os.environ.get("STEP", 0.06))


def coords(model, wkt, shape):
    if model.endswith("_native"):
        c = omfiles.OmFileReader.from_path(os.path.join(os.environ["ICON_GRID"], "coordinates.om"))
        return tuple(c.get_child_by_name(k)[:].ravel() for k in ("lat", "lon"))
    if "O1280" in wkt:                          # noord->zuid, elke rij vanaf 0° oostwaarts of vanaf 180°W
        x, _ = np.polynomial.legendre.leggauss(2560)
        n = [20 + 4 * min(i, 2559 - i) for i in range(2560)]
        la = np.repeat(np.degrees(np.arcsin(x))[::-1], n)
        lo = np.concatenate([np.arange(k) * 360 / k for k in n])
        return la, np.where(lo >= 180, lo - 360, lo)
    a0, o0, a1, o1 = map(float, re.search(r"BBOX\[([^\]]*)\]", wkt).group(1).split(","))
    o, a = np.meshgrid(np.linspace(o0, o1, shape[1]), np.linspace(a0, a1, shape[0]))
    return a.ravel(), o.ravel()


class Regrid:
    """Lineaire interpolatie met vaste gewichten: één keer driehoeken zoeken, daarna alleen rekenen."""
    def __init__(self, la, lo, gx, gy, ok):
        # ok: cellen met data (ICON-D2 heeft een vaste randzone zonder waarden)
        self.i = np.where(ok & (la > gy.min() - .6) & (la < gy.max() + .6) & (lo > gx.min() - .6) & (lo < gx.max() + .6))[0]
        tri = Delaunay(np.c_[lo[self.i], la[self.i]])
        p = np.c_[gx.ravel(), gy.ravel()]; s = tri.find_simplex(p)
        assert (s >= 0).all(), "kader steekt buiten het modelgebied"
        T = tri.transform[s]; b = np.einsum("ijk,ik->ij", T[:, :2], p - T[:, 2])
        self.w = np.c_[b, 1 - b.sum(1)]; self.v = tri.simplices[s]; self.shape = gx.shape

    def __call__(self, a):
        return (a.ravel()[self.i][self.v] * self.w).sum(1).reshape(self.shape).astype(np.float32)


def main(out, box, start, end, specs):
    x0, x1, y0, y1 = map(float, box.split(","))
    gx, gy = np.meshgrid(np.arange(x0, x1 + 1e-6, STEP), np.arange(y0, y1 + 1e-6, STEP))
    t0, t1 = (datetime.fromisoformat(s).replace(tzinfo=timezone.utc) for s in (start, end))
    T = [t0 + timedelta(hours=h) for h in range(int((t1 - t0).total_seconds() // 3600) + 1)]
    D = {}
    for spec in specs:
        model, run = spec.split("@"); rg = {}

        def one(t):
            with tempfile.NamedTemporaryFile(suffix=".om") as f:
                urllib.request.urlretrieve("%s/%s/%s/%s.om" % (B, model, run, t.strftime("%Y-%m-%dT%H%M")), f.name)
                r = omfiles.OmFileReader.from_path(f.name)
                have = {r.get_child_by_index(i).name for i in range(r.num_children)}; res = {}
                for v, k in VARS.items():
                    if v in have and k not in D:
                        a = r.get_child_by_name(v)[:]
                        if "f" not in rg:
                            rg["f"] = Regrid(*coords(model, r.get_child_by_name("crs_wkt").read_scalar(), a.shape), gx, gy, np.isfinite(a.ravel()))
                        res[k] = rg["f"](a)
                return res
        R = [one(T[0])] + list(ThreadPoolExecutor(6).map(one, T[1:]))
        for k in R[0]:
            D[k] = np.array([r[k] for r in R])
    if "msl" in D and np.nanmax(D["msl"]) > 2000:
        D["msl"] = D["msl"] / 100
    if "gust" in D:
        D["gust"] = D["gust"] * 3.6
    if "depth" in D:                            # sneeuwdek op de grond, in cm
        D["depth"] = np.nan_to_num(D["depth"]) * 100       # GFS laat zeecellen leeg: daar ligt niets
    for k, v in D.items():
        assert np.isfinite(v).all(), "gaten in " + k
        print("%-7s min %.1f max %.1f" % (k, v.min(), v.max()))
    np.savez_compressed(out, lon=gx[0], lat=gy[:, 0], time=np.array([t.timestamp() for t in T]), run=specs[0].split("@")[1], **D)
    print(out, len(T), "uren", gx.shape)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
