"""Phase 7 figures, drawn from the stored results (run from the repository root):
    python experiments/phase7_figures.py
writes charts/p7_kingston_timeline.png, p7_causes.png and p7_drift_fringes.png (the E46 charts come from make_charts_phase7.py).
Colours: the reference categorical palette (validated: adjacent CVD dE >= 11.8); every coloured mark also carries a
text label, so no reading depends on colour alone.
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

OUT = Path("charts")
OUT.mkdir(exist_ok=True)
A = json.load(open("results/PHASE7_final_analysis.json"))
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10, "text.color": INK,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": AXIS})


def fig1_timeline():
    K = A["kingston_timeline"]
    rows = {r["qubit"]: r for r in K["rows"]}
    persistent = K["flagged_in_all"]
    once = [q for q in (6, 73, 87, 102, 45, 78, 120) if q in rows] + K["flagged_some"]
    scans = [("E46", "17:15"), ("E50", "18:50"), ("E47", "19:31"), ("E51", "19:49")]
    tool = {"E46": "scan script", "E50": "cqd 0.1.0", "E47": "scan script", "E51": "cqd 0.1.1"}
    style = {"readout fault": (ORANGE, "#ffffff", "R", "-"), "phase fault": (AQUA, "#ffffff", "P", "-"),
             "borderline": ("#efefef", INK, "b", "--"), "healthy": ("#ffffff", INK2, "", "-")}
    order = persistent + [None] + once
    fig, ax = plt.subplots(figsize=(7.2, 7.6))
    y = 0
    for q in order:
        if q is None:
            y += 0.9
            continue
        for x, (s, _) in enumerate(scans):
            c = rows[q]["cells"][s]
            fill, txt, letter, ls = style[c["status"]]
            ax.add_patch(Rectangle((x + 0.04, -y - 0.92), 0.92, 0.84, facecolor=fill, linewidth=1.2, linestyle=ls,
                                   edgecolor=("#8a8a8a" if c["status"] == "borderline" else
                                              GRID if c["status"] == "healthy" else fill)))
            ax.text(x + 0.5, -y - 0.5, f"{letter} {c['leak']:.2f}".strip(), ha="center", va="center", color=txt,
                    fontsize=9.5, fontweight="bold" if letter in ("R", "P") else "normal")
        ax.text(-0.12, -y - 0.5, f"q{q}", ha="right", va="center", color=INK, fontsize=9.5)
        y += 1
    ax.text(-1.15, 0.25, f"Flagged in all four checks ({len(persistent)})", ha="left", va="bottom", color=INK,
            fontsize=10, fontweight="bold")
    ax.text(-1.15, -len(persistent) - 0.62, f"Flagged in one or two checks ({len(once)})", ha="left", va="bottom", color=INK,
            fontsize=10, fontweight="bold")
    for x, (s, t) in enumerate(scans):
        ax.text(x + 0.5, 1.35, f"{t} UTC", ha="center", va="bottom", fontsize=10, color=INK)
        ax.text(x + 0.5, 0.95, f"{s} · {tool[s]}", ha="center", va="bottom", fontsize=8, color=INK2)
    ax.set_xlim(-1.2, 4.05)
    ax.set_ylim(-y - 1.9, 2.3)
    ax.axis("off")
    ax.set_title("ibm_kingston, 2026-12-04: the same qubits in four whole-chip checks", loc="left", fontsize=11.5,
                 color=INK, pad=4)
    leg = [("R", ORANGE, "readout fault"), ("P", AQUA, "phase fault"), ("b", "#efefef", "borderline"),
           ("", "#ffffff", "healthy")]
    for i, (l, col, name) in enumerate(leg):
        x0 = -1.15 + i * 1.3
        ax.add_patch(Rectangle((x0, -y - 1.55), 0.32, 0.42, facecolor=col, linewidth=1.2,
                               linestyle="--" if name == "borderline" else "-",
                               edgecolor="#8a8a8a" if name == "borderline" else GRID if name == "healthy" else col))
        ax.text(x0 + 0.16, -y - 1.34, l, ha="center", va="center", fontsize=8.5,
                color="#ffffff" if l in ("R", "P") else INK, fontweight="bold")
        ax.text(x0 + 0.42, -y - 1.34, name, ha="left", va="center", fontsize=9, color=INK2)
    ax.text(-1.15, -y - 1.95, "Number in each cell: sentinel leak (share of shots reading the forbidden outcome).",
            fontsize=8.5, color=INK2, va="top")
    fig.savefig(OUT / "p7_kingston_timeline.png", dpi=160, bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)


def fig2_causes():
    C = A["causes"]
    causes = [("frequency drift", "frequency drift (echo cancels it)", BLUE),
              ("echo cannot cancel", "noise (echo cannot cancel it)", ORANGE),
              ("crosstalk", "crosstalk from neighbouring gates", AQUA),
              ("fails with no wait", "fails even with no wait", YELLOW)]
    chips = ["ibm_fez", "ibm_kingston", "ibm_marrakesh"]
    fig, ax = plt.subplots(figsize=(7.6, 3.0))
    for i, m in enumerate(chips):
        left = 0
        for key, _, col in causes:
            v = C["counts"][key].get(m, 0)
            if v:
                ax.barh(i, v, left=left, height=0.56, color=col, edgecolor="#ffffff", linewidth=2)
                ax.text(left + v / 2, i, str(v), ha="center", va="center", fontsize=9.5,
                        color=INK if col == YELLOW else "#ffffff", fontweight="bold")
                left += v
        ax.text(left + 0.3, i, f"{left} qubits", va="center", fontsize=9.5, color=INK2)
    ax.set_yticks(range(len(chips)), chips)
    ax.invert_yaxis()
    ax.set_xlim(0, 23.5)
    ax.tick_params(length=0)
    ax.xaxis.set_visible(False)
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(AXIS)
    ax.set_title(f"Why {C['phase_only_total']} qubits with clean readout failed the check "
                 f"({C['totals']['frequency drift']} were frequency drifts)", loc="left", fontsize=11.5, color=INK)
    h = [Rectangle((0, 0), 1, 1, color=col) for _, _, col in causes]
    fig.legend(h, [f"{lab} · {C['totals'][k]}" for k, lab, _ in causes], loc="lower left", ncol=2, frameon=False,
               fontsize=9, bbox_to_anchor=(0.02, -0.08))
    fig.tight_layout(rect=(0, 0.16, 1, 1))
    fig.savefig(OUT / "p7_causes.png", dpi=160, bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)


def fig3_fringes():
    E49 = {r["backend"]: r for r in json.load(open("results/E49_drift.json"))["runs"]}
    picks = [("ibm_fez", 82), ("ibm_fez", 49), ("ibm_marrakesh", 138), ("ibm_kingston", 149)]
    waits = np.array([0, 1.536, 3.072, 4.608])
    w = np.linspace(0, 5.0, 400)
    fig, axes = plt.subplots(1, 4, figsize=(11, 3.3), sharey=True)
    for ax, (m, q) in zip(axes, picks):
        r = E49[m]["rows"][str(q)]
        L, df = np.array(r["leak"]), r["df_khz"]
        c = L[0]
        a = max(1 - 2 * c, 0.05)
        ax.plot(w, c + a * np.sin(np.pi * df * 1e3 * w * 1e-6) ** 2, color=INK2, lw=1.5, ls="--", zorder=1)
        ax.scatter(waits[:3], L[:3], s=56, color=BLUE, edgecolor="#ffffff", linewidth=2, zorder=3)
        ax.scatter(waits[3], L[3], s=56, facecolor="#ffffff", edgecolor=BLUE, linewidth=2, zorder=3)
        ok = r["resid_last"] <= 0.10
        ax.set_title(f"{m} q{q} · Δf = {df:.1f} kHz", loc="left", fontsize=10, color=INK)
        ax.text(0.03, 0.97, ("law predicts 4.6 µs: " + f"{r['pred_last']:.2f} vs {L[3]:.2f}") +
                ("" if ok else "\n(the law misses here)"), transform=ax.transAxes, va="top", fontsize=8,
                color=INK2)
        ax.set_xticks([0, 1.5, 3.1, 4.6])
        ax.set_xlabel("wait (µs)")
        ax.set_ylim(-0.03, 1.12)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].set_ylabel("share of shots flipped")
    from matplotlib.lines import Line2D
    h = [Line2D([], [], marker="o", ls="", ms=7, color=BLUE, mec="#ffffff", label="measured (used for the fit)"),
         Line2D([], [], marker="o", ls="", ms=7, mfc="#ffffff", mec=BLUE, mew=2, label="measured (held out, predicted)"),
         Line2D([], [], color=INK2, ls="--", lw=1.5, label="steady-offset law  c + a·sin²(π·Δf·W)")]
    fig.legend(handles=h, loc="lower left", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.01, -0.02))
    fig.suptitle("Frequency drift on real hardware (E49): the flip rate mostly follows the law of a steady offset",
                 x=0.01, ha="left", fontsize=11.5, color=INK)
    fig.tight_layout(rect=(0, 0.08, 1, 0.97))
    fig.savefig(OUT / "p7_drift_fringes.png", dpi=160, bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)


if __name__ == "__main__":
    fig1_timeline()
    fig2_causes()
    fig3_fringes()
    print("wrote", sorted(p.name for p in OUT.glob("p7_*.png")))
