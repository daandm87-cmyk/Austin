"""Facebook-reel (1080x1920) storm Eric, "Eén storm, twee gezichten": ECMWF en GFS samen.

  A. Baan     - lagedrukkern (L), isobaren, regen (blauw) en sneeuw (wit), beide modellen boven elkaar
  B. Sneeuw   - gevallen sneeuw bouwt op, modellen naast elkaar
  C. Wind     - hoogste windstoot tot dan toe blijft staan, modellen naast elkaar
  D. Kaartje  - per plaats sneeuw, wind en regen (laagste en hoogste van beide modellen)

Gebruik: python render_eric_reel.py [--preview A|B|C|D waarde] [--numbers]
Invoer: data/eric/{ecmwf,gfs}.npz (scripts/models/extract_region.py). FRAMES_DIR bewaart beelden.
"""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from multiprocessing import get_context

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter

import plot_snow_prob as sp
from plot_snow_prob import CMAP, GOLD, GREY, MONT_B, MONT_XB, NAVY, OUTLINE, PANEL, ROB, ROB_B, WHITE
from render_animation import GUST_BOUNDS, GUST_CMAP, gust_index

DATA = os.path.join(sp.ROOT, "data", "eric")
OUT = os.path.join(sp.ROOT, "output", "storm_eric_reel.mp4")
FRAMES = os.environ.get("FRAMES_DIR", os.path.join(sp.ROOT, "output", "_eric_frames"))
W, H, FPS = 1080, 1920, 30
SAFE_TOP, SAFE_BOT = 150, 1439        # daarbuiten: titelbalk en knoppen van Facebook
CET = timezone(timedelta(hours=1))
SEA, LAND = "#10222e", "#1f3a49"
MODELS = [("ecmwf", "ECMWF"), ("gfs", "GFS")]
SWEEP_A = ("2027-01-01T05:00", "2027-01-01T23:00")        # UTC
SEC = dict(A=(0.7, 18.0, 1.5), B=(0.5, 10.0, 3.5), C=(0.5, 10.0, 3.5))   # stilstand, beweging, eindbeeld
CARD_HOLD = 5.0
BOX_A = (-4.6, 10.0, 49.05)           # lon0, lon1, lat0 (hoogte volgt uit de beeldverhouding)
BOX_B = (2.35, 7.35, 49.33)
SNOW_MAX = 20.0
G = {}

PTS_B = {"Oostende": (51.23, 2.92, .07, -.12, "left"), "Antwerpen": (51.22, 4.40, .07, 0, "left"),
         "Brussel": (50.85, 4.35, -.07, 0, "right"), "Charleroi": (50.41, 4.44, -.07, 0, "right"),
         "Luik": (50.63, 5.57, -.07, .04, "right"), "Botrange": (50.50, 6.09, .07, 0, "left"),
         "Bastenaken": (50.00, 5.72, -.07, 0, "right"), "Luxemburg": (49.61, 6.13, .07, 0, "left"),
         "Eindhoven": (51.44, 5.47, .07, 0, "left"), "Utrecht": (52.09, 5.12, .07, 0, "left"),
         "Groningen": (53.22, 6.57, -.07, 0, "right")}
PTS_A = {"Brussel": (50.85, 4.35), "Amsterdam": (52.37, 4.90), "Luxemburg": (49.61, 6.13),
         "Londen": (51.51, -.13), "Keulen": (50.94, 6.96), "Le Havre": (49.49, .11)}
ROWS = ["Botrange", "Bastenaken", "Luxemburg", "Charleroi", "Brussel", "Oostende", "Antwerpen", "Utrecht"]


