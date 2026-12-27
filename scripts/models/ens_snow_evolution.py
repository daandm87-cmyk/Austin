"""Kans op >=1 cm liggende sneeuw per tijdstap (ECMWF-ensemble) voor de animatie.

Anders dan ens_snow_prob.py ("op enig moment") is dit de kans op dat moment zelf.
Gebruik: python ens_snow_evolution.py <snow_depth_water_equivalent.om> <uit.npz> <start> <eind>  (UTC, ISO)
"""
import sys
from datetime import datetime, timezone

import numpy as np
import omfiles

from ecmwf_ens_grid import cells
from ens_snow_prob import BOX

if __name__ == "__main__":
    src, out, t0, t1 = sys.argv[1:5]
    t0, t1 = (datetime.fromisoformat(x).replace(tzinfo=timezone.utc).timestamp() for x in (t0, t1))
    lat, lon = cells("ifs")
    r = omfiles.OmFileReader.from_path(src)
    t = r.get_child_by_name("time")[:].astype(float)
    k = np.where((t >= t0) & (t <= t1))[0]
    m = (lat >= BOX[0]) & (lat <= BOX[1]) & (lon >= BOX[2]) & (lon <= BOX[3])
    idx = np.where(m)[0]; a, b = idx.min(), idx.max() + 1
    sd = r[0:1, a:b, :, k[0]:k[-1] + 1][0][m[a:b]]
    np.savez_compressed(out, lat=lat[idx], lon=lon[idx], time=t[k],
                        p1=(100 * (sd >= 1).mean(axis=1)).astype(np.float32))
    print(out, "stappen", len(k), "cellen", len(idx))
