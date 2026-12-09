#!/usr/bin/env python3
"""Make the silicon bring-up chart from test/results (written by test/hil.py)."""

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
OUT = os.path.join(HERE, "..", "docs", "silicon_transfer.png")

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#8a8a8a"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def load(name):
    return np.loadtxt(os.path.join(RES, name), delimiter=",", skiprows=1)


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(TEXT2)
    ax.tick_params(colors=TEXT2, labelsize=9)
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def main():
    r = json.load(open(os.path.join(RES, "hil_results.json")))
    sw = r["gates"]["1"]["sweep"]
    lim = r["limits"]
    up, dn, b0 = load("gate1_b1_up.csv"), load("gate1_b1_down.csv"), load("gate1_b0.csv")
    vt = (sw["vt_rising"] + sw["vt_falling"]) / 2

    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": TEXT})
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.9), gridspec_kw={"width_ratios": [3, 2]})

    # A: full sweep
    style(a)
    a.axvspan(lim["VIL_MAX"], lim["VIH_MIN"], color="#f2f2f2", zorder=0)
    for x in (lim["VIL_MAX"], lim["VIH_MIN"]):
        a.axvline(x, color=TEXT2, lw=1, ls=(0, (3, 3)))
    a.text(lim["VIL_MAX"] - 0.04, 1.65, "VIL max 0.8 V", rotation=90, ha="right",
           va="center", fontsize=8, color=TEXT2)
    a.text(lim["VIH_MIN"] + 0.04, 1.65, "VIH min 2.0 V", rotation=90, ha="left",
           va="center", fontsize=8, color=TEXT2)
    a.plot(b0[:, 1], b0[:, 2], color=GREY, lw=2)
    a.plot(up[:, 1], up[:, 2], color=BLUE, lw=2)
    a.text(2.75, 3.05, "B1 = 0", color=TEXT2, fontsize=9, ha="center")
    a.text(2.75, 0.2, "B1 = 1", color=TEXT, fontsize=9, ha="center")
    a.plot([vt], [sw["y_mid"]], "o", ms=8, mfc=BLUE, mec="white", mew=2, zorder=5)
    a.annotate(f"switches at {vt:.2f} V", (vt, sw["y_mid"]), (vt + 0.12, 2.25),
               fontsize=9, color=TEXT, arrowprops=dict(arrowstyle="-", color=TEXT2, lw=0.8))
    a.set_xlim(-0.05, 3.35)
    a.set_ylim(-0.2, 3.6)
    a.set_xlabel("A1 input (V)", fontsize=9, color=TEXT2)
    a.set_ylabel("Y1 output (V)", fontsize=9, color=TEXT2)
    a.set_title("Gate 1 transfer curve", fontsize=11, loc="left", color=TEXT)

    # B: zoom on the transition, up vs down
    style(b)
    m = lambda d: (d[:, 1] > 1.2) & (d[:, 1] < 1.45)
    b.plot(up[m(up), 1], up[m(up), 2], color=BLUE, lw=2, marker="o", ms=5,
           mec="white", mew=1)
    b.plot(dn[m(dn), 1], dn[m(dn), 2], color=ORANGE, lw=2, marker="s", ms=5,
           mec="white", mew=1, ls=(0, (4, 2)))
    b.text(1.215, 2.9, "A1 rising", color=TEXT, fontsize=9)
    b.plot([1.205], [2.95], marker="o", color=BLUE, ms=6, ls="none")
    b.text(1.215, 2.55, "A1 falling", color=TEXT, fontsize=9)
    b.plot([1.205], [2.6], marker="s", color=ORANGE, ms=6, ls="none")
    hyst = 1e3 * (sw["vt_rising"] - sw["vt_falling"])
    b.text(1.44, 1.9, f"rising {sw['vt_rising']:.3f} V\nfalling {sw['vt_falling']:.3f} V\n"
           f"difference {hyst:.0f} mV", fontsize=8, color=TEXT2, ha="right")
    b.set_xlim(1.19, 1.45)
    b.set_ylim(-0.2, 3.6)
    b.set_xlabel("A1 input (V)", fontsize=9, color=TEXT2)
    b.set_title(f"Zoom, {int(sw['step']*1e3)} mV steps", fontsize=11, loc="left", color=TEXT)

    fig.tight_layout()
    fig.savefig(OUT, dpi=150, facecolor="white")
    print(OUT)


if __name__ == "__main__":
    main()
