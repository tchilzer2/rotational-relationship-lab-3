"""Phase 7 charts from results/E46_E47_scan.json (run `e46_tiled_scan.py score` first)."""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa
import numpy as np  # noqa

ROOT = Path(__file__).resolve().parents[1]
CH = ROOT / "charts"
CH.mkdir(exist_ok=True)
D = json.loads((ROOT / "results" / "E46_E47_scan.json").read_text())
EDGES = json.loads((ROOT / "results" / "heron_r2_edges.json").read_text())

TEXT, TEXT2, GRID, SURF = "#191919", "#666666", "#dddddd", "#ffffff"
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
S1, S2, S3, NEUTRAL = "#257de0", "#f47230", "#00b894", "#b3b3b3"   # categorical slots 1-3 (validated all-pairs)
plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
                     "ytick.color": TEXT2, "axes.titlecolor": TEXT, "figure.facecolor": SURF})


def coords(q):
    """Heron r2 156-qubit layout: 8 rows of 16 (q = 20r .. 20r+15) and 7 rows of 4 connectors (20g+16 .. 20g+19)."""
    r, i = divmod(q, 20)
    if i < 16:
        return i, -2 * r
    up = [a for a, b in EDGES if b == q and a < q][0]       # the row qubit above it
    return coords(up)[0], -(2 * r + 1)


def runs(tag="E46"):
    order = {"ibm_fez": 0, "ibm_kingston": 1, "ibm_marrakesh": 2}
    return sorted([r for r in D["runs"] if r["tag"] == tag], key=lambda r: order.get(r["backend"], 9))


def category(v):
    if max(v["e0"], v["e1"]) >= 0.10:
        return "readout"
    if v["witness_flag"]:
        return "witness"
    return "normal"


def chip_maps():
    rs = runs()
    fig, axes = plt.subplots(1, len(rs), figsize=(5.6 * len(rs), 7.2))
    axes = np.atleast_1d(axes)
    for ax, r in zip(axes, rs):
        pq = r["per_qubit"]
        for a, b in EDGES:
            (x1, y1), (x2, y2) = coords(a), coords(b)
            ax.plot([x1, x2], [y1, y2], color=GRID, lw=1, zorder=1)
        leak = {int(q): float(np.mean(v["leak_raw"])) for q, v in pq.items() if v["leak_raw"]}
        bounds = [0, 0.03, 0.05, 0.075, 0.10, 0.2, 0.4, 1.01]
        for q, L in leak.items():
            x, y = coords(q)
            step = np.searchsorted(bounds, L, side="right") - 1
            cat = category(pq[str(q)])
            ax.scatter(x, y, s=150, color=BLUE_RAMP[min(step, 6)], edgecolor=SURF, linewidth=2, zorder=2)
            if cat != "normal":
                ax.scatter(x, y, s=330, facecolor="none", linewidth=2, zorder=3,
                           edgecolor=S2 if cat == "readout" else S3)
                ax.annotate(str(q), (x, y), xytext=(0, 12), textcoords="offset points", ha="center", fontsize=8,
                            color=TEXT)
        ax.set_title(f"{r['backend']}" + chr(10) + f"sentinel leak per qubit, median {r['median_leak_raw']:.3f}", loc="left", fontsize=11)
        ax.set_aspect("equal"); ax.axis("off")
    # legend (once, on the first panel)
    from matplotlib.lines import Line2D
    h = [Line2D([], [], marker="o", ls="", ms=10, color=BLUE_RAMP[i], label=lab)
         for i, lab in ((0, "leak < 0.03"), (2, "0.05 - 0.075"), (4, "0.10 - 0.20"), (6, "> 0.40"))]
    h += [Line2D([], [], marker="o", ls="", ms=14, mfc="none", mec=S2, mew=2, label="readout fault (own check >= 0.10)"),
          Line2D([], [], marker="o", ls="", ms=14, mfc="none", mec=S3, mew=2, label="flagged by the witness only")]
    fig.legend(handles=h, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(CH / "p7_chip_maps.png", dpi=150)
    plt.close(fig)


def leak_vs_readout():
    rs = runs()
    fig, axes = plt.subplots(1, len(rs), figsize=(4.6 * len(rs), 4.4), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, r in zip(axes, rs):
        pq = r["per_qubit"]
        for cat, col, lab in (("normal", NEUTRAL, "healthy"), ("readout", S2, "readout fault"),
                              ("witness", S3, "witness only")):
            pts = [(max(v["e0"], 1e-3), np.mean(v["leak_raw"])) for v in pq.values()
                   if v["leak_raw"] and category(v) == cat]
            if pts:
                x, y = zip(*pts)
                ax.scatter(x, y, s=36, color=col, edgecolor=SURF, linewidth=1, label=f"{lab} ({len(pts)})", zorder=3)
        lim = [1e-3, 1.2]
        ax.plot(lim, lim, color=TEXT2, lw=1, ls="--", zorder=1)
        ax.axhline(r["witness_threshold"], color=TEXT2, lw=1, ls=":", zorder=1)
        ax.text(1.1e-3, r["witness_threshold"] * 1.08, "witness flag", fontsize=8, color=TEXT2)
        ax.text(0.13, 0.025, "dashed:" + chr(10) + "leak = readout error", fontsize=8, color=TEXT2)
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(5e-3, 1.2)
        ax.set_xlabel("own readout check: P(read 1 | prepared 0)")
        ax.set_title(r["backend"], loc="left")
        ax.grid(color=GRID, lw=0.6); ax.legend(frameon=False, fontsize=8, loc="lower right")
    axes[0].set_ylabel("sentinel leak (parity bit read 1)")
    fig.tight_layout()
    fig.savefig(CH / "p7_leak_vs_readout.png", dpi=150)
    plt.close(fig)


def class_number():
    rs = runs()
    fig, axes = plt.subplots(1, len(rs), figsize=(4.6 * len(rs), 3.6), sharey=True)
    axes = np.atleast_1d(axes)
    bins = np.arange(0.5, 3.6, 0.1)
    for ax, r in zip(axes, rs):
        h = [p["h_est"] for p in r["patches"] if p["circuit"] != "isolated" and p["max_fault"] < 0.10]
        ax.hist(h, bins=bins, color=S1, edgecolor=SURF, linewidth=2)
        ax.axvspan(1.5, 2.5, color="#efefef", zorder=0)
        ax.axvline(2, color=TEXT, lw=1)
        share = np.mean([(1.5 <= x < 2.5) for x in h])
        ax.set_title(f"{r['backend']}: {sum(1.5 <= x < 2.5 for x in h)} of {len(h)} patches read h = 2", loc="left",
                     fontsize=10)
        ax.set_xlabel("class number estimate 8*sqrt(P(8)), exact = 2")
        ax.grid(axis="y", color=GRID, lw=0.6)
    axes[0].set_ylabel("clean patches")
    fig.tight_layout()
    fig.savefig(CH / "p7_class_number.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    chip_maps(); leak_vs_readout(); class_number()
    print("charts written:", sorted(p.name for p in CH.glob("p7_*.png")))