def ts(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def ax_px(fig, top, h, left=0, w=W):
    a = fig.add_axes([left / W, 1 - (top + h) / H, w / W, h / H])
    a.set_axis_off(); a.set_xlim(0, w); a.set_ylim(0, h)
    return a


def chrome(fig, sub, title="STORM ERIC"):
    a = ax_px(fig, SAFE_TOP, 180)
    a.text(34, 124, title, fontproperties=MONT_XB(60), color=GOLD, va="center")
    a.text(36, 66, sub, fontproperties=ROB_B(27), color=WHITE, va="center")
    a.text(36, 26, G["run"], fontproperties=ROB_B(17), color=GREY, va="center")
    l = fig.add_axes([1 - 176 / W, 1 - (SAFE_TOP + 140) / H, 158 / W, 120 / H]); l.set_axis_off()
    l.imshow(np.asarray(Image.open(os.path.join(sp.ASSETS, "logo_downburst_daan.png")).convert("RGBA")))
    ax_px(fig, SAFE_TOP + 180, 5).add_patch(plt.Rectangle((0, 0), W, 5, color=GOLD))
    f = fig.add_axes([0, 1 - (SAFE_BOT + 100) / H, 1, 100 / H]); f.set_axis_off()
    f.imshow(np.asarray(Image.open(os.path.join(sp.ASSETS, "footer_socials.png")).convert("RGBA")), aspect="auto")


# ------------------------------------------------------------------ gegevens
def track(d, start=SWEEP_A[0], sigma=2.5):
    """Uurpositie van de kern: diepste punt, vanaf 05 UTC, nooit verder dan 2,5° van het vorige uur."""
    t = d["time"]; gx, gy = np.meshgrid(d["lon"], d["lat"]); out = []; prev = None
    for k in range(len(t)):
        if t[k] < ts(start):
            continue
        m = gaussian_filter(d["msl"][k], sigma)
        m = np.where(gy < 53.2, m, 9999)
        if prev is not None:
            m = np.where(np.hypot((gx - prev[0]) * .63, gy - prev[1]) < 2.5, m, 9999)
        j = np.unravel_index(m.argmin(), m.shape); prev = (gx[j], gy[j])
        out.append((t[k], gx[j], gy[j], d["msl"][k][max(0, j[0] - 3):j[0] + 4, max(0, j[1] - 3):j[1] + 4].min()))
    out = np.array(out)
    for c in (1, 2):                    # rekenkundige sprongetjes van het rooster gladstrijken
        out[1:-1, c] = (out[:-2, c] + 2 * out[1:-1, c] + out[2:, c]) / 4
    return out


def value(d, field, la, lo):
    """Bilineair op de plaats zelf."""
    y = (la - d["lat"][0]) / (d["lat"][1] - d["lat"][0]); x = (lo - d["lon"][0]) / (d["lon"][1] - d["lon"][0])
    j, i = int(y), int(x); b, a = y - j, x - i
    return (field[..., j, i] * (1 - a) * (1 - b) + field[..., j, i + 1] * a * (1 - b)
            + field[..., j + 1, i] * (1 - a) * b + field[..., j + 1, i + 1] * a * b)


def load():
    for key, _ in MODELS:
        d = dict(np.load(os.path.join(DATA, key + ".npz")))
        d["precip"] = np.clip(d["precip"], 0, None); d["snow"] = np.clip(np.minimum(d["snow"], d["precip"]), 0, None)
        # eerste tijdstap is het beginpunt: wat daarvóór viel telt niet mee
        for f in ("precip", "snow"):
            c = d[f].copy(); c[0] = 0; d[f + "_cum"] = np.cumsum(c, axis=0)
        g = d["gust"].copy(); g[0] = 0; d["gust_max"] = np.maximum.accumulate(g, axis=0)
        im = [np.uint8(np.clip(np.log1p(gaussian_filter(p, 1) * 4) / np.log1p(24), 0, 1) * 255) for p in d["precip"]]
        d["flow"] = [cv2.GaussianBlur(cv2.calcOpticalFlowFarneback(a, b, None, .5, 4, 31, 4, 7, 1.5, 0), (0, 0), 5)
                     for a, b in zip(im[:-1], im[1:])]
        tr = track(d); d["tr"] = tr; keep = tr[:, 1] < 10.9
        d["px"], d["py"], d["pp"] = (PchipInterpolator(tr[keep, 0], tr[keep, c]) for c in (1, 2, 3))
        d["tend"] = tr[keep, 0][-1]
        G[key] = d
    runs = {str(G[k]["run"]) for k, _ in MODELS}
    r = [datetime.strptime(x, "%Y/%m/%d/%H%MZ").replace(tzinfo=timezone.utc).astimezone(CET) for x in sorted(runs)]
    G["run"] = "Modellen: ECMWF en GFS  |  run %s" % " en ".join(
        "%s %d %s %02d:00" % (sp.DAYS[x.weekday()], x.day, sp.MONTHS[x.month - 1], x.hour) for x in r)
    G["T"] = G["gfs"]["time"]
    assert (G["ecmwf"]["time"] == G["T"]).all()


def warp(a, dx, dy):
    h, w = a.shape; x, y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(a.astype(np.float32), x + np.float32(dx), y + np.float32(dy), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)


def at(d, t):
    """Neerslag, sneeuw en druk op tijdstip t: velden schuiven mee in plaats van te vervagen."""
    k = int(np.clip(np.searchsorted(d["time"], t, "right") - 1, 0, len(d["time"]) - 2))
    f = (t - d["time"][k]) / 3600; F = d["flow"][k]; res = []
    for v in ("precip", "snow"):
        res.append((1 - f) * warp(d[v][k], -f * F[..., 0], -f * F[..., 1])
                   + f * warp(d[v][k + 1], (1 - f) * F[..., 0], (1 - f) * F[..., 1]))
    t0, t1 = d["time"][k], d["time"][k + 1]; m0, m1 = d["msl"][k], d["msl"][k + 1]
    if t0 >= d["tr"][0, 0] and t1 <= d["tend"]:
        s = d["lon"][1] - d["lon"][0]
        vx, vy = (d["px"](t1) - d["px"](t0)) / s, (d["py"](t1) - d["py"](t0)) / s
        gx, gy = np.meshgrid(d["lon"], d["lat"])
        w = np.exp(-(((gx - d["px"](t)) * .63) ** 2 + (gy - d["py"](t)) ** 2) / (2 * 2.2 ** 2))
        m = (1 - f) * warp(m0, -f * vx * w, -f * vy * w) + f * warp(m1, (1 - f) * vx * w, (1 - f) * vy * w)
    else:
        m = (1 - f) * m0 + f * m1
    return res[0], res[1], m


def cum(d, field, t):
    k = int(np.clip(np.searchsorted(d["time"], t, "right") - 1, 0, len(d["time"]) - 2))
    f = (t - d["time"][k]) / 3600
    return (1 - f) * d[field][k] + f * d[field][k + 1]


RAIN = LinearSegmentedColormap.from_list("r", ["#1f5fae", "#2f8fe8", "#35c8ff"])
SNOW = LinearSegmentedColormap.from_list("s", ["#a9b9c6", "#e4edf4", "#ffffff"])


def rgba(p, s, up=4):
    """Regen blauw, sneeuw wit; hoe feller, hoe intenser (mm per uur)."""
    p, s = (np.clip(cv2.resize(np.float32(a), None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC), 0, None) for a in (p, s))
    x = np.clip(np.log(np.maximum(p, 1e-3) / .1) / np.log(6 / .1), 0, 1)
    fr = np.clip(s / np.maximum(p, 1e-3), 0, 1); fr = np.clip((fr - .2) / .6, 0, 1)[..., None]
    c = RAIN(x)[..., :3] * (1 - fr) + SNOW(x)[..., :3] * fr
    return np.clip(np.dstack([c, np.clip(x * 3, 0, .9)]), 0, 1)


# ------------------------------------------------------------------ kaarten
def basemap(ax, detail):
    """Land en grenzen; bij detail (Benelux) wordt alles buiten de Benelux gedempt."""
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#3d6476")
    frame, ben, land, parts, allc = G["geo"]
    ax.set_facecolor(SEA)
    sp.fill(ax, land, fc=LAND, ec="none", zorder=0)
    if detail:
        sp.fill(ax, frame.difference(land), fc=SEA, ec="none", zorder=2)
        sp.fill(ax, land.difference(ben), fc="#16303f", ec="none", alpha=.78, zorder=2)
    for g in allc:
        sp.fill(ax, g, fc="none", ec="#0b1a24" if detail else "#8fa6b3", lw=1.3 if detail else .7, zorder=3)
    if not detail:
        for g in parts:
            sp.fill(ax, g, fc="none", ec=WHITE, lw=1.5, zorder=3)


def geo():
    import cartopy.io.shapereader as shp
    from shapely.geometry import box
    from shapely.ops import unary_union
    frame = box(-8, 47.5, 11, 55)
    ne = lambda c, n: shp.Reader(shp.natural_earth("10m", c, n)).records()
    lakes = unary_union([r.geometry.buffer(0) for n in ("lakes", "lakes_europe") for r in ne("physical", n)
                         if r.geometry.intersects(frame)])
    allc = [(r.attributes["ADMIN"], r.geometry.intersection(frame).difference(lakes))
            for r in ne("cultural", "admin_0_countries") if r.geometry.intersects(frame)]
    parts = [g for n, g in allc if n in ("Belgium", "Netherlands", "Luxembourg")]
    G["geo"] = (frame, unary_union(parts), unary_union([g for _, g in allc]), parts, [g for _, g in allc])


def clock(t):
    d = datetime.fromtimestamp(t, CET)
    return "%s %d %s" % (sp.DAYS[d.weekday()].upper(), d.day, sp.MONTHS[d.month - 1].upper()), "%02d:00" % d.hour


def timeline(fig, top, t0, t1):
    b = ax_px(fig, top, 60); x = lambda t: 60 + (t - t0) / (t1 - t0) * (W - 120)
    b.plot([60, W - 60], [42, 42], color="#3d6476", lw=6, solid_capstyle="round")
    bar, = b.plot([60, 60], [42, 42], color=GOLD, lw=6, solid_capstyle="round")
    dot, = b.plot([60], [42], "o", ms=13, color=GOLD, mec=NAVY, mew=2)
    q = np.ceil(t0 / 10800) * 10800
    while q <= t1:
        d = datetime.fromtimestamp(q, CET)
        if d.hour % 3 == 0:
            b.plot([x(q)] * 2, [35, 49], color=WHITE, lw=1.5, zorder=0)
            b.text(x(q), 13, "%02d:00" % d.hour, fontproperties=ROB_B(15), color=WHITE, ha="center", va="center")
        q += 3600
    return lambda t: (bar.set_data([60, x(t)], [42, 42]), dot.set_data([x(t)], [42]))


def setup_a():
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY)
    chrome(fig, "Eén storm, twee gezichten")
    s = ax_px(fig, 340, 56)
    A = dict(fig=fig, day=s.text(40, 28, "", fontproperties=MONT_XB(30), color=WHITE, va="center"),
             clk=s.text(262, 28, "", fontproperties=MONT_XB(30), color=GOLD, va="center"), m={})
    for x, cm, n in ((560, RAIN, "regen"), (830, SNOW, "sneeuw")):
        c = fig.add_axes([x / W, 1 - 376 / H, 90 / W, 16 / H]); c.set_axis_off()
        c.imshow(np.linspace(0, 1, 100)[None], cmap=cm, aspect="auto")
        s.text(x + 102, 28, n, fontproperties=ROB_B(21), color=WHITE, va="center")
    mh = 478; lon0, lon1, lat0 = BOX_A; lat1 = lat0 + (lon1 - lon0) * .6293 * mh / 1000
    for i, (key, name) in enumerate(MODELS):
        ax = fig.add_axes([40 / W, 1 - (398 + i * (mh + 10) + mh) / H, 1000 / W, mh / H])
        basemap(ax, False); ax.set_xlim(lon0, lon1); ax.set_ylim(lat0, lat1)
        d = G[key]; h = (d["lon"][1] - d["lon"][0]) / 2
        im = ax.imshow(np.zeros((2, 2, 4)), origin="lower", aspect="auto", interpolation="bilinear", zorder=1,
                       extent=[d["lon"][0] - h, d["lon"][-1] + h, d["lat"][0] - h, d["lat"][-1] + h])
        ax.set_xlim(lon0, lon1); ax.set_ylim(lat0, lat1)
        for n, (la, lo) in PTS_A.items():
            ax.plot(lo, la, "o", ms=5, color=WHITE, mec="#0b1a24", mew=1, zorder=5)
            ax.text(lo + .12, la + .03, n, fontproperties=ROB_B(15), color=WHITE, va="bottom", path_effects=OUTLINE, zorder=6)
        ax.text(.985, .955, name, transform=ax.transAxes, fontproperties=MONT_XB(28), color=WHITE, ha="right", va="top",
                path_effects=OUTLINE, zorder=9)
        A["m"][key] = dict(ax=ax, im=im, con=None,
                           hpa=ax.text(.985, .84, "", transform=ax.transAxes, fontproperties=MONT_B(21), color=GOLD, ha="right",
                                       va="top", path_effects=OUTLINE, zorder=9),
                           tr=ax.plot([], [], color=GOLD, lw=3, alpha=.85, zorder=7, solid_capstyle="round")[0],
                           L=ax.text(0, 0, "L", fontproperties=MONT_XB(50), color="#e5262b", ha="center", va="center",
                                     path_effects=OUTLINE, zorder=8, clip_on=True))
    A["tl"] = timeline(fig, 398 + 2 * mh + 14, ts(SWEEP_A[0]), ts(SWEEP_A[1]))
    G["A"] = A


