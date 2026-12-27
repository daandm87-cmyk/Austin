"""Facebook-reel (1080x1920): kans op sneeuw rond Nieuwjaar, ECMWF-ensemble.

  A. Kaart  - kans dat er op dat moment >=1 cm ligt, vloeiend door de tijd, zonder pauzes
  B. Kansen  - per plaats: balken schuiven in van opzij, tekst wordt getypt
  C. Modellen - sneeuwval in de gewone runs van vijf modellen naast elkaar

Gebruik: python render_snow_reel.py [--preview A|B|C seconde]
Invoer: data/sneeuwkans/nieuwjaar_2027{,_verloop}.npz en {,_modellen}.csv. FRAMES_DIR bewaart beelden.
"""
import csv
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from multiprocessing import get_context

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator, griddata
from shapely import contains_xy

import plot_snow_prob as sp
from plot_snow_prob import CMAP, GOLD, GREY, MONT_B, MONT_XB, NAVY, OUTLINE, PANEL, ROB, ROB_B, SEA, WHITE

DATA = os.path.join(sp.ROOT, "data", "sneeuwkans", "nieuwjaar_2027")
OUT = os.path.join(sp.ROOT, "output", "sneeuwkans_nieuwjaar_2027_reel.mp4")
FRAMES = os.environ.get("FRAMES_DIR", os.path.join(sp.ROOT, "output", "_snow_frames"))
W, H, FPS = 1080, 1920, 30
SAFE_TOP, SAFE_BOT = 150, 1439        # daarbuiten: titelbalk en knoppen van Facebook
CET = timezone(timedelta(hours=1))
A_LEAD, A_SWEEP, A_HOLD, B_HOLD = 1.0, 20.0, 2.5, 5.0
MAP_TOP, MAP_H, MAP_X, MAP_W = 352, 1000, 40, 1000
LA0, LA1 = 49.38, 53.62
LOC = 4.72
LO0, LO1 = (LOC + s * (LA1 - LA0) / sp.SCALE / 2 * MAP_W / MAP_H for s in (-1, 1))
ROWS = ["Botrange", "Bastenaken", "Luxemburg", "Luik", "Brussel", "Antwerpen", "Utrecht", "Groningen"]
MX = [368, 514, 660, 806, 952]        # kolommen van de modeltabel
G = {}


def cm(model, place):
    return G["mod"][(model, place)]


def ax_px(fig, top, h, left=0, w=W):
    a = fig.add_axes([left / W, 1 - (top + h) / H, w / W, h / H])
    a.set_axis_off(); a.set_xlim(0, w); a.set_ylim(0, h)
    return a


def run_label():
    r = datetime.fromisoformat(str(np.load(DATA + ".npz")["run"])).astimezone(CET)
    return "%s %d %s %02d:00" % (sp.DAYS[r.weekday()], r.day, sp.MONTHS[r.month - 1], r.hour)


def chrome(fig, sub, src=None):
    a = ax_px(fig, SAFE_TOP, 180)
    a.text(34, 124, "WIT NIEUWJAAR?", fontproperties=MONT_XB(54), color=GOLD, va="center")
    a.text(36, 66, sub, fontproperties=ROB_B(27), color=WHITE, va="center")
    a.text(36, 26, src or "ECMWF-ensemble, 51 berekeningen  |  run " + run_label(), fontproperties=ROB_B(17),
           color=GREY, va="center")
    l = fig.add_axes([1 - 176 / W, 1 - (SAFE_TOP + 140) / H, 158 / W, 120 / H]); l.set_axis_off()
    l.imshow(np.asarray(Image.open(os.path.join(sp.ASSETS, "logo_downburst_daan.png")).convert("RGBA")))
    ax_px(fig, SAFE_TOP + 180, 5).add_patch(plt.Rectangle((0, 0), W, 5, color=GOLD))
    f = fig.add_axes([0, 1 - (SAFE_BOT + 100) / H, 1, 100 / H]); f.set_axis_off()
    f.imshow(np.asarray(Image.open(os.path.join(sp.ASSETS, "footer_socials.png")).convert("RGBA")), aspect="auto")


