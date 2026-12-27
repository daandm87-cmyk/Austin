"""Kanskaart sneeuwdek Benelux (ECMWF-ensemble), Downburst Daan-huisstijl, 1080x1350.

Twee kaarten (kans op >=1 cm en >=5 cm) voor de hele periode, plus een tabel per dag.
Invoer: <prefix>.npz en <prefix>.csv uit scripts/models/ens_snow_prob.py. Bestaat ook
<prefix>_modellen.csv (scripts/models/det_snow_totals.py), dan komt de sneeuwval van die
modellen als extra kolommen in de tabel.

Gebruik: python plot_snow_prob.py <prefix> <uitvoer.png> "TITEL" "Ondertitel"
"""
import csv
import os
import sys
from datetime import datetime, timedelta

import cartopy.io.shapereader as shpreader
import matplotlib
matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.font_manager import FontProperties
from PIL import Image
from scipy.interpolate import griddata
from shapely import contains_xy
from shapely.geometry import box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
W, H = 1080, 1350
NAVY, PANEL, GOLD, WHITE, GREY = "#173f51", "#1d4a5e", "#f1c40f", "#ffffff", "#c3d0d8"
SEA = "#0e2431"
F = lambda n, s: FontProperties(fname=os.path.join(ASSETS, "fonts", n + ".ttf"), size=s)
MONT_XB, MONT_B = (lambda s: F("Montserrat-ExtraBold", s)), (lambda s: F("Montserrat-Bold", s))
ROB_B, ROB = (lambda s: F("Roboto-Bold", s)), (lambda s: F("Roboto-Regular", s))
OUTLINE = [pe.withStroke(linewidth=3, foreground="#0b1a24")]

# Eén tint, van donker (0%) naar sneeuwwit (100%)
CMAP = LinearSegmentedColormap.from_list(
    "kans", ["#1d3443", "#235a80", "#3a8aca", "#8cc6ea", "#f4faff"], N=512)
EXTENT = (2.35, 7.35, 49.38, 53.62)
SCALE = 0.6225                       # cos(51,5°): hoekgetrouw
DAYS = ["ma", "di", "wo", "do", "vr", "za", "zo"]
MONTHS = "jan feb mrt apr mei jun jul aug sep okt nov dec".split()

# plaats op de kaart: (lat, lon, dx, dy, ha)
MAP_PTS = {"Oostende": (51.23, 2.92, 0.07, -0.13, "left"), "Antwerpen": (51.22, 4.40, 0.07, 0.0, "left"),
           "Brussel": (50.85, 4.35, -0.07, 0.0, "right"), "Luik": (50.63, 5.57, -0.07, 0.0, "right"),
           "Botrange": (50.50, 6.09, 0.07, 0.0, "left"), "Bastenaken": (50.00, 5.72, -0.07, 0.0, "right"),
           "Luxemburg": (49.61, 6.13, 0.07, 0.0, "left"), "Eindhoven": (51.44, 5.47, 0.07, 0.0, "left"),
           "Utrecht": (52.09, 5.12, 0.07, 0.0, "left"), "Groningen": (53.22, 6.57, -0.07, 0.0, "right")}
TABLE = ["Botrange", "Bastenaken", "Luxemburg", "Luik", "Brussel", "Antwerpen", "Utrecht", "Groningen"]


def px_axes(fig, top, h, left=0, w=W):
    a = fig.add_axes([left / W, 1 - (top + h) / H, w / W, h / H])
    a.set_axis_off(); a.set_xlim(0, w); a.set_ylim(0, h)
    return a


def pct(p):
    """51 van 51 leden is geen zekerheid, 0 van 51 geen onmogelijkheid."""
    return ">98%" if int(p) == 100 else "<2%" if int(p) == 0 else "%d%%" % int(p)


def cm_text(v):
    return "0" if v < .1 else "<1" if v < .5 else "%.0f" % v


def ink(p):
    """Donkere tekst op lichte vakjes, wit op donkere."""
    return "#0b1a24" if p >= 62 else WHITE