def draw_a(f):
    A = G["A"]; t = ts(SWEEP_A[0]) + f * (ts(SWEEP_A[1]) - ts(SWEEP_A[0]))
    a, b = clock(t); A["day"].set_text(a); A["clk"].set_text(b); A["tl"](t)
    for key, m in A["m"].items():
        d = G[key]; p, s, q = at(d, t); m["im"].set_data(rgba(p, s))
        if m["con"] is not None:
            m["con"].remove()
        m["con"] = m["ax"].contour(d["lon"], d["lat"], gaussian_filter(q, 1.5), levels=np.arange(940, 1040, 4),
                                   colors="white", linewidths=1, alpha=.5, zorder=4)
        u = min(t, d["tend"]); x, y = float(d["px"](u)), float(d["py"](u))
        on = t <= d["tend"] and x < BOX_A[1] - .25
        m["L"].set_position((x, y)); m["L"].set_visible(on and x > BOX_A[0] + .2)
        h = np.linspace(d["tr"][0, 0], u, 80); m["tr"].set_data(d["px"](h), d["py"](h))
        m["hpa"].set_text("%.0f hPa" % d["pp"](u) if on else "")
    return A["fig"]


def setup_bc(kind):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY)
    chrome(fig, "Gezicht 1: sneeuw" if kind == "B" else "Gezicht 2: wind")
    s = ax_px(fig, 340, 56)
    A = dict(fig=fig, day=s.text(40, 28, "", fontproperties=MONT_XB(30), color=WHITE, va="center"),
             clk=s.text(262, 28, "", fontproperties=MONT_XB(30), color=GOLD, va="center"), m={})
    s.text(1040, 28, "Gevallen sneeuw, in cm" if kind == "B" else "Hoogste windstoot tot nu toe, in km/u",
           fontproperties=ROB_B(22), color=WHITE, ha="right", va="center")
    mw, mh = 494, 672; lon0, lon1, lat0 = BOX_B; lat1 = lat0 + (lon1 - lon0) * .6225 * mh / mw
    for i, (key, name) in enumerate(MODELS):
        x0 = 40 + i * (mw + 12)
        ax = fig.add_axes([x0 / W, 1 - (400 + mh) / H, mw / W, mh / H]); basemap(ax, True)
        d = G[key]; h = (d["lon"][1] - d["lon"][0]) / 2
        im = ax.imshow(d["snow"][0], origin="lower", aspect="auto", interpolation="bilinear", zorder=1, vmin=0, vmax=1,
                       cmap=CMAP if kind == "B" else GUST_CMAP,
                       extent=[d["lon"][0] - h, d["lon"][-1] + h, d["lat"][0] - h, d["lat"][-1] + h])
        ax.set_xlim(lon0, lon1); ax.set_ylim(lat0, lat1)
        ax.text(.03, .975, name, transform=ax.transAxes, fontproperties=MONT_XB(28), color=WHITE, va="top",
                path_effects=OUTLINE, zorder=9)
        lab = {}
        for n, (la, lo, dx, dy, ha) in PTS_B.items():
            ax.plot(lo, la, "o", ms=5, color=WHITE, mec="#0b1a24", mew=1, zorder=5)
            ax.text(lo + dx, la + dy + .015, n, fontproperties=ROB_B(12), color=WHITE, ha=ha, va="bottom", path_effects=OUTLINE, zorder=6)
            lab[n] = ax.text(lo + dx, la + dy + .015, "", fontproperties=ROB_B(20), color=GOLD if kind == "B" else WHITE, ha=ha, va="top",
                             path_effects=OUTLINE, zorder=6)
        A["m"][key] = dict(im=im, lab=lab)
    c = ax_px(fig, 1084, 20, 140, 800); l = ax_px(fig, 1104, 26)
    if kind == "B":
        c.imshow(np.linspace(0, 1, 512)[None], cmap=CMAP, extent=[0, 800, 0, 20], aspect="auto")
        for q in (0, 5, 10, 15, 20):
            l.text(140 + 800 * q / SNOW_MAX, 13, "%d%s cm" % (q, "+" if q == 20 else ""), fontproperties=ROB_B(15), color=WHITE,
                   ha="center", va="center")
    else:
        lo, hi = gust_index(0), gust_index(140)
        c.imshow(np.linspace(lo, hi, 512)[None], cmap=GUST_CMAP, vmin=0, vmax=1, extent=[0, 800, 0, 20], aspect="auto")
        for q in (0, 20, 40, 60, 80, 100, 120, 140):
            l.text(140 + 800 * (gust_index(q) - lo) / (hi - lo), 13, "%d" % q, fontproperties=ROB_B(15), color=WHITE, ha="center", va="center")
    p = ax_px(fig, 1146, 200); p.add_patch(plt.Rectangle((40, 0), 1000, 200, color=PANEL))
    A["txt"] = []
    for y, font, col, txt in zip((158, 98, 40), (ROB_B(25), MONT_XB(37), ROB_B(25)), (WHITE, GOLD, WHITE), TEXT[kind]):
        q = p.text(W / 2, y, txt, fontproperties=font, ha="center", alpha=0)
        bb = q.get_window_extent(fig.canvas.get_renderer()); q.remove()
        assert bb.width < 980, (txt, bb.width)
        A["txt"].append((p.text(bb.x0, y, "", fontproperties=font, color=col, va="center"), txt))
    A["tl"] = timeline(fig, 1360, G["T"][0], G["T"][-1])
    G[kind] = A


