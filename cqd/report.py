"""Reports: a plain-text summary, the JSON record, and a chip map (PNG)."""
from __future__ import annotations

import json
from pathlib import Path


def text_check(rep: dict, name: str, extra: dict | None = None) -> str:
    s = rep["summary"]
    ka = s["known_answer"]
    lines = [f"Chilzer QPU Doctor - check of {name}",
             f"  qubits checked as sentinels : {s['sentinels']} of {s['qubits']}",
             f"  known answer (class number 2): {ka['read_class_number_2']} of {ka['clean_patches']} clean patches"
             + (f", median distance from exact {ka['median_tv']:.3f}" if ka["median_tv"] is not None else ""),
             f"  median sentinel leak        : {s['median_leak']:.3f} (flag at {s['flag_threshold']:.3f})",
             f"  healthy                     : {s['healthy']}",
             f"  readout faults ({len(s['readout_faults'])})         : {s['readout_faults']}",
             f"  phase faults ({len(s['phase_faults'])})           : {s['phase_faults']}",
             f"  borderline ({len(s.get('borderline', []))})             : {s.get('borderline', [])}  (just over the line; may not repeat)"]
    if "missed_by_listed_calibration" in s:
        lines.append(f"  not visible in the listed calibration: {s['missed_by_listed_calibration']}")
    c = rep.get("confirmation")
    if c:
        lines += [f"  compared with the previous check ({c['previous_check']}):",
                  f"    confirmed ({len(c['confirmed'])}) : {c['confirmed']}",
                  f"    new since then : {c['new']}",
                  f"    cleared        : {c['cleared']}"]
    else:
        lines.append("  first check of this machine here: run `cqd check` again later to confirm the flags")
    if extra:
        lines += [f"  {k}: {v}" for k, v in extra.items()]
    lines.append("  Next: `cqd diagnose` explains the phase faults (crosstalk, frequency drift or noise);"
                 " `cqd avoid` lists the qubits to keep circuits off.")
    return "\n".join(lines)


def text_diagnose(d: dict, name: str) -> str:
    lines = [f"Chilzer QPU Doctor - diagnosis of {name}", f"  causes: {d['causes']}"]
    for q, v in sorted(d["targets"].items(), key=lambda kv: int(kv[0])):
        extra = f", offset ~{v['offset_khz']:.0f} kHz" if v.get("offset_khz") is not None else ""
        lines.append(f"  qubit {int(q):4d}: {v['cause']}{extra}")
    offs = d["frequency_offsets_khz"]
    if offs:
        big = sorted(offs.items(), key=lambda kv: -kv[1])[:10]
        lines.append("  largest frequency offsets on the chip (kHz): "
                     + ", ".join(f"q{int(q)} {v:.0f}" for q, v in big))
    lines.append("  " + d["note"])
    return "\n".join(lines)


def save(obj: dict, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float))
    return path


def chip_map(rep: dict, edges, path: Path, title: str):
    """Qubits coloured by sentinel leak; faults ringed and numbered. Heron r2 (156 qubits) gets its true layout;
    other chips a spring layout."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    n = rep["summary"]["qubits"]
    pos = _heron_coords(edges) if n == 156 else _spring(edges, n)
    ramp = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
    bounds = [0, 0.03, 0.05, 0.075, 0.10, 0.2, 0.4, 1.01]
    fig, ax = plt.subplots(figsize=(8, 7.5))
    for a, b in edges:
        ax.plot([pos[a][0], pos[b][0]], [pos[a][1], pos[b][1]], color="#dddddd", lw=1, zorder=1)
    for q, v in rep["qubits"].items():
        q = int(q)
        lk = v["leak"] if v["leak"] is not None else 0
        ax.scatter(*pos[q], s=140, color=ramp[min(int(np.searchsorted(bounds, lk, side="right")) - 1, 6)],
                   edgecolor="white", linewidth=2, zorder=2)
        if v["status"] in ("readout fault", "phase fault", "borderline"):
            ax.scatter(*pos[q], s=320, facecolor="none", linewidth=2, zorder=3,
                       linestyle="--" if v["status"] == "borderline" else "-",
                       edgecolor={"readout fault": "#f47230", "phase fault": "#00b894", "borderline": "#8a8a8a"}[v["status"]])
            ax.annotate(str(q), pos[q], xytext=(0, 11), textcoords="offset points", ha="center", fontsize=8)
    from matplotlib.lines import Line2D
    labels = ["leak < 0.03", "0.03-0.05", "0.05-0.075", "0.075-0.10", "0.10-0.20", "0.20-0.40", "> 0.40"]
    h = [Line2D([], [], marker="o", ls="", ms=9, color=ramp[i], label=l) for i, l in enumerate(labels)]
    h += [Line2D([], [], marker="o", ls="", ms=13, mfc="none", mec="#f47230", mew=2, label="readout fault"),
          Line2D([], [], marker="o", ls="", ms=13, mfc="none", mec="#00b894", mew=2, label="phase fault"),
          Line2D([], [], marker="o", ls="", ms=13, mfc="none", mec="#8a8a8a", mew=2, label="borderline")]
    fig.legend(handles=h, loc="lower center", ncol=5, frameon=False, fontsize=9)
    ax.set_title(title, loc="left", fontsize=11)
    ax.set_aspect("equal"); ax.axis("off")
    fig.tight_layout(rect=(0, 0.11, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return path


def _heron_coords(edges):
    up = {b: a for a, b in edges if b - a != 1 and b % 20 >= 16}
    pos = {}
    for q in range(156):
        r, i = divmod(q, 20)
        pos[q] = (i, -2 * r) if i < 16 else (None, -(2 * r + 1))
    for q in range(156):
        if pos[q][0] is None:
            pos[q] = (pos[up[q]][0], pos[q][1])
    return pos


def _spring(edges, n):
    import rustworkx as rx
    g = rx.PyGraph()
    g.add_nodes_from(range(n))
    g.add_edges_from_no_data([tuple(e) for e in edges])
    p = rx.spring_layout(g, seed=1)
    return {q: (float(p[q][0]), float(p[q][1])) for q in range(n)}
