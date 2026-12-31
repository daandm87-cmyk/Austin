"""Facebook-reel (1080x1920) "Nieuwjaar van uur tot uur" met storm Eric, ICON-D2.

  A. Kaart  - klok loopt van oudejaarsavond tot vrijdag middernacht: regen, sneeuw, kern (L),
              onderschrift per fase en vijf plaatsen met weertype, temperatuur en windstoot
  B. Dagstrook - per plaats 24 uur in één balk, met sneeuw en hoogste windstoot

Gebruik: python render_uur_reel.py [--numbers] [--preview A<uren sinds start> | B<seconde> ...]
Invoer: data/eric/icond2.npz (scripts/models/extract_region.py, STEP=0.03). FRAMES_DIR bewaart beelden.
"""
import os
import subprocess
import sys
from datetime import datetime, timezone
from multiprocessing import get_context

import cv2
import matplotlib.pyplot as plt
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter

import plot_snow_prob as sp
import render_eric_reel as er
from plot_snow_prob import GOLD, GREY, MONT_B, MONT_XB, NAVY, OUTLINE, PANEL, ROB, ROB_B, WHITE
from render_eric_reel import CET, FPS, H, RAIN, SNOW, W, ax_px, clock, ts, value

OUT = os.path.join(sp.ROOT, "output", "nieuwjaar_uur_tot_uur_reel.mp4")
FRAMES = os.environ.get("FRAMES_DIR", os.path.join(sp.ROOT, "output", "_uur_frames"))
START, END = ts("2026-12-31T21:00"), ts("2027-01-01T23:00")       # 22:00 tot 24:00 Belgische tijd
DAY0 = ts("2026-12-31T23:00")                                     # vrijdag 00:00
SEC_PER_H, LEAD, HOLD_A, HOLD_B = 1.25, 0.3, 0.8, 3.7     # basistempo; alles wordt daarna gelijk
TOTAL = 60.0                                              # vertraagd (of versneld) tot deze duur
LON0, LAT0, MAP_TOP, MAP_H = -0.68, 49.2, 402, 640
LAT1 = LAT0 + 4.41; LON1 = LON0 + 1000 / MAP_H * 4.41 / .6225
TITLE, SUB = "NIEUWJAAR", "Van uur tot uur met storm Eric"
PTS = {"Oostende": (51.23, 2.92), "Gent": (51.05, 3.72), "Antwerpen": (51.22, 4.40), "Brussel": (50.85, 4.35),
       "Luik": (50.63, 5.57), "Botrange": (50.50, 6.09), "Luxemburg": (49.61, 6.13), "Utrecht": (52.09, 5.12)}
TILES = ["Oostende", "Brussel", "Botrange", "Luxemburg", "Utrecht"]
OTHER = {"Londen": (51.51, -.13), "Keulen": (50.94, 6.96), "Parijs": (48.86, 2.35)}
KIND = {"droog": ("#33505f", WHITE), "regen": ("#2f8fe8", WHITE), "natte sneeuw": ("#a5cdea", "#0b1a24"), "sneeuw": ("#ffffff", "#0b1a24")}
# (vanaf uur sinds 22:00, kop, regel)
PHASES = [
    (0.0, "OUDEJAARSAVOND", "Grotendeels droog, maar aan zee waait het stevig"),
    (1.75, "MIDDERNACHT: VUURWERK!", "Rukwinden van 30 tot 45 km/u, aan zee rond 60"),
    (5.0, "EEN RUSTIGE NACHT", "Meestal droog, 3 tot 5 graden buiten de Ardennen"),
    (10.0, "ERIC KOMT ERAAN", "Regen vanuit het westen, sneeuw in de Ardennen"),
    (14.0, "VOLOP SNEEUW IN DE ARDENNEN", "Elders vooral regen, met rukwinden tot 70 km/u"),
    (18.2, "DE KERN TREKT OVER BELGIË", "Rond de kern weinig wind, in Nederland kans op natte sneeuw"),
    (21.4, "NOG ÉÉN LAATSTE UITHAAL", "Aan zee 70 tot 90 km/u, later weer sneeuw in de Ardennen"),
]
CARD = ("Vrijdag 1 januari, van 00:00 tot 24:00", "JOUW DAG IN ÉÉN OOGOPSLAG", "Elk blokje is één uur. Ligt = op de grond om middernacht",
        "Andere modellen: Botrange valt 14-18 cm, Oostende 70-80 km/u.", "Volg de waarschuwingen van KMI, KNMI en MeteoLux.")