def draw_bc(kind, f):
    A = G[kind]; T = G["T"]; t = T[0] + f * (T[-1] - T[0])
    a, b = clock(t); A["day"].set_text(a); A["clk"].set_text(b); A["tl"](t)
    for key, m in A["m"].items():
        d = G[key]; z = cum(d, "snow_cum" if kind == "B" else "gust_max", t)
        m["im"].set_data(np.clip(z / SNOW_MAX, 0, 1) if kind == "B" else gust_index(z))
        for n, x in m["lab"].items():
            v = float(value(d, z, *PTS_B[n][:2])); x.set_text(sp.cm_text(v) if kind == "B" else "%.0f" % v)
    n = int(max(0, f * SEC[kind][1] - .8) * 24)              # tekst typt mee tijdens de beweging
    for x, txt in A["txt"]:
        x.set_text(txt[:n] + ("|" if 0 < n < len(txt) else "")); n = max(0, n - len(txt) - 8)
    return A["fig"]


# ------------------------------------------------------------------ D: kaartje
def rng(field, n):
    return sorted(float(value(G[k], G[k][field][-1], *PTS_B[n][:2])) for k, _ in MODELS)


def rain(n):
    return sorted(float(value(G[k], G[k]["precip_cum"][-1] - G[k]["snow_cum"][-1], *PTS_B[n][:2])) for k, _ in MODELS)


