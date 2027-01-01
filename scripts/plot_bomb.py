"""Bomcycloon-afbeelding storm Eric (1080x1350): baan over de oceaan + kerndruk per model.

Invoer: data/eric/kerndruk.csv (uit scripts/models/track_bomb.py). Gebruik: python plot_bomb.py
"""
import csv
import os
from datetime import datetime, timedelta

import cartopy.io.shapereader as shp
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image
from shapely.geometry import box

import plot_snow_prob as sp
from plot_snow_prob import GOLD, GREY, MONT_B, MONT_XB, NAVY, OUTLINE, ROB, ROB_B, WHITE, px_axes

W, H = 1080, 1350
OUT = os.path.join(sp.ROOT, "output", "storm_eric_bomcycloon.png")
COL = {"ECMWF": "#f1c40f", "GFS": "#4db1ea", "UKMO": "#ef7a6a", "GEM": "#a98cf0"}
DEEP = LinearSegmentedColormap.from_list("d", ["#8fd0ff", "#f1c40f", "#ff7a1a", "#e5262b"])
T0, T1 = datetime(2026, 12, 31, 7), datetime(2027, 1, 1, 7)          # bomvenster, Belgische tijd
LIMIT = 22.3                                                       # 24*sin(54 graden)/sin(60 graden)


def load():
    d = {}
    for r in csv.DictReader(open(os.path.join(sp.ROOT, "data", "eric", "kerndruk.csv"))):
        t = datetime.strptime(r["tijd_utc"], "%Y-%m-%dT%H%M") + timedelta(hours=1)
        d.setdefault(r["model"], []).append((t, float(r["lat"]), float(r["lon"]), float(r["kerndruk_hpa"])))
    return d