G = {}


def kind(p, s):
    return "droog" if p < .1 else "sneeuw" if s / p > .7 else "natte sneeuw" if s / p > .25 else "regen"


def load():
    d = dict(np.load(os.path.join(er.DATA, "icond2.npz")))
    d["precip"] = np.clip(d["precip"], 0, None); d["snow"] = np.clip(np.minimum(d["snow"], d["precip"]), 0, None)
    im = [np.uint8(np.clip(np.log1p(gaussian_filter(p, 2) * 4) / np.log1p(24), 0, 1) * 255) for p in d["precip"]]
    d["flow"] = [cv2.GaussianBlur(cv2.calcOpticalFlowFarneback(a, b, None, .5, 5, 45, 4, 7, 1.5, 0), (0, 0), 9)
                 for a, b in zip(im[:-1], im[1:])]
    tr = er.track(d, "2027-01-01T10:00", 5); keep = tr[:, 1] < LON1 + .1
    keep = np.arange(len(tr)) <= np.where(keep)[0][-1]; d["tr"] = tr
    d["px"], d["py"], d["pp"] = (PchipInterpolator(tr[keep, 0], tr[keep, c]) for c in (1, 2, 3)); d["tend"] = tr[keep, 0][-1]
    r = datetime.strptime(str(d["run"]), "%Y/%m/%d/%H%MZ").replace(tzinfo=timezone.utc).astimezone(CET)
    er.G["run"] = "Model: ICON-D2 (2 km)  |  run %s %d %s %02d:00" % (sp.DAYS[r.weekday()], r.day, sp.MONTHS[r.month - 1], r.hour)
    G["d"] = d; G["p"] = {n: {k: value(d, d[k], *q) for k in ("precip", "snow", "gust", "t2m", "depth")} for n, q in PTS.items()}
    G["day"] = np.where((d["time"] > DAY0) & (d["time"] <= DAY0 + 86400))[0]
    assert len(G["day"]) == 24


def fit(ax, fig, x, y, txt, font, color):
    """Gecentreerde tekst die kan worden getypt zonder te verspringen."""
    q = ax.text(x, y, txt, fontproperties=font, ha="center", alpha=0); b = q.get_window_extent(fig.canvas.get_renderer()); q.remove()
    assert b.width < 990, (txt, b.width)
    return ax.text(b.x0 - ax.get_window_extent().x0, y, "", fontproperties=font, color=color, va="center")