# ------------------------------------------------------------------ A: kaart
def setup_a():
    d = np.load(DATA + "_verloop.npz")
    frame, ben, land, parts = sp.countries(margin=2.0)
    dry = contains_xy(land, d["lon"], d["lat"])
    gx, gy = np.meshgrid(np.arange(2.3, 7.5, 0.02), np.arange(49.3, 53.8, 0.0125))
    cells = (d["lon"][dry], d["lat"][dry])
    F = []
    for v in d["p1"][dry].T:
        z = griddata(cells, v, (gx, gy), method="linear")
        F.append(np.where(np.isnan(z), griddata(cells, v, (gx, gy), method="nearest"), z))
    near = {n: int(np.argmin((d["lat"] - q[0]) ** 2 + ((d["lon"] - q[1]) * sp.SCALE) ** 2))
            for n, q in sp.MAP_PTS.items()}
    t = d["time"]
    # Pchip: vloeiend tussen de modelstappen, zonder door te schieten
    G.update(t0=t[0], t1=t[-1] - 3660,          # eindigt 2 jan 23:59 Belgische tijd
              field=PchipInterpolator(t, np.array(F, np.float32), axis=0),
             pts={n: PchipInterpolator(t, d["p1"][i]) for n, i in near.items()})
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY)
    chrome(fig, "Kans dat er minstens 1 cm sneeuw ligt")
    m = fig.add_axes([MAP_X / W, 1 - (MAP_TOP + MAP_H) / H, MAP_W / W, MAP_H / H], facecolor=SEA)
    m.set_xlim(LO0, LO1); m.set_ylim(LA0, LA1); m.set_xticks([]); m.set_yticks([])
    for s in m.spines.values():
        s.set_color("#3d6476")
    G["im"] = m.imshow(F[0], origin="lower", extent=[gx.min(), gx.max(), gy.min(), gy.max()], cmap=CMAP,
                       vmin=0, vmax=100, interpolation="bilinear", aspect="auto", zorder=1)
    wide = sp.box(LO0 - 1, LA0 - 1, LO1 + 1, LA1 + 1)
    sp.fill(m, wide.difference(land), fc=SEA, ec="none", zorder=2)
    sp.fill(m, land.difference(ben), fc="#16303f", ec="none", zorder=2)
    for g in parts:
        sp.fill(m, g, fc="none", ec="#0b1a24", lw=1.6, zorder=3)
    G["lab"] = {}
    for n, (la, lo, dx, dy, ha) in sp.MAP_PTS.items():
        m.plot(lo, la, "o", ms=7, color=WHITE, mec="#0b1a24", mew=1.2, zorder=5)
        m.text(lo + dx, la + dy + .015, n, fontproperties=ROB_B(16), color=WHITE, ha=ha, va="bottom",
               path_effects=OUTLINE, zorder=6)
        G["lab"][n] = m.text(lo + dx, la + dy + .015, "", fontproperties=ROB_B(24), color=GOLD, ha=ha, va="top",
                             path_effects=OUTLINE, zorder=6)
    G["day"] = m.text(.03, .965, "", transform=m.transAxes, fontproperties=MONT_XB(36), color=WHITE, va="top", zorder=8)
    G["clk"] = m.text(.03, .905, "", transform=m.transAxes, fontproperties=MONT_B(30), color=GOLD, va="top", zorder=8)
    # schaal in de Noordzee
    c = m.inset_axes([.035, .43, .028, .34], zorder=8); c.set_xticks([]); c.set_yticks([])
    c.imshow(np.linspace(0, 100, 256)[:, None], origin="lower", cmap=CMAP, aspect="auto", extent=[0, 1, 0, 100])
    for q in (0, 25, 50, 75, 100):
        c.text(1.35, q, "%d%%" % q, fontproperties=ROB_B(15), color=WHITE, va="center")
    # tijdlijn onder de kaart
    b = ax_px(fig, MAP_TOP + MAP_H + 12, 72)
    G["bx"] = lambda x: 60 + (x - G["t0"]) / (G["t1"] - G["t0"]) * (W - 120)
    b.plot([60, W - 60], [52, 52], color="#3d6476", lw=6, solid_capstyle="round")
    G["bar"], = b.plot([60, 60], [52, 52], color=GOLD, lw=6, solid_capstyle="round")
    G["dot"], = b.plot([60], [52], "o", ms=13, color=GOLD, mec=NAVY, mew=2)
    day = datetime.fromtimestamp(G["t0"], CET).replace(hour=0, minute=0, second=0)
    while day.timestamp() < G["t1"]:
        a0, a1 = max(day.timestamp(), G["t0"]), min((day + timedelta(days=1)).timestamp(), G["t1"])
        if day.timestamp() > G["t0"]:
            b.plot([G["bx"](a0)] * 2, [42, 62], color=WHITE, lw=2)
        if a1 - a0 > 8 * 3600:
            b.text((G["bx"](a0) + G["bx"](a1)) / 2, 20, "%s %d %s" % (sp.DAYS[day.weekday()], day.day, sp.MONTHS[day.month - 1]),
                   fontproperties=ROB_B(18), color=WHITE, ha="center", va="center")
        day += timedelta(days=1)
    G["fa"] = fig