def span(v, f):
    a, b = f(v[0]), f(v[1])
    return a if a == b else "%s-%s" % (a, b)


COLS = [("Sneeuw", "cm", 424), ("Wind", "km/u", 666), ("Regen", "mm", 908)]


def card():
    it, t = [], .3

    def typed(txt, cps, gap=.2, **k):
        nonlocal t
        it.append(dict(k="type", t0=t, dur=len(txt) / cps, txt=txt, **k)); t += len(txt) / cps + gap
    it.append(dict(k="panel", t0=0, top=352, h=206, side=-1)); t = .65
    for y, font, col, txt, cps in zip((164, 103, 40), (ROB_B(25), MONT_XB(40), ROB_B(25)), (WHITE, GOLD, WHITE), TEXT["D"], (32, 20, 32)):
        typed(txt, cps, top=352, h=206, y=y, x=W / 2, font=font, color=col)
    for n, u, x in COLS:
        typed("%s (%s)" % (n, u), 26, gap=0, top=576, h=44, y=22, x=x, font=MONT_B(20), color=GOLD)
    t += .1
    for i, n in enumerate(ROWS):
        it.append(dict(k="row", t0=t, top=626 + i * 77, h=69, side=-1 if i % 2 == 0 else 1, name=n)); t += .45
    t += .5
    typed(TEXT["D"][3], 34, top=1254, h=60, y=30, x=W / 2, font=ROB_B(24), color=GOLD)
    typed(TEXT["D"][4], 36, top=1312, h=50, y=25, x=W / 2, font=ROB_B(20), color=WHITE)
    typed("1 mm water ≈ 1 cm sneeuw, natte sneeuw is dunner.  Bron: ECMWF en NOAA via Open-Meteo", 60, gap=0,
          top=1372, h=40, y=20, x=W / 2, font=ROB(15), color=GREY)
    return it, t