def setup_a():
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY); er.chrome(fig, SUB, TITLE)
    s = ax_px(fig, 340, 58); d = G["d"]
    A = dict(fig=fig, day=s.text(40, 29, "", fontproperties=MONT_XB(32), color=WHITE, va="center"),
             clk=s.text(318, 29, "", fontproperties=MONT_XB(44), color=GOLD, va="center"))
    for x, cm, n in ((590, RAIN, "regen"), (830, SNOW, "sneeuw")):
        c = fig.add_axes([x / W, 1 - 377 / H, 80 / W, 16 / H]); c.set_axis_off()
        c.imshow(np.linspace(0, 1, 100)[None], cmap=cm, aspect="auto")
        s.text(x + 92, 29, n, fontproperties=ROB_B(21), color=WHITE, va="center")
    ax = fig.add_axes([40 / W, 1 - (MAP_TOP + MAP_H) / H, 1000 / W, MAP_H / H]); er.basemap(ax, False)
    h = (d["lon"][1] - d["lon"][0]) / 2
    A["im"] = ax.imshow(np.zeros((2, 2, 4)), origin="lower", aspect="auto", interpolation="bilinear", zorder=1,
                        extent=[d["lon"][0] - h, d["lon"][-1] + h, d["lat"][0] - h, d["lat"][-1] + h])
    ax.set_xlim(LON0, LON1); ax.set_ylim(LAT0, LAT1); A["ax"] = ax; A["con"] = None
    for n, (la, lo) in {**{k: PTS[k] for k in TILES}, **OTHER}.items():
        if LAT0 < la < LAT1:
            ax.plot(lo, la, "o", ms=6, color=GOLD if n in TILES else WHITE, mec="#0b1a24", mew=1, zorder=5)
            ax.text(lo + .1, la + .03, n, fontproperties=ROB_B(16), color=WHITE, va="bottom", path_effects=OUTLINE, zorder=6)
    A["tr"], = ax.plot([], [], color=GOLD, lw=3, alpha=.85, zorder=7)
    A["L"] = ax.text(0, 0, "L", fontproperties=MONT_XB(58), color="#e5262b", ha="center", va="center", path_effects=OUTLINE,
                     zorder=8, clip_on=True)
    A["hpa"] = ax.text(.985, .965, "", transform=ax.transAxes, fontproperties=MONT_B(22), color=GOLD, ha="right", va="top",
                       path_effects=OUTLINE, zorder=9)
    c = ax_px(fig, 1052, 98, 40, 1000); c.add_patch(plt.Rectangle((0, 0), 1000, 98, color=PANEL))
    A["cap"] = [(fit(c, fig, 500, 68, a, MONT_XB(29), GOLD), a, fit(c, fig, 500, 26, b, ROB_B(23), WHITE), b) for _, a, b in PHASES]
    A["tile"] = {}
    for i, n in enumerate(TILES):
        t = ax_px(fig, 1160, 190, 40 + i * 202, 192); t.add_patch(plt.Rectangle((0, 0), 192, 190, color=PANEL))
        t.text(96, 171, n, fontproperties=ROB_B(20), color=WHITE, ha="center", va="center")
        bx = plt.Rectangle((8, 118), 176, 34, color=WHITE); t.add_patch(bx)
        A["tile"][n] = (bx, t.text(96, 134, "", fontproperties=ROB_B(18), ha="center", va="center"),
                        t.text(96, 90, "", fontproperties=MONT_XB(25), color=WHITE, ha="center", va="center"),
                        t.text(96, 40, "", fontproperties=MONT_XB(25), color=GOLD, ha="center", va="center"))
        t.text(96, 67, "temperatuur", fontproperties=ROB(12), color=GREY, ha="center", va="center")
        t.text(96, 16, "windstoot km/u", fontproperties=ROB(12), color=GREY, ha="center", va="center")
    A["tl"] = er.timeline(fig, 1362, START, END); G["A"] = A


def draw_a(hours):
    A, d = G["A"], G["d"]; t = START + hours * 3600
    a, b = clock(t); A["day"].set_text(a); A["clk"].set_text(b); A["tl"](t)
    p, s, m = er.at(d, t); A["im"].set_data(er.rgba(p, s, 2))
    if A["con"] is not None:
        A["con"].remove()
    A["con"] = A["ax"].contour(d["lon"], d["lat"], gaussian_filter(m, 4), levels=np.arange(940, 1040, 4), colors="white",
                               linewidths=1, alpha=.45, zorder=4)
    on = d["tr"][0, 0] <= t <= d["tend"]; x, y = (float(d[k](t)) for k in ("px", "py")) if on else (0, 0)
    A["L"].set_visible(on and LON0 + .15 < x < LON1 - .2); A["L"].set_position((x, y))
    A["hpa"].set_text("kern %.0f hPa" % d["pp"](t) if on and LON0 < x < LON1 else "")
    h = np.linspace(d["tr"][0, 0], min(max(t, d["tr"][0, 0]), d["tend"]), 80); A["tr"].set_data(d["px"](h), d["py"](h))
    now = max(i for i, q in enumerate(PHASES) if hours >= q[0] - 1e-9)
    for i, (x1, t1, x2, t2) in enumerate(A["cap"]):
        n = int((hours - PHASES[i][0]) * SEC_PER_H * 34) if i == now else 0
        x1.set_text(t1[:n] + ("|" if 0 < n < len(t1) else "")); n = max(0, n - len(t1) - 3)
        x2.set_text(t2[:n] + ("|" if 0 < n < len(t2) else ""))
    k = min(np.searchsorted(d["time"], t, "right"), len(d["time"]) - 1)      # hoeveelheden gelden voor het uur dat loopt
    for n, (bx, k1, tt, gg) in A["tile"].items():
        q = G["p"][n]; w = kind(q["precip"][k], q["snow"][k]); bg, fg = KIND[w]
        bx.set_facecolor(bg); bx.set_edgecolor(bg); k1.set_text(w); k1.set_color(fg)
        v = round(float(np.interp(t, d["time"], q["t2m"]))); tt.set_text("%d°" % v); gg.set_text("%.0f" % q["gust"][k])
    return A["fig"]


