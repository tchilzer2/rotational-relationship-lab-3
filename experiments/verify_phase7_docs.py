"""Check the numbers quoted in RESULTS_PHASE7.md, cqd/README.md and docs/HOW_IT_WORKS.md against the stored data.

Every claim below is (document, exact text, the value recomputed from results/). A claim fails if the text is missing
from the document or the recomputed value does not format to the quoted text. Run from the repository root:
    python experiments/verify_phase7_docs.py
"""
import glob
import json
import re
import sys

import numpy as np

sys.path.insert(0, ".")
from cqd.engine import EXACT, HIT, remainders  # noqa: E402

A = json.load(open("results/PHASE7_final_analysis.json"))
DOCS = {k: open(p, encoding="utf-8").read() for k, p in
        dict(R="RESULTS_PHASE7.md", G="cqd/README.md", H="docs/HOW_IT_WORKS.md", M="README.md").items()}
E51 = json.load(open(glob.glob("results/E51_cqd_kingston/check_*.json")[0]))
fails, n = [], 0


def claim(docs, text, ok=True, why=""):
    global n
    for d in docs:
        n += 1
        if text not in DOCS[d]:
            fails.append(f"[{d}] text not found: {text!r}")
        elif not ok:
            fails.append(f"[{d}] value does not match: {text!r} {why}")


f2 = lambda x: f"{x:.2f}"
f3 = lambda x: f"{x:.3f}"
pct = lambda x: f"{100 * x:.1f}%" if x < 1 else "100%"   # x = an exact count / clean patches (below)

# --- verdicts and jobs
v, j = A["verdicts"], A["jobs"]
claim("R", f"{v['total']} scored predictions, **{v['passed']} passed, {v['failed']} failed**")
claim("R", f"{j['count']} jobs) was charged **{j['qpu_seconds_total']} s**")
claim("R", f"All {j['count']} jobs were created after the commit")
claim("R", f"the closest margin was {j['min_margin_seconds']} s")
g = A["E47_gap_hours"]
claim("R", f"E47 ran {min(g.values()):.2f}–{max(g.values()):.2f} h after E46")
tab = {(t["id"], t["machine"]): t["passed"] for t in v["table"]}
mark = lambda b: "✓" if b else "✗"
for eid in ("E46a", "E46b", "E46c", "E46d", "E46f", "E46g", "E47", "E48a", "E48b", "E48c", "E48d", "E49a", "E49b",
            "E49c"):
    row = [l for l in DOCS["R"].splitlines() if l.startswith(f"| {eid} |")]
    want = [mark(tab[(eid, m)]) for m in ("ibm_fez", "ibm_kingston", "ibm_marrakesh")]
    got = row[0].split("|")[-4:-1] if row else []
    n += 1
    if [c.strip() for c in got] != want:
        fails.append(f"[R] verdict row {eid}: doc {got} vs data {want}")
fails_list = sorted(v["failures"])
n += 1
if len(fails_list) != 13:
    fails.append(f"failures list {fails_list}")

# --- scans
S = A["scans"]
order = [("E46", "ibm_fez"), ("E46", "ibm_kingston"), ("E46", "ibm_marrakesh"), ("E47", "ibm_fez"),
         ("E47", "ibm_kingston"), ("E47", "ibm_marrakesh")]
for tag, m in order:
    s = S[f"{tag} {m}"]
    share = round(s["class2_share"] * s["clean_patches"]) / s["clean_patches"]       # the stored share is rounded
    claim("R", f"| {tag} | {m.split('_')[1]} | {pct(share)} ({s['clean_patches']}) | {s['median_tv']:.3f} | "
               f"{s['repeat_pearson']:.3f} | {s['e0_ge_010_flagged']} / {s['e0_ge_010']} |")
    n += 1
    if s["e0_ge_010_flagged"] != s["e0_ge_010"]:
        fails.append(f"readout recall < 100% in {tag} {m}")
for tag, ver in (("E50", "0.1.0"), ("E51", "0.1.1")):
    s = S[f"{tag} ibm_kingston"]
    share = round(s["class2_share"] * s["clean_patches"]) / s["clean_patches"]
    claim("R", f"| {tag} (doctor {ver}) | kingston | {pct(share)} ({s['clean_patches']}) | {s['median_tv']:.3f} |")