def draw_d(t):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY)
    chrome(fig, "Wat mag jij verwachten?"); axes = {}
    for i in card()[0]:
        if t < i["t0"]:
            continue
        k = (i["top"], i["h"])
        if k not in axes:
            axes[k] = ax_px(fig, *k)
        a, el = axes[k], t - i["t0"]
        if i["k"] == "type":
            n = len(i["txt"]) if el >= i["dur"] else int(el / i["dur"] * len(i["txt"]))
            q = a.text(i["x"], i["y"], i["txt"], fontproperties=i["font"], ha="center", alpha=0)
            x0 = q.get_window_extent(fig.canvas.get_renderer()).x0; q.remove()
            a.text(x0, i["y"], i["txt"][:n] + ("|" if el < i["dur"] else ""), fontproperties=i["font"], color=i["color"], va="center")
            continue
        off = (1 - min(el / .6, 1)) ** 3 * W * i["side"]
        a.add_patch(plt.Rectangle((40 + off, 0), W - 80, i["h"], color=PANEL))
        if i["k"] == "row":
            a.text(66 + off, i["h"] / 2, i["name"], fontproperties=ROB_B(28), color=WHITE, va="center")
            sn, wi, ra = rng("snow_cum", i["name"]), rng("gust_max", i["name"]), rain(i["name"])
            cells = [(span(sn, sp.cm_text), CMAP(min(1., np.mean(sn) / SNOW_MAX))),
                     (span(wi, lambda v: "%.0f" % (5 * round(v / 5))), GUST_CMAP(gust_index(np.mean(wi)))),
                     (span(ra, lambda v: "%.0f" % v), RAIN(min(1., np.mean(ra) / 30)))]
            for (txt, col), (_, _, xc) in zip(cells, COLS):
                lum = .299 * col[0] + .587 * col[1] + .114 * col[2]
                a.add_patch(plt.Rectangle((xc - 112 + off, 7), 224, i["h"] - 14, color=col))
                a.text(xc + off, i["h"] / 2 - 1, txt, fontproperties=MONT_XB(28), color="#0b1a24" if lum > .52 else WHITE, ha="center", va="center")
    return fig


