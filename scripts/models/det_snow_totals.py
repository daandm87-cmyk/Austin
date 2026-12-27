"""Sneeuwval per plaats uit de gewone (deterministische) runs van meerdere modellen.

Telt ELKE tijdstap in (start, eind] op: hoeveelheden in het archief gelden per tijdstap,
dus stappen overslaan geeft te lage totalen. Stopt als een run het einde niet haalt.
1 mm water telt als ~1 cm verse sneeuw. Dit is sneeuwval, niet wat blijft liggen.

Gebruik: python det_snow_totals.py <uit.csv> <start> <eind> <NAAM=model@run> ...   (UTC, ISO)
  bv. ... 2027-01-01T00:00 2027-01-03T00:00 GFS=ncep_gfs013@2026/12/27/0600Z
Modellen op *_native hebben een rooster nodig: ICON_GRID=<map> (zie fetch_icon_grid.sh).
"""
import csv
import os
import re
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np
import omfiles

from ens_snow_prob import PTS

B = "https://openmeteo.s3.amazonaws.com"
VAR = "snowfall_water_equivalent"


def steps(model, run):
    url = "%s/?list-type=2&prefix=data_spatial/%s/%s/&max-keys=1000" % (B, model, run)
    txt = urllib.request.urlopen(url, timeout=60).read().decode()
    if "<IsTruncated>true" in txt:
        sys.exit("te veel bestanden in de lijst: " + model)
    return sorted({datetime.strptime(x, "%Y-%m-%dT%H%M") for x in re.findall(r"(\d{4}-\d\d-\d\dT\d{4})\.om<", txt)})


def indices(r, model, shape):
    if model.endswith("_native"):
        c = omfiles.OmFileReader.from_path(os.path.join(os.environ["ICON_GRID"], "coordinates.om"))
        la, lo = (c.get_child_by_name(k)[:].ravel() for k in ("lat", "lon"))
        return [int(np.argmin((la - a) ** 2 + ((lo - b) * np.cos(np.radians(a))) ** 2)) for a, b in PTS.values()]
    wkt = r.get_child_by_name("crs_wkt").read_scalar()
    if "Reduced Gaussian" in wkt:
        raise SystemExit("gereduceerd rooster niet ondersteund: " + model)
    a0, o0, a1, o1 = map(float, re.search(r"BBOX\[([^\]]*)\]", wkt).group(1).split(","))
    la, lo = np.linspace(a0, a1, shape[0]), np.linspace(o0, o1, shape[1])
    return [int(np.argmin(abs(la - a))) * shape[1] + int(np.argmin(abs(lo - b))) for a, b in PTS.values()]


def one(model, run, t):
    with tempfile.NamedTemporaryFile(suffix=".om") as f:
        urllib.request.urlretrieve("%s/data_spatial/%s/%s/%s.om" % (B, model, run, t.strftime("%Y-%m-%dT%H%M")), f.name)
        r = omfiles.OmFileReader.from_path(f.name)
        a = r.get_child_by_name(VAR)[:]
        return a.ravel()[indices(r, model, a.shape)]


def main(out, start, end, specs):
    start, end = datetime.fromisoformat(start), datetime.fromisoformat(end)
    rows = []
    for s in specs:
        name, rest = s.split("="); model, run = rest.split("@")
        allt = steps(model, run); t = [x for x in allt if start < x <= end]
        if not t or t[-1] != end:
            sys.exit("%s %s haalt het einde niet (laatste %s)" % (model, run, allt[-1] if allt else "-"))
        with ThreadPoolExecutor(5) as ex:
            v = np.array(list(ex.map(lambda x: one(model, run, x), t)))
        if np.isnan(v).any():
            sys.exit("ontbrekende waarden in " + model)
        gaps = {int((b - a).total_seconds() // 3600) for a, b in zip([allt[allt.index(t[0]) - 1]] + t, t)}
        print("%-6s %s %s: %d stappen van %s uur" % (name, model, run, len(t), sorted(gaps)))
        rows += [[name, run, p, "%.1f" % x] for p, x in zip(PTS, v.sum(axis=0))]
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["model", "run", "plaats", "sneeuwval_mm"]); w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
