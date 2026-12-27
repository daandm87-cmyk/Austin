"""Kans op liggende sneeuw in de Benelux uit het ECMWF-ensemble (IFS, 51 leden, ~9 km).

Per lid nemen we het hoogste sneeuwdek (mm water) dat in de periode voorkomt; de kans is
het aandeel leden boven de drempel. Bewust niet de som van alle toenames: sneeuw die valt,
smelt en opnieuw valt zou dan dubbel tellen. 1 mm water telt als ~1 cm verse sneeuw.

Gebruik: python ens_snow_prob.py <snow_depth_water_equivalent.om> <uitvoer-prefix> <dag1> [dag2 ...]
   bv.  python ens_snow_prob.py data/ens_raw/ifs/snow_depth_water_equivalent.om data/sneeuwkans/x 2027-01-01 2027-01-02
Schrijft <prefix>.npz (cellen + kansen, hele periode) en <prefix>.csv (plaatsen, per dag).
"""
import csv
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import omfiles

from ecmwf_ens_grid import cells

BOX = (49.0, 54.0, 2.0, 7.8)
LIMITS = (1, 5, 10)
PTS = {"Botrange": (50.50, 6.09), "Bastenaken": (50.00, 5.72), "Saint-Hubert": (50.03, 5.37),
       "Clervaux": (50.05, 6.03), "Luxemburg": (49.61, 6.13), "Aarlen": (49.68, 5.82),
       "Luik": (50.63, 5.57), "Namen": (50.47, 4.87), "Vaals": (50.77, 6.02),
       "Brussel": (50.85, 4.35), "Gent": (51.05, 3.72), "Oostende": (51.23, 2.92),
       "Antwerpen": (51.22, 4.40), "Hasselt": (50.93, 5.34), "Eindhoven": (51.44, 5.47),
       "Utrecht": (52.09, 5.12), "Enschede": (52.22, 6.89), "Groningen": (53.22, 6.57)}


def main(src, prefix, days):
    lat, lon = cells("ifs")
    r = omfiles.OmFileReader.from_path(src)
    t = r.get_child_by_name("time")[:].astype(float)
    run = datetime.fromtimestamp(float(r.get_child_by_name("forecast_reference_time").read_scalar()), timezone.utc)
    d0 = [datetime.fromisoformat(d).replace(tzinfo=timezone.utc) for d in days]
    start, end = d0[0].timestamp(), (d0[-1] + timedelta(days=1)).timestamp()
    if t[-1] < end:
        sys.exit("run stopt voor het einde van de periode")
    k = np.where((t > start) & (t <= end))[0]
    m = (lat >= BOX[0]) & (lat <= BOX[1]) & (lon >= BOX[2]) & (lon <= BOX[3])
    idx = np.where(m)[0]; a, b = idx.min(), idx.max() + 1
    sd = r[0:1, a:b, :, k[0]:k[-1] + 1][0][m[a:b]]          # (cel, lid, tijd)
    la, lo, tt = lat[idx], lon[idx], t[k]

    def prob(x, v):
        return 100 * (x >= v).mean(axis=-1)

    full = sd.max(axis=-1)
    np.savez_compressed(prefix + ".npz", lat=la, lon=lo, run=run.isoformat(), days=days,
                        **{"p%d" % v: prob(full, v) for v in LIMITS})
    with open(prefix + ".csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["plaats", "periode"] + ["kans_%dcm" % v for v in LIMITS] + ["mediaan_mm", "p90_mm"])
        spans = [(d, x.timestamp(), (x + timedelta(days=1)).timestamp()) for d, x in zip(days, d0)]
        for nm, (pa, po) in PTS.items():
            i = int(np.argmin((la - pa) ** 2 + ((lo - po) * np.cos(np.radians(pa))) ** 2))
            for lab, x0, x1 in spans + [("totaal", start, end)]:
                x = sd[i][:, (tt > x0) & (tt <= x1)].max(axis=-1)
                w.writerow([nm, lab] + ["%.0f" % prob(x, v) for v in LIMITS]
                           + ["%.1f" % np.median(x), "%.1f" % np.percentile(x, 90)])
    print("run", run, "| leden", sd.shape[1], "| cellen", len(idx), "| stappen", len(k))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