r = A["scan_ranges"]
claim("RGH", f"{100 * r['class2_share'][0]:.1f}–100%", r["class2_share"][1] == 1.0)
claim("RG", f"r = {r['repeat_pearson'][0]:.3f}–{r['repeat_pearson'][1]:.3f}")
claim("H", f"r = {r['repeat_pearson'][0]:.3f}–{r['repeat_pearson'][1]:.3f}")
claim("H", f"median TV\n{r['median_tv'][0]:.3f}–{r['median_tv'][1]:.3f}")
claim("R", f"In {r['whole_chip_scans']} whole-chip scans")
ml = [s["median_leak"] for s in S.values()]
claim("H", f"leaked\n{min(ml):.3f}–{max(ml):.3f} (the chip medians in our 8 scans)")
claim("G", f"median sentinel leak        : {S['E51 ibm_kingston']['median_leak']:.3f}")
po = {m: len(S[f"E46 {m}"]["phase_only"]) for m in ("ibm_fez", "ibm_kingston", "ibm_marrakesh")}
claim("R", f"{po['ibm_fez']}, {po['ibm_kingston']} and {po['ibm_marrakesh']} in the first scans")
claim("R", f"first scans flagged {po['ibm_fez']} (fez), {po['ibm_kingston']} (kingston) and {po['ibm_marrakesh']} (marrakesh)")
lk = []
for m in po:
    sc = {(x["tag"], x["backend"]): x for x in json.load(open("results/E46_E47_scan.json"))["runs"]}[("E46", m)]
    lk += [max(sc["per_qubit"][str(q)]["leak_raw"]) for q in S[f"E46 {m}"]["phase_only"]]
claim("R", f"these leaked {min(lk):.2f}–{max(lk):.2f}")
claim("H", f"found leaked {min(lk):.2f} to {max(lk):.2f}")

# --- causes
C = A["causes"]
tot, cnt = C["totals"], C["counts"]
claim("RG", f"{tot['frequency drift']} of {C['phase_only_total']}")
claim("H", f"{C['phase_only_total']} qubits had clean readout but leaked: {tot['frequency drift']} were frequency drifts")
for key, label in (("frequency drift", "frequency drift"), ("echo cannot cancel", "noise"), ("crosstalk", "crosstalk")):
    c = [cnt[key].get(m, 0) for m in ("ibm_fez", "ibm_kingston", "ibm_marrakesh")]
    row = [l for l in DOCS["R"].splitlines() if l.startswith(f"| {label}") or l.startswith(f"| **{label}**")]
    n += 1
    if not row or [x.strip().strip("*") for x in row[0].split("|")[-5:-1]] != [str(x) for x in c] + [str(tot[key])]:
        fails.append(f"[R] causes row {label}: {row} vs {c} {tot[key]}")
lo, hi = C["drift_offsets_khz_range"]
claim("RGH", f"{lo:.1f}–{hi:.1f} kHz")
drifts = {(m.split("_")[1], d["qubit"]): d for m, L in C["by_cause"]["frequency drift"].items() for d in L}
for line in DOCS["R"].splitlines():
    mt = re.match(r"\| (fez|kingston|marrakesh) \| (\d+) \| ([\d.]+) \| ([\d. /]+) \|", line)
    if mt:
        d = drifts.get((mt.group(1), int(mt.group(2))))
        want = " / ".join(f3(x) for x in d["waits_leak"]) if d else None
        n += 1
        if not d or f"{d['offset_khz']:.1f}" != mt.group(3) or want != mt.group(4).strip():
            fails.append(f"[R] drift row {line} vs {d}")