TEXT = {
    "B": ("Vooral de hoge Ardennen worden wit", "10 TOT 25 CM SNEEUW", "Ook Midden-Nederland maakt kans op enkele cm"),
    "C": ("Het zuiden en de kust vangen het meest", "WINDSTOTEN TOT 90 KM/U", "Lokaal iets meer, in Nederland rustiger"),
    "D": ("Vrijdag 1 januari tot zaterdagochtend", "SNEEUW, WIND OF ALLEBEI?", "De Ardennen krijgen ze allebei",
          "Schuift de kern wat op, dan schuift alles mee.", "Volg de waarschuwingen van KMI, KNMI en MeteoLux."),
}


# ------------------------------------------------------------------ aansturing
def numbers():
    for key, name in MODELS:
        print(name, "kern:", " | ".join("%s %.0f %.1fN %.1fE" % (clock(x[0])[1], x[3], x[2], x[1]) for x in G[key]["tr"][::2]))
    for n in PTS_B:
        L = "%-11s" % n
        for key, _ in MODELS:
            d = G[key]; g = value(d, d["gust"], *PTS_B[n][:2]); s = value(d, d["snow"], *PTS_B[n][:2])
            L += " | %s sneeuw %4.1f (piek %s) stoot %3.0f om %s regen %4.1f" % (key, value(d, d["snow_cum"][-1], *PTS_B[n][:2]),
                clock(d["time"][s.argmax()])[1], g[1:].max(), clock(d["time"][1 + g[1:].argmax()])[1],
                value(d, d["precip_cum"][-1] - d["snow_cum"][-1], *PTS_B[n][:2]))
        print(L)