def countries(margin=0.5):
    want = {"Belgium", "Netherlands", "Luxembourg"}
    ne = lambda c, n: shpreader.Reader(shpreader.natural_earth("10m", c, n))
    frame = box(EXTENT[0] - margin, EXTENT[2] - margin, EXTENT[1] + margin, EXTENT[3] + margin)
    allc = [(r.attributes["ADMIN"], r.geometry.intersection(frame)) for r in
            ne("cultural", "admin_0_countries").records() if r.geometry.intersects(frame)]
    lakes = unary_union([r.geometry.buffer(0) for n in ("lakes", "lakes_europe")
                         for r in ne("physical", n).records() if r.geometry.intersects(frame)])
    ben = unary_union([g for n, g in allc if n in want])
    land = unary_union([g for _, g in allc]).difference(lakes)
    return frame, ben, land, [g for n, g in allc if n in want]


def polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]


def fill(ax, geom, **kw):
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    for p in polys(geom):
        rings = [p.exterior] + list(p.interiors)
        v = np.concatenate([np.asarray(r.coords)[:, :2] for r in rings])
        c = np.concatenate([[Path.MOVETO] + [Path.LINETO] * (len(r.coords) - 2) + [Path.CLOSEPOLY] for r in rings])
        ax.add_patch(PathPatch(Path(v, c), **kw))