q82 = drifts[("fez", 82)]
claim("H", "| measured leak | " + " | ".join(f3(x) for x in q82["waits_leak"]) + " |")
claim("H", f"{q82['offset_khz']:.1f} kHz")
c0 = q82["waits_leak"][0]
model = [c0 + (1 - 2 * c0) * np.sin(np.pi * q82["offset_khz"] * 1e3 * w) ** 2 for w in (0, 1.536e-6, 3.072e-6, 4.608e-6)]
claim("H", f"| sin² law, Δf = {q82['offset_khz']:.1f} kHz (c = {c0:.3f}) | " + " | ".join(f3(x) for x in model) + " |")
claim("G", f"came\n  back flipped **{100 * q82['waits_leak'][1]:.0f}%**")
claim("G", f"flipped {100 * q82['waits_leak'][3]:.0f}% of the time")
claim("H", f"wrong answer\n{100 * q82['waits_leak'][1]:.0f}% of the time")

# --- kingston timeline
K = A["kingston_timeline"]
letter = {"readout fault": "R", "phase fault": "P", "borderline": "b", "healthy": "·"}
for row in K["rows"]:
    line = [l for l in DOCS["R"].splitlines() if l.startswith(f"| {row['qubit']} |")]
    cells = [c.strip().replace("*", "").split() for c in line[0].split("|")[2:6]] if line else []
    want = [(letter[row['cells'][s]['status']], row['cells'][s]['leak']) for s in ("E46", "E50", "E47", "E51")]
    n += 1                                   # stored leaks are rounded to 3 places, so allow half a step at 2 places
    if len(cells) != 4 or any(c[0] != w[0] or abs(float(c[1]) - w[1]) > 0.0051 for c, w in zip(cells, want)):
        fails.append(f"[R] timeline q{row['qubit']}: doc {cells} vs data {want}")
    hline = [l for l in DOCS["H"].splitlines() if l.startswith(f"| {row['qubit']} |")]
    if hline:
        hw = {"readout fault": "readout", "phase fault": "phase", "borderline": "borderline", "healthy": "healthy"}
        want_h = [f"{hw[row['cells'][s]['status']]} ({row['cells'][s]['leak']:.2f})" for s in ("E46", "E50", "E47", "E51")]
        got_h = [c.strip().replace("*", "") for c in hline[0].split("|")[2:6]]
        n += 1
        if got_h != want_h:
            fails.append(f"[H] timeline q{row['qubit']}: doc {got_h} vs data {want_h}")
allq = ", ".join(map(str, K["flagged_in_all"]))
claim("RGH", allq)
n += 1
if len(K["flagged_in_all"]) != 9 or len(K["flagged_once"]) + len(K["flagged_some"]) != 8:
    fails.append(f"timeline groups {K['flagged_in_all']} {K['flagged_once']} {K['flagged_some']}")
ic = A["independent_check"]
claim("R", f"[{allq}]", ic["E51_confirmation"]["confirmed"] == K["flagged_in_all"])
claim("R", "cleared       : [" + ", ".join(map(str, ic["E51_confirmation"]["cleared"])) + "]")
claim("G", "cleared        : [" + ", ".join(map(str, E51["confirmation"]["cleared"])) + "]")
claim("G", f"confirmed ({len(E51['confirmation']['confirmed'])}) : [" + ", ".join(map(str, E51["confirmation"]["confirmed"])) + "]")
claim("R", "Per-qubit leak matched 18:50 at r = 0.906")
e51s = json.load(open("results/E51_score.json"))
n += 1
if "0.906" not in json.dumps(e51s) and "0.9058" not in json.dumps(e51s) and "0.9064" not in json.dumps(e51s):
    fails.append(f"E51 r: {json.dumps(e51s)[:300]}")
for q in (127, 130, 149):
    n += 1
    if not E51["qubits"][str(q)]["listed_readout_error"] < 0.05:
        fails.append(f"q{q} listed readout error")
claim("G", f"not visible in the listed calibration: {E51['summary']['missed_by_listed_calibration']}")