def one(key):
    s, x = key; p = os.path.join(FRAMES, "%s_%.5f.png" % key)
    if not os.path.exists(p):
        fig = draw_a(x) if s == "A" else draw_d(x) if s == "D" else draw_bc(s, x)
        fig.savefig(p, dpi=100, facecolor=NAVY, pil_kwargs={"compress_level": 1})
        if s == "D":
            plt.close(fig)
    return p


def main():
    os.makedirs(FRAMES, exist_ok=True); cv2.setNumThreads(1); load()
    if "--numbers" in sys.argv:
        numbers(); return
    geo(); setup_a(); setup_bc("B"); setup_bc("C")
    if "--preview" in sys.argv:
        i = sys.argv.index("--preview")
        for a in sys.argv[i + 1:]:
            print(one((a[0], float(a[1:]))))
        return
    seq = []
    for s in "ABC":
        lead, mov, hold = SEC[s]
        seq += [(s, 0.0)] * int(lead * FPS) + [(s, x) for x in np.linspace(0, 1, int(mov * FPS))] + [(s, 1.0)] * int(hold * FPS)
    dur = card()[1]; seq += [("D", x) for x in np.arange(0, dur, 1 / FPS)] + [("D", dur + 1)] * int(CARD_HOLD * FPS)
    uniq = sorted(set(seq))
    with get_context("fork").Pool(os.cpu_count()) as pool:
        for _ in pool.imap_unordered(one, uniq, chunksize=8):
            pass
    lst = os.path.join(FRAMES, "list.txt")
    with open(lst, "w") as fh:
        fh.writelines("file '%s_%.5f.png'\nduration %.6f\n" % (*k, 1 / FPS) for k in seq)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-r", str(FPS),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium", "-movflags", "+faststart", OUT], check=True)
    print(OUT, "%.1fs, %d unieke beelden" % (len(seq) / FPS, len(uniq)))


if __name__ == "__main__":
    main()