def live(p):
    return ">98%" if p >= 98.5 else "<2%" if p < 1.5 else "%d%%" % round(p)


def draw_a(f):
    x = G["t0"] + f * (G["t1"] - G["t0"])
    G["im"].set_data(np.clip(G["field"](x), 0, 100))
    for n, t in G["lab"].items():
        t.set_text(live(float(G["pts"][n](x))))
    d = datetime.fromtimestamp(x, CET)
    G["day"].set_text("%s %d %s" % (sp.DAYS[d.weekday()].upper(), d.day, sp.MONTHS[d.month - 1].upper()))
    G["clk"].set_text("%02d:00" % d.hour)
    G["bar"].set_data([60, G["bx"](x)], [52, 52]); G["dot"].set_data([G["bx"](x)], [52])
    return G["fa"]


# ------------------------------------------------------------------ B: kaartje
def card(scene):
    """Elementen met starttijd, in leesvolgorde; geeft ook de totale duur."""
    it, t = [], 0.3

    def typed(txt, cps, gap=0.2, **k):
        nonlocal t
        it.append(dict(k="type", t0=t, dur=len(txt) / cps, txt=txt, **k)); t += len(txt) / cps + gap

    white = lambda txt, y, gap=.2: typed(txt, 32, gap=gap, top=352, h=206, y=y, x=W / 2, font=ROB_B(25), color=WHITE)
    gold = lambda txt: typed(txt, 20, top=352, h=206, y=103, x=W / 2, font=MONT_XB(43 if scene == "B" else 36), color=GOLD)
    it.append(dict(k="panel", t0=0.0, top=352, h=206, side=-1)); t = 0.65
    if scene == "B":
        white("Vrijdag 1 en zaterdag 2 januari", 164)
        gold("ARDENNEN: GROTE KANS")
        white("Buiten de Ardennen blijft het een gok", 40, .35)
        typed("Kans dat er op 1 of 2 januari even sneeuw ligt", 38, gap=.15, top=576, h=44, y=22, x=44, left=True, font=ROB_B(20), color=GREY)
        heads = [("≥1 cm", 706), ("≥5 cm", 922)]
    else:
        hv = [cm(m, "Botrange") for m in G["models"]]
        white("Verwachte sneeuwval op 1 en 2 januari, in cm", 164)
        gold("HOGE VENEN: SNEEUW IN %d OP %d" % (sum(v >= 1 for v in hv), len(hv)))
        white("Maar hoeveel? Van %.0f tot %.0f cm" % (min(hv), max(hv)), 40, .35)
        heads = [(m, x) for m, x in zip(G["models"], MX)]
    for txt, x in heads:
        typed(txt, 14 if scene == "B" else 22, gap=0, top=576, h=44, y=22, x=x, font=MONT_B(21), color=GOLD)
    t += .1
    for i, n in enumerate(ROWS):
        it.append(dict(k="row", t0=t, top=626 + i * 77, h=69, side=-1 if i % 2 == 0 else 1, name=n)); t += .42
    t += .5
    if scene == "B":
        typed("Buiten de Ardennen is 5 cm of meer weinig waarschijnlijk.", 34, top=1254, h=60, y=30, x=W / 2, font=ROB_B(24), color=GOLD)
    else:
        typed("Buiten de Ardennen zijn de modellen het niet eens.", 34, top=1254, h=60, y=30, x=W / 2, font=ROB_B(24), color=GOLD)
        typed("De cijfers kunnen de komende dagen nog schuiven.", 36, top=1312, h=50, y=25, x=W / 2, font=ROB_B(20), color=WHITE)
    typed("1 mm water ≈ 1 cm verse sneeuw; natte sneeuw is dunner.  Bron: %s via Open-Meteo"
          % ("ECMWF" if scene == "B" else "ECMWF, DWD, NOAA, ECCC"), 60, gap=0,
          top=1372, h=40, y=20, x=W / 2, font=ROB(15), color=GREY)
    return it, t