# ------------------------------------------------------------------ B: dagstrook
X0, CW = 214, 22.5                                       # begin en breedte van de uurblokjes


def card():
    it, t = [], .3

    def typed(txt, cps, gap=.2, **k):
        nonlocal t
        it.append(dict(k="type", t0=t, dur=len(txt) / cps, txt=txt, **k)); t += len(txt) / cps + gap
    it.append(dict(k="panel", t0=0, top=352, h=190, side=-1)); t = .65
    for y, f, c, txt, cps in zip((152, 95, 36), (ROB_B(24), MONT_XB(34), ROB_B(24)), (WHITE, GOLD, WHITE), CARD, (32, 20, 32)):
        typed(txt, cps, top=352, h=190, y=y, x=W / 2, font=f, color=c)
    it.append(dict(k="head", t0=t, top=556, h=76, side=0)); t += .5
    for i, n in enumerate(PTS):
        it.append(dict(k="row", t0=t, top=636 + i * 76, h=68, side=-1 if i % 2 == 0 else 1, name=n)); t += .5
    t += .6
    typed(CARD[3], 34, top=1258, h=54, y=27, x=W / 2, font=ROB_B(23), color=GOLD)
    typed(CARD[4], 36, top=1312, h=50, y=25, x=W / 2, font=ROB_B(20), color=WHITE)
    typed("Natte sneeuw zakt in en smelt deels: er ligt minder dan er valt.  Bron: DWD ICON-D2 via Open-Meteo", 60, gap=0,
          top=1372, h=40, y=20, x=W / 2, font=ROB(15), color=GREY)
    return it, t


def draw_b(t):
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=NAVY); er.chrome(fig, SUB, TITLE); axes = {}
    for i in card()[0]:
        if t < i["t0"]:
            continue
        key = (i["top"], i["h"]); a = axes.get(key) or axes.setdefault(key, ax_px(fig, *key)); el = t - i["t0"]
        if i["k"] == "type":
            n = len(i["txt"]) if el >= i["dur"] else int(el / i["dur"] * len(i["txt"]))
            x = fit(a, fig, i["x"], i["y"], i["txt"], i["font"], i["color"]); x.set_text(i["txt"][:n] + ("|" if el < i["dur"] else ""))
            continue
        if i["k"] == "head":
            x = 214
            for w, (bg, _) in KIND.items():
                a.add_patch(plt.Rectangle((x, 46), 26, 20, color=bg)); a.text(x + 34, 55, w, fontproperties=ROB_B(16), color=WHITE, va="center")
                x += 70 + len(w) * 10.5
            for h in range(0, 25, 6):
                a.text(X0 + h * CW, 14, "%02d:00" % h, fontproperties=ROB_B(15), color=GREY, ha="center", va="center")
            a.text(856, 52, "sneeuw (cm)", fontproperties=ROB_B(16), color=GOLD, ha="center", va="center")
            for x, l1, l2 in ((812, "valt", ""), (900, "ligt", ""), (992, "stoot", "km/u")):
                a.text(x, 38 if l2 else 24, l1, fontproperties=ROB_B(16), color=GOLD, ha="center", va="center")
                a.text(x, 14, l2, fontproperties=ROB_B(15), color=GOLD, ha="center", va="center")
            continue
        off = (1 - min(el / .6, 1)) ** 3 * W * i["side"]
        a.add_patch(plt.Rectangle((40 + off, 0), W - 80, i["h"], color=PANEL))
        if i["k"] == "row":
            q = G["p"][i["name"]]; D = G["day"]
            a.text(54 + off, i["h"] / 2, i["name"], fontproperties=ROB_B(21), color=WHITE, va="center")
            for j, k in enumerate(D):
                a.add_patch(plt.Rectangle((X0 + j * CW + off + 1, 12), CW - 2, i["h"] - 24, color=KIND[kind(q["precip"][k], q["snow"][k])][0]))
            a.text(812 + off, i["h"] / 2, sp.cm_text(q["snow"][D].sum()), fontproperties=MONT_XB(25), color="#a5cdea", ha="center", va="center")
            a.text(900 + off, i["h"] / 2, sp.cm_text(q["depth"][D[-1]]), fontproperties=MONT_XB(25), color=WHITE, ha="center", va="center")
            a.text(992 + off, i["h"] / 2, "%.0f" % q["gust"][D].max(), fontproperties=MONT_XB(26), color=GOLD, ha="center", va="center")
    return fig