def main(prefix, out, title, subtitle):
    d = np.load(prefix + ".npz")
    tab = {(r["plaats"], r["periode"]): r for r in csv.DictReader(open(prefix + ".csv"))}
    days = [str(x) for x in d["days"]]
    run = datetime.fromisoformat(str(d["run"])) + timedelta(hours=1)     # CET
    mods = {}
    if os.path.exists(prefix + "_modellen.csv"):
        for r in csv.DictReader(open(prefix + "_modellen.csv")):
            mods.setdefault(r["model"], {})[r["plaats"]] = float(r["sneeuwval_mm"])
    frame, ben, land, parts = countries()
    # Het model houdt op water geen sneeuwdek bij: watercellen zouden de kust omlaag trekken
    dry = contains_xy(land, d["lon"], d["lat"])
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY)

    a = px_axes(fig, 0, 190)
    a.text(30, 137, title, fontproperties=MONT_XB(50), color=GOLD, va="center")
    a.text(32, 82, subtitle, fontproperties=ROB_B(24), color=WHITE, va="center")
    a.text(32, 40, "Kaarten: ECMWF-ensemble, 51 berekeningen  |  run %s %d %s %02d:00" % (
        DAYS[run.weekday()], run.day, MONTHS[run.month - 1], run.hour),
        fontproperties=ROB_B(18), color=GREY, va="center")
    lax = fig.add_axes([1 - 180 / W, 1 - 160 / H, 165 / W, 125 / H]); lax.set_axis_off()
    lax.imshow(np.asarray(Image.open(os.path.join(ASSETS, "logo_downburst_daan.png")).convert("RGBA")))
    px_axes(fig, 190, 5).add_patch(plt.Rectangle((0, 0), W, 5, color=GOLD))

    # ---- twee kaarten
    pw, gap, top = (488 if mods else 506), 20, 206
    ph = int(pw / ((EXTENT[1] - EXTENT[0]) * SCALE / (EXTENT[3] - EXTENT[2])))
    gx, gy = np.meshgrid(np.arange(2.0, 7.7, 0.015), np.arange(49.1, 53.9, 0.01))
    for k, v in enumerate((1, 5)):
        x0 = (W - 2 * pw - gap) / 2 + k * (pw + gap)
        t = px_axes(fig, top, 40, x0, pw)
        t.text(pw / 2, 20, "Kans op minstens %d cm" % v, fontproperties=MONT_B(20), color=WHITE,
               ha="center", va="center")
        m = fig.add_axes([x0 / W, 1 - (top + 42 + ph) / H, pw / W, ph / H], facecolor=SEA)
        m.set_xlim(*EXTENT[:2]); m.set_ylim(*EXTENT[2:]); m.set_xticks([]); m.set_yticks([])
        for sp in m.spines.values():
            sp.set_color("#3d6476")
        cells, val = (d["lon"][dry], d["lat"][dry]), d["p%d" % v][dry]
        z = griddata(cells, val, (gx, gy), method="linear")
        z = np.where(np.isnan(z), griddata(cells, val, (gx, gy), method="nearest"), z)
        m.imshow(z, origin="lower", extent=[gx.min(), gx.max(), gy.min(), gy.max()], cmap=CMAP,
                 vmin=0, vmax=100, interpolation="bilinear", aspect="auto", zorder=1)
        fill(m, frame.difference(land), fc=SEA, ec="none", zorder=2)          # zee afdekken
        fill(m, land.difference(ben), fc="#16303f", ec="none", alpha=0.86, zorder=2)
        for g in parts:
            fill(m, g, fc="none", ec="#0b1a24", lw=1.3, zorder=3)
        for nm, (la, lo, ddx, ddy, ha) in MAP_PTS.items():
            p = tab[(nm, "totaal")]["kans_%dcm" % v]
            m.plot(lo, la, "o", ms=5, color=WHITE, mec="#0b1a24", mew=1, zorder=5)
            m.text(lo + ddx, la + ddy + 0.015, nm, fontproperties=ROB_B(11), color=WHITE, ha=ha, va="bottom",
                   path_effects=OUTLINE, zorder=6)
            m.text(lo + ddx, la + ddy + 0.015, pct(p), fontproperties=ROB_B(16), color=GOLD, ha=ha, va="top",
                   path_effects=OUTLINE, zorder=6)

    # ---- kleurenbalk
    y = top + 42 + ph + 12
    c = px_axes(fig, y, 16, 190, 700)
    c.imshow(np.linspace(0, 100, 512)[None], cmap=CMAP, extent=[0, 700, 0, 16], aspect="auto")
    lb = px_axes(fig, y + 16, 24)
    for q in range(0, 101, 20):
        lb.text(190 + 7 * q, 12, "%d%%" % q, fontproperties=ROB_B(13), color=WHITE, ha="center", va="center")

    # ---- tabel per dag
    y += 48
    day = lambda dd: datetime.fromisoformat(dd)
    lab = lambda dd, v: "%s %d ≥%d cm" % (DAYS[day(dd).weekday()], day(dd).day, v)
    cols = [(lab(dd, v), lambda nm, dd=dd, v=v: (lambda p: (p, pct(p)))(int(tab[(nm, dd)]["kans_%dcm" % v])))
            for v in (1, 5) for dd in days]
    span = "%d en %d %s" % (day(days[0]).day, day(days[-1]).day, MONTHS[day(days[-1]).month - 1])
    x0, cw, rh = 160, (108 if mods else 220), 24
    groups = [("Kans op sneeuwdek (ECMWF-ensemble)", x0, cw, cols)]
    if mods:                                # kleur: 15 cm of meer = wit
        groups.append(("Sneeuwval %s in cm, per model" % span, x0 + 4 * cw + 14, 88, [
            (m, lambda nm, m=m: (min(100, 100 * mods[m][nm] / 15), cm_text(mods[m][nm]))) for m in mods]))
    hdr = px_axes(fig, y, 46)
    for name, gx0, w, cc in groups:
        hdr.text(gx0 + (len(cc) * w - 6) / 2, 34, name, fontproperties=ROB_B(15), color=WHITE, ha="center", va="center")
        for i, (h, _) in enumerate(cc):
            hdr.text(gx0 + i * w + (w - 6) / 2, 12, h, fontproperties=ROB_B(13), color=GOLD, ha="center", va="center")
    for r, nm in enumerate(TABLE):
        b = px_axes(fig, y + 46 + r * rh, rh)
        b.text(40, rh / 2, nm, fontproperties=ROB_B(15), color=WHITE, va="center")
        for _, gx0, w, cc in groups:
            for i, (_, f) in enumerate(cc):
                p, txt = f(nm)
                b.add_patch(plt.Rectangle((gx0 + i * w, 1.5), w - 6, rh - 3, color=CMAP(p / 100)))
                b.text(gx0 + i * w + (w - 6) / 2, rh / 2 - 0.5, txt, fontproperties=ROB_B(14), color=ink(p),
                       ha="center", va="center")

    n = px_axes(fig, 1226, 22)
    n.text(W / 2, 11, "Kans = op enig moment.  1 mm water ≈ 1 cm sneeuw, nat is dunner.  Bron: %s via Open-Meteo"
           % ("ECMWF, DWD, NOAA, ECCC" if mods else "ECMWF"), fontproperties=ROB(12.5), color=GREY, ha="center", va="center")
    fx = fig.add_axes([0, 0, 1, 100 / H]); fx.set_axis_off()
    fx.imshow(np.asarray(Image.open(os.path.join(ASSETS, "footer_socials.png")).convert("RGBA")), aspect="auto")
    fig.savefig(out, dpi=100, facecolor=NAVY)
    print(out, "| tabel eindigt op", y + 46 + len(TABLE) * rh)


if __name__ == "__main__":
    main(*sys.argv[1:5])