def draw_card(scene, t):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY)
    if scene == "B":
        chrome(fig, "Wat zijn de kansen in de Benelux?")
    else:
        chrome(fig, "Vijf modellen naast elkaar", G["runs"])
    axes = {}
    get = lambda i: axes.setdefault((i["top"], i["h"]), None) or axes.__setitem__((i["top"], i["h"]), ax_px(fig, i["top"], i["h"])) or axes[(i["top"], i["h"])]
    for i in card(scene)[0]:
        if t < i["t0"]:
            continue
        a, el = get(i), t - i["t0"]
        if i["k"] in ("panel", "row"):
            off = (1 - min(el / .6, 1)) ** 3 * W * i["side"]
            a.add_patch(plt.Rectangle((40 + off, 0), W - 80, i["h"], color=PANEL))
            if i["k"] == "row":
                a.text(66 + off, i["h"] / 2, i["name"], fontproperties=ROB_B(28), color=WHITE, va="center")
                if scene == "B":
                    vals = [int(G["tab"][i["name"]]["kans_%dcm" % v]) for v in (1, 5)]
                    boxes = [(x, 200, p, sp.pct(p)) for x, p in zip((706, 922), vals)]
                else:
                    vals = [cm(m, i["name"]) for m in G["models"]]
                    boxes = [(x, 134, min(100, 100 * v / 15), "0" if v < .1 else "<1" if v < .5 else "%.0f" % v)
                             for x, v in zip(MX, vals)]
                for xc, bw, p, txt in boxes:
                    a.add_patch(plt.Rectangle((xc - bw / 2 + off, 7), bw, i["h"] - 14, color=CMAP(p / 100)))
                    a.text(xc + off, i["h"] / 2 - 1, txt, fontproperties=MONT_XB(28), color=sp.ink(p),
                           ha="center", va="center")
        else:
            n = len(i["txt"]) if el >= i["dur"] else int(el / i["dur"] * len(i["txt"]))
            x0 = i["x"]
            if not i.get("left"):      # verankeren aan de linkerrand, anders verspringt de tekst
                q = a.text(x0, i["y"], i["txt"], fontproperties=i["font"], ha="center", alpha=0)
                x0 = q.get_window_extent(fig.canvas.get_renderer()).x0; q.remove()
            a.text(x0, i["y"], i["txt"][:n] + ("|" if el < i["dur"] else ""), fontproperties=i["font"],
                   color=i["color"], va="center")
    return fig


# ------------------------------------------------------------------ aansturing
def init(need_a=True):
    G["tab"] = {r["plaats"]: r for r in csv.DictReader(open(DATA + ".csv")) if r["periode"] == "totaal"}
    rows = list(csv.DictReader(open(DATA + "_modellen.csv")))
    G["mod"] = {(r["model"], r["plaats"]): float(r["sneeuwval_mm"]) for r in rows}
    G["models"] = list(dict.fromkeys(r["model"] for r in rows))
    rt = sorted({datetime.strptime(r["run"], "%Y/%m/%d/%H%MZ").replace(tzinfo=timezone.utc).astimezone(CET) for r in rows})
    G["runs"] = "%d modellen  |  runs van %s" % (len(G["models"]), " en ".join(
        "%s %d %s %02d:00" % (sp.DAYS[x.weekday()], x.day, sp.MONTHS[x.month - 1], x.hour) for x in rt))
    if need_a:
        setup_a()


def one(key):
    s, x = key
    p = os.path.join(FRAMES, "%s_%.5f.png" % key)
    if not os.path.exists(p):
        fig = draw_a(x) if s == "A" else draw_card(s, x)
        fig.savefig(p, dpi=100, facecolor=NAVY, pil_kwargs={"compress_level": 1})
        if s != "A":
            plt.close(fig)
    return p


def main():
    os.makedirs(FRAMES, exist_ok=True)
    if "--preview" in sys.argv:
        init(); i = sys.argv.index("--preview"); print(one((sys.argv[i + 1], float(sys.argv[i + 2])))); return
    init()                                  # één keer rekenen, workers erven via fork
    seq = [("A", 0.0)] * int(A_LEAD * FPS) + [("A", x) for x in np.linspace(0, 1, int(A_SWEEP * FPS))] \
        + [("A", 1.0)] * int(A_HOLD * FPS)
    for sc in "BC":
        dur = card(sc)[1]
        seq += [(sc, x) for x in np.arange(0, dur, 1 / FPS)] + [(sc, dur + 1)] * int(B_HOLD * FPS)
    uniq = sorted(set(seq))
    with get_context("fork").Pool(os.cpu_count()) as pool:
        for _ in pool.imap_unordered(one, uniq, chunksize=8):
            pass
    lst = os.path.join(FRAMES, "list.txt")
    with open(lst, "w") as fh:
        fh.writelines("file '%s_%.5f.png'\nduration %.6f\n" % (*k, 1 / FPS) for k in seq)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-r", str(FPS),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
                    "-movflags", "+faststart", OUT], check=True)
    print(OUT, "%.1fs, %d unieke beelden" % (len(seq) / FPS, len(uniq)))


if __name__ == "__main__":
    main()