def numbers():
    d = G["d"]; print(er.G["run"]); print("kern", " | ".join("%s %.0f %.1fN %.1fE" % (clock(x[0])[1], x[3], x[2], x[1]) for x in d["tr"]))
    for a, (h, t1, t2) in enumerate(PHASES):
        e = PHASES[a + 1][0] if a + 1 < len(PHASES) else 26
        K = [k for k in range(len(d["time"])) if START + h * 3600 < d["time"][k] <= START + e * 3600]
        print("\n%s - %s  %s / %s" % (clock(START + h * 3600)[1], clock(START + e * 3600)[1], t1, t2))
        print("  " + " | ".join("%s %s stoot %.0f-%.0f T %.0f..%.0f" % (n, "".join(kind(q["precip"][k], q["snow"][k])[0] for k in K), q["gust"][K].min(),
              q["gust"][K].max(), q["t2m"][K].min(), q["t2m"][K].max()) for n, q in G["p"].items()))
    print(); [print("%-10s sneeuw valt %.1f ligt %.1f stoot %.0f" % (n, q["snow"][G["day"]].sum(), q["depth"][G["day"][-1]], q["gust"][G["day"]].max())) for n, q in G["p"].items()]


def one(key):
    s, x = key; p = os.path.join(FRAMES, "%s_%.5f.png" % key)
    if not os.path.exists(p):
        fig = draw_a(x) if s == "A" else draw_b(x)
        fig.savefig(p, dpi=100, facecolor=NAVY, pil_kwargs={"compress_level": 1})
        if s == "B":
            plt.close(fig)
    return p


def main():
    os.makedirs(FRAMES, exist_ok=True); cv2.setNumThreads(1); load()
    if "--numbers" in sys.argv:
        numbers(); return
    er.geo(); setup_a()
    if "--preview" in sys.argv:
        for a in sys.argv[sys.argv.index("--preview") + 1:]:
            print(one((a[0], float(a[1:]))))
        return
    hrs = (END - START) / 3600; dur = card()[1]
    slow = TOTAL / (LEAD + hrs * SEC_PER_H + HOLD_A + dur + HOLD_B); n = lambda sec: int(round(sec * slow * FPS))
    seq = [("A", 0.0)] * n(LEAD) + [("A", x) for x in np.linspace(0, hrs, n(hrs * SEC_PER_H))] + [("A", hrs)] * n(HOLD_A)
    seq += [("B", x) for x in np.linspace(0, dur, n(dur))]; seq += [("B", dur + 1)] * (int(TOTAL * FPS) - len(seq))
    print("vertraging x%.3f" % slow); uniq = sorted(set(seq))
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