# --- plan dependence
P = A["plan_dependence"]
claim("R", f"median of {P['median_change_between_plans']:.4f}; repeating the same\n  plan moved it by {P['median_change_same_plan']:.4f}")
claim("R", f"({P['healthy_sentinels_next_to_bad_in_one_plan_only']} of them)")
claim("R", f"p = {P['mann_whitney_p']:.2f}")
L = {d["qubit"]: d for d in P["largest"]}
claim("RGH", f"{L[131]['doctor_plan']:.2f}")
claim("R", f"131 reads {L[131]['doctor_plan']:.2f} when its block contains 130 and {L[131]['script_plan']:.2f} otherwise")
claim("R", f"112 reads {L[112]['script_plan']:.2f} beside 113 and {L[112]['doctor_plan']:.2f} otherwise")
d101 = L.get(101)
claim("R", f"101 reads {d101['script_plan']:.2f} beside 121 and {d101['doctor_plan']:.2f} otherwise",
      d101["bad_neighbour_script_plan"] == [121] and L[112]["bad_neighbour_script_plan"] == [113]
      and L[131]["bad_neighbour_doctor_plan"] == [130])

# --- Phase 6 qubits
P6 = A["phase6_qubits"]
claim("R", "leak " + f"{P6['E46 ibm_fez q123']['leak'][0]:.3f} and {P6['E47 ibm_fez q123']['leak'][0]:.3f}")
claim("R", "read " + " and ".join(f3(x) for x in P6["E46 ibm_marrakesh q39"]["leak"]) + " in E46")
claim("R", " and ".join(f3(x) for x in P6["E47 ibm_marrakesh q39"]["leak"]) + " in E47")
n += 1
if not (max(P6["E46 ibm_fez q123"]["e0"], P6["E47 ibm_fez q123"]["e0"]) < 0.005 and not P6["E46 ibm_marrakesh q39"]["flagged"]
        and P6["E47 ibm_marrakesh q39"]["flagged"]):
    fails.append("phase 6 qubits")
claim("R", f"({2 * S['E46 ibm_marrakesh']['median_leak']:.3f}, twice")

# --- engine facts in HOW_IT_WORKS
r17 = remainders(17)
claim("H", "| remainder r_t | " + " | ".join(map(str, r17)) + " |")
claim("H", "| sign | " + " | ".join("−" if h < 0 else "+" for h in HIT) + " |")
fr = lambda x: "0" if x < 1e-12 else f"{round(16 * x)}/16"
claim("H", "| P(k) | " + " | ".join(fr(EXACT[k]) for k in range(0, 16, 2)) + " | **0** |", EXACT[1::2].max() < 1e-15)
claim("H", "1/17 = 0." + "".join(str(10 * x // 17) for x in r17), pow(10, 8, 17) == 16)

# --- top-level README and the E49b held-out prediction
claim("M", f"{100 * r['class2_share'][0]:.1f}–100% of clean patches")
claim("M", f"{C['phase_only_total']} qubits with clean readout")
claim("M", f"{tot['frequency drift']} frequency drifts ({lo:.1f}–{hi:.1f} kHz off, cancelled by a spin echo), "
           f"{tot['echo cannot cancel']} noise,\n  {tot['crosstalk']} crosstalk, {tot['fails with no wait']} failing")
claim("M", f"**{v['total']} predictions, committed before their jobs: {v['passed']} passed, {v['failed']} failed.**")
claim("M", f"{len(K['flagged_in_all'])} qubits were flagged in all four checks of the afternoon and "
           f"{len(K['flagged_once']) + len(K['flagged_some'])}\n  came and went")
E49 = {x["backend"]: x for x in json.load(open("results/E49_drift.json"))["runs"]}
shares = [E49[m]["E49b"]["share_sine_predicts_last"] for m in ("ibm_fez", "ibm_kingston", "ibm_marrakesh")]
claim("R", "within 0.10 for\n" + f"{100 * shares[0]:.0f}% (fez), {100 * shares[1]:.0f}% (kingston) and {100 * shares[2]:.0f}% (marrakesh)")
p0, p149 = E49["ibm_fez"]["rows"]["0"], E49["ibm_kingston"]["rows"]["149"]
claim("R", f"(predicted {p0['pred_last']:.2f} and {p149['pred_last']:.2f}, measured {p0['leak'][3]:.2f} and "
           f"{p149['leak'][3]:.2f})", p0["resid_last"] > 0.10 and p149["resid_last"] > 0.10)

print(f"{n} checks, {len(fails)} failed")
for f in fails:
    print("  FAIL", f)
sys.exit(1 if fails else 0)