def main():
    d = load(); p = {m: {x[0]: x[3] for x in v} for m, v in d.items()}
    drop = {m: v[T0] - v[T1] for m, v in p.items()}; print({m: round(v, 1) for m, v in drop.items()})
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY)
    a = px_axes(fig, 0, 190)
    a.text(30, 137, "STORM ERIC", fontproperties=MONT_XB(58), color=GOLD, va="center")
    a.text(32, 78, "Een echte bomcycloon", fontproperties=ROB_B(30), color=WHITE, va="center")
    a.text(32, 36, "Analyses en korte verwachtingen van vier modellen, t/m vr 1 jan 13:00", fontproperties=ROB_B(18), color=GREY, va="center")
    l = fig.add_axes([1 - 180 / W, 1 - 160 / H, 165 / W, 125 / H]); l.set_axis_off()
    l.imshow(np.asarray(Image.open(os.path.join(sp.ASSETS, "logo_downburst_daan.png")).convert("RGBA")))
    px_axes(fig, 190, 5).add_patch(plt.Rectangle((0, 0), W, 5, color=GOLD))

    k = px_axes(fig, 200, 120)
    k.text(38, 60, "−%.0f hPa" % np.mean(list(drop.values())), fontproperties=MONT_XB(64), color=GOLD, va="center")
    k.text(470, 82, "in 24 uur tijd", fontproperties=ROB_B(29), color=WHITE, va="center")
    k.text(470, 36, "De grens voor een ‘bom’ ligt hier op −%.0f" % LIMIT, fontproperties=ROB_B(22), color=WHITE, va="center")

    # ---- baan over de oceaan
    mh = 330; lo0, lo1, la0 = -47.5, 8.5, 47.6; la1 = la0 + (lo1 - lo0) * .588 * mh / 1020
    m = fig.add_axes([30 / W, 1 - (326 + mh) / H, 1020 / W, mh / H], facecolor="#0e2431")
    m.set_xticks([]); m.set_yticks([]); m.set_xlim(lo0, lo1); m.set_ylim(la0, la1)
    for s in m.spines.values():
        s.set_color("#3d6476")
    fr = box(lo0 - 1, la0 - 1, lo1 + 1, la1 + 1)
    for r in shp.Reader(shp.natural_earth("50m", "cultural", "admin_0_countries")).records():
        if r.geometry.intersects(fr):
            sp.fill(m, r.geometry.buffer(0).intersection(fr), fc="#2c5468", ec="#8fa6b3", lw=.7, zorder=1)
    v = d["ECMWF"]; x, y, q = (np.array([z[i] for z in v]) for i in (2, 1, 3))
    s = np.linspace(0, len(v) - 1, 400); xi, yi, qi = (np.interp(s, range(len(v)), z) for z in (x, y, q))
    m.scatter(xi, yi, c=qi, cmap=DEEP.reversed(), vmin=970, vmax=1012, s=34, zorder=3, lw=0)
    for i, (t, la, lo, pr) in enumerate(v):
        if t.hour % 6 == 1:
            last = i == len(v) - 1
            m.plot(lo, la, "o", ms=13 if last else 10, color=DEEP(1 - (pr - 970) / 42), mec=WHITE, mew=1.8, zorder=5)
            m.text(lo, la + .75, "%.0f" % pr, fontproperties=MONT_XB(21), color=WHITE, ha="center", va="bottom", path_effects=OUTLINE, zorder=6)
            m.text(lo, la - .7, "%s %02d:00" % (sp.DAYS[t.weekday()], t.hour), fontproperties=ROB_B(15), color=GREY, ha="center", va="top", path_effects=OUTLINE, zorder=6)
    m.text(.012, .05, "Baan van de kern, druk in hPa (ECMWF)", transform=m.transAxes, fontproperties=ROB_B(16), color=WHITE)

    # ---- grafiek
    c = fig.add_axes([90 / W, 206 / H, 950 / W, 458 / H], facecolor=NAVY)
    for s in c.spines.values():
        s.set_visible(False)
    c.grid(axis="y", color="#2c5468", lw=1); c.set_axisbelow(True); c.tick_params(length=0)
    c.axvspan(T0, T1, color=GOLD, alpha=.10, lw=0)
    c.text(T0 + (T1 - T0) / 2, 1014.2, "24 uur explosieve uitdieping", fontproperties=ROB_B(18), color=GOLD, ha="center", va="center")
    start = np.mean([z[T0] for z in p.values()])
    c.plot([T0, T1], [start, start - LIMIT], color=WHITE, lw=2.5, ls=(0, (5, 4)), zorder=3)
    c.text(T1 - timedelta(hours=.5), start - LIMIT + 9.5, "bomgrens: −%.0f hPa" % LIMIT, fontproperties=ROB_B(18), color=WHITE, ha="right", va="bottom")
    for n, z in p.items():
        c.plot(list(z), list(z.values()), color=COL[n], lw=3.5, zorder=4, marker="o", ms=5)
    c.plot(datetime(2027, 1, 1, 14), 970, "*", ms=24, color=WHITE, mec=NAVY, mew=1.5, zorder=6)
    c.text(datetime(2027, 1, 1, 15, 15), 972.6, "Gemeten\nin Calais:\n970 hPa", fontproperties=ROB_B(16), color=WHITE, va="bottom", ha="center")
    c.set_xlim(datetime(2026, 12, 31, 0), datetime(2027, 1, 1, 17)); c.set_ylim(966, 1016.5); c.set_yticks(range(970, 1011, 10))
    tk = [datetime(2026, 12, 31, 1) + timedelta(hours=6 * i) for i in range(7)]
    c.set_xticks(tk); c.set_xticklabels(["%s %02d:00" % (sp.DAYS[t.weekday()], t.hour) for t in tk])
    for b in c.get_xticklabels() + c.get_yticklabels():
        b.set_fontproperties(ROB_B(15)); b.set_color(GREY)
    g = px_axes(fig, 1152 + 22, 76); x = 90
    for n in p:
        g.plot([x, x + 30], [56, 56], color=COL[n], lw=5, solid_capstyle="round")
        g.text(x + 42, 56, n, fontproperties=ROB_B(17), color=WHITE, va="center"); x += 66 + 15.5 * len(n)
    g.text(1040, 56, "Bron: ECMWF, NOAA, UK Met Office, ECCC via Open-Meteo", fontproperties=ROB(12), color=GREY, ha="right", va="center")
    g.text(W / 2, 20, "‘Bom’ zegt hoe snel de storm uitdiepte, niet hoe hard het hier waait.", fontproperties=ROB_B(21), color=GOLD, ha="center", va="center")
    f = px_axes(fig, 1250, 100); f.imshow(np.asarray(Image.open(os.path.join(sp.ASSETS, "footer_socials.png")).convert("RGBA")), extent=[0, W, 0, 100], aspect="auto")
    fig.savefig(OUT, dpi=100, facecolor=NAVY); print(OUT)


if __name__ == "__main__":
    main()
