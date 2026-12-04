"""Phase 7 final analysis: every verdict, every job, and the cross-run findings, recomputed from the stored files.

  python experiments/phase7_final_analysis.py fetch   # once: IBM job records (creation time, charged QPU seconds)
  python experiments/phase7_final_analysis.py         # build results/PHASE7_final_analysis.json (offline)

Readings are recomputed from raw counts with code written for this script (not the lab's or the doctor's), and
compared with the stored scores, as an independent check.
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.stats import mannwhitneyu

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
M = ("ibm_fez", "ibm_kingston", "ibm_marrakesh")
PRED_COMMITS = {"E46": "10d9bcb", "E47": "10d9bcb", "E48": "f7eda2f", "E49": "7c02efe", "E50": "d738ad4",
                "E51": "ae2543f"}


def jload(p):
    return json.loads(Path(p).read_text())


def one(pattern):
    f = sorted(glob.glob(str(RES / pattern)))
    assert len(f) == 1, (pattern, f)
    return f[0]


def b(x):
    return {"True": True, "False": False}.get(x, x) if isinstance(x, str) else x


# ---------------- jobs ----------------

def all_jobs():
    jobs = []
    for f in sorted(glob.glob(str(RES / "E4[6-9]_hw_*.json"))):
        d = jload(f)
        jobs.append((Path(f).name[:3], d["backend"], d["job_id"]))
    for t in ("E50", "E51"):
        d = jload(one(f"{t}_cqd_kingston/check_*.json"))
        jobs.append((t, d["backend"], d["job_id"]))
    return sorted(jobs)


def fetch():
    from qiskit_ibm_runtime import QiskitRuntimeService
    svc = QiskitRuntimeService()
    out = []
    for tag, be, jid in all_jobs():
        m = svc.job(jid).metrics()
        out.append(dict(experiment=tag, backend=be, job_id=jid, created_utc=m["timestamps"]["created"],
                        finished_utc=m["timestamps"]["finished"],
                        qpu_charge_seconds=m["usage"]["qpu_charge_time_seconds"],
                        circuits_execution_seconds=round(m.get("circuits_execution_time_ns", 0) / 1e9, 3)))
    (RES / "PHASE7_job_metadata.json").write_text(json.dumps(out, indent=1))
    print("saved", len(out), "job records")


def commit_utc(h):
    s = subprocess.check_output(["git", "-C", str(ROOT), "show", "-s", "--format=%cI", h], text=True).strip()
    return dt.datetime.fromisoformat(s).astimezone(dt.timezone.utc)


def utc(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


# ---------------- independent readings ----------------

def ones_rate(counts, bit):
    t = o = 0
    for k, c in counts.items():
        t += c
        o += c * ((int(k, 2) >> bit) & 1)
    return o / t


def scan(tag, machine="ibm_kingston"):
    """Per-qubit leak, worst readout error and block neighbours, from raw counts."""
    if tag in ("E46", "E47"):
        raw = jload(one(f"{tag}_hw_{machine}_*.json"))
        rounds, r0, r1 = raw["meta"]["rounds"], "cal_0", "cal_1"
    else:
        rep = jload(one(f"{tag}_cqd_kingston/check_*.json"))
        raw = jload(one(f"{tag}_cqd_kingston/rawcounts_*.json"))
        rounds, r0, r1 = rep["spec"]["rounds"], "readout_0", "readout_1"
    L, blocks = {q: [] for q in range(156)}, {q: set() for q in range(156)}
    for i, rnd in enumerate(rounds):
        for j, (s, blk) in enumerate(rnd):
            L[s].append(ones_rate(raw["counts"][f"round_{i}"], 4 * j))
            blocks[s] |= set(blk)
    leak = {q: float(np.mean(v)) for q, v in L.items() if v}
    e0 = {q: ones_rate(raw["counts"][r0], q) for q in range(156)}
    e1 = {q: 1 - ones_rate(raw["counts"][r1], q) for q in range(156)}
    return dict(leak=leak, ro={q: max(e0[q], e1[q]) for q in range(156)}, e0=e0, blocks=blocks, rounds=rounds)


def status(s, rules="0.1.1"):
    thr = max(0.10, 2 * float(np.median(list(s["leak"].values()))))
    strong = max(0.15, thr + 0.05)
    out = {}
    for q in range(156):
        ro, lk = s["ro"][q], s["leak"][q]
        if ro >= 0.10:
            out[q] = "readout fault" if ro >= strong or rules == "0.1.0" else "borderline"
        elif lk >= thr:
            out[q] = "phase fault" if lk >= strong or rules == "0.1.0" else "borderline"
        else:
            out[q] = "healthy"
    return out, thr


def main():
    meta = jload(RES / "PHASE7_job_metadata.json")
    sc = jload(RES / "E46_E47_scan.json")
    runs = {(r["tag"], r["backend"]): r for r in sc["runs"]}
    w = {r["backend"]: r for r in jload(RES / "E48_why.json")["runs"]}
    dr = {r["backend"]: r for r in jload(RES / "E49_drift.json")["runs"]}
    e50, e51 = jload(RES / "E50_score.json"), jload(RES / "E51_score.json")
    A = {}

    # 1. verdicts
    V = []
    for m in M:
        r = runs[("E46", m)]
        for k in "abcdfg":
            V.append(("E46" + k, m, b(r["E46" + k]["pass"])))
        if r["E46e"]:
            (q, v), = r["E46e"].items()
            V.append(("E46e", m, bool(v["witness_flag"] and v["agrees_with_own_cal"])))
    for m in M:
        V.append(("E47", m, b(sc["replication"][m]["pass_"])))
    for m in M:
        V += [("E48" + k, m, b(w[m]["E48" + k]["pass"])) for k in "abcd"]
    for m in M:
        V += [("E49" + k, m, b(dr[m]["E49" + k]["pass"])) for k in "abc"]
    V += [("E50" + k, "ibm_kingston", b(e50["E50" + k]["pass"])) for k in "abcd"]
    V += [("E51" + k, "ibm_kingston", b(e51["E51" + k]["pass"])) for k in "abc"]
    assert all(v[2] in (True, False) for v in V)
    A["verdicts"] = dict(total=len(V), passed=sum(v[2] for v in V), failed=sum(not v[2] for v in V),
                         failures=[f"{i} {m}" for i, m, p in V if not p],
                         table=[dict(id=i, machine=m, passed=p) for i, m, p in V])

    # 2. jobs: created after predictions; QPU seconds
    J = []
    for j in meta:
        c, p = utc(j["created_utc"]), commit_utc(PRED_COMMITS[j["experiment"]])
        J.append(dict(j, predictions_commit_utc=p.isoformat(), created_after_predictions=c > p,
                      margin_seconds=round((c - p).total_seconds())))
    assert len(J) == 14
    A["jobs"] = dict(count=len(J), all_after_predictions=all(x["created_after_predictions"] for x in J),
                     min_margin_seconds=min(x["margin_seconds"] for x in J),
                     qpu_seconds_total=sum(x["qpu_charge_seconds"] for x in J), list=J)
    created = {(x["experiment"], x["backend"]): utc(x["created_utc"]) for x in J}
    A["E47_gap_hours"] = {m: round((created[("E47", m)] - created[("E46", m)]).total_seconds() / 3600, 2) for m in M}

    # 3. independent recount of E46/E47 (all machines) and E50/E51 (kingston) vs stored scores
    chk = {}
    for m in M:
        s1, s2 = scan("E46", m), scan("E47", m)
        f1 = {q for q, l in s1["leak"].items() if l >= max(0.10, 2 * np.median(list(s1["leak"].values())))}
        f2 = {q for q, l in s2["leak"].items() if l >= max(0.10, 2 * np.median(list(s2["leak"].values())))}
        qs = sorted(set(s1["leak"]) & set(s2["leak"]))
        r = float(np.corrcoef([s1["leak"][q] for q in qs], [s2["leak"][q] for q in qs])[0, 1])
        J_ = len(f1 & f2) / len(f1 | f2)
        st = sc["replication"][m]
        chk[m] = dict(pearson=round(r, 4), jaccard=round(J_, 4), stored_pearson=round(st["pearson"], 4),
                      stored_jaccard=round(st["jaccard"], 4),
                      match=abs(r - st["pearson"]) < 1e-6 and abs(J_ - st["jaccard"]) < 1e-6)
    K = {t: scan(t) for t in ("E46", "E50", "E47", "E51")}
    for t in ("E50", "E51"):
        rep = jload(one(f"{t}_cqd_kingston/check_*.json"))
        chk[t] = dict(max_leak_difference=max(abs(K[t]["leak"][q] - rep["qubits"][str(q)]["leak"]) for q in range(156)))
    s50, _ = status(K["E50"])
    s51, _ = status(K["E51"])
    bad = lambda x: x != "healthy"
    confirmed = [q for q in range(156) if (bad(s50[q]) and bad(s51[q])) or s51[q] in ("readout fault", "phase fault")]
    cleared = [q for q in range(156) if bad(s50[q]) and not bad(s51[q])]
    chk["E51_confirmation"] = dict(confirmed=confirmed, cleared=cleared,
                                   matches_tool=confirmed == e51["confirmation"]["confirmed"]
                                   and cleared == e51["confirmation"]["cleared"])
    assert all(chk[m]["match"] for m in M) and chk["E51_confirmation"]["matches_tool"]
    assert chk["E50"]["max_leak_difference"] < 1e-12 and chk["E51"]["max_leak_difference"] < 1e-12
    A["independent_check"] = chk

    # 4. per-machine scan figures (E46, E47 from stored scores; E50, E51 from the doctor's reports)
    F = {}
    for tag in ("E46", "E47"):
        for m in M:
            r = runs[(tag, m)]
            h = r["E46h"]
            F[f"{tag} {m}"] = dict(
                class2_share=round(r["E46a"]["share_h_rounds_to_2"], 4), median_tv=round(r["E46a"]["median_tv_mit"], 4),
                clean_patches=r["E46a"]["clean_patches"], e0_ge_010=len(r["E46d"]["qubits_e0_ge_010"]),
                e0_ge_010_flagged=len(r["E46d"]["flagged"]), repeat_pearson=round(r["E46g"]["pearson"], 4),
                repeat_n=r["E46g"]["n"], median_leak=round(r["median_leak_raw"], 4),
                witness_flagged=len(h["witness_flagged"]),
                phase_only=sorted(set(h["witness_flagged"]) - set(h["readout_flagged"])),
                flagged_but_listed_healthy=sorted(h["witness_flagged_listed_healthy"]))
    for t in ("E50", "E51"):
        rep = jload(one(f"{t}_cqd_kingston/check_*.json"))
        ka = rep["summary"]["known_answer"]
        F[f"{t} ibm_kingston"] = dict(class2_share=round(ka["read_class_number_2"] / ka["clean_patches"], 4),
                                      median_tv=round(ka["median_tv"], 4), clean_patches=ka["clean_patches"],
                                      median_leak=round(rep["summary"]["median_leak"], 4), cqd_version=rep["cqd_version"])
    A["scans"] = F
    A["scan_ranges"] = dict(
        class2_share=[min(v["class2_share"] for v in F.values()), max(v["class2_share"] for v in F.values())],
        median_tv=[min(v["median_tv"] for v in F.values()), max(v["median_tv"] for v in F.values())],
        repeat_pearson=[min(v["repeat_pearson"] for v in F.values() if "repeat_pearson" in v),
                        max(v["repeat_pearson"] for v in F.values() if "repeat_pearson" in v)],
        readout_recall=all(v["e0_ge_010"] == v["e0_ge_010_flagged"] for v in F.values() if "e0_ge_010" in v),
        whole_chip_scans=len(F))

    # 5. kingston timeline (statuses under the 0.1.1 rules, for every scan)
    order = sorted(("E46", "E50", "E47", "E51"), key=lambda t: created[(t, "ibm_kingston")])
    ST = {t: status(K[t])[0] for t in order}
    flagged_any = sorted({q for t in order for q in range(156) if ST[t][q] != "healthy"})
    rows = []
    for q in flagged_any:
        n_bad = sum(ST[t][q] != "healthy" for t in order)
        rows.append(dict(qubit=q, flagged_in=n_bad, cells={t: dict(status=ST[t][q], leak=round(K[t]["leak"][q], 3),
                                                                   worst_readout=round(K[t]["ro"][q], 3)) for t in order}))
    A["kingston_timeline"] = dict(
        order=[dict(scan=t, created_utc=created[(t, "ibm_kingston")].isoformat(),
                    tool="experiment script" if t in ("E46", "E47") else "Chilzer QPU Doctor") for t in order],
        rows=rows, flagged_in_all=[r["qubit"] for r in rows if r["flagged_in"] == len(order)],
        flagged_once=[r["qubit"] for r in rows if r["flagged_in"] == 1],
        flagged_some=[r["qubit"] for r in rows if 1 < r["flagged_in"] < len(order)])

    # 6. does the patch plan matter? (kingston; experiment-script plan vs doctor plan)
    norm = lambda R: [[[s, list(x)] for s, x in r] for r in R]
    same_exp, same_cqd = norm(K["E46"]["rounds"]) == norm(K["E47"]["rounds"]), norm(K["E50"]["rounds"]) == norm(K["E51"]["rounds"])
    L = {t: K[t]["leak"] for t in K}
    within = [abs(L["E46"][q] - L["E47"][q]) for q in range(156)] + [abs(L["E50"][q] - L["E51"][q]) for q in range(156)]
    expm = {q: (L["E46"][q] + L["E47"][q]) / 2 for q in range(156)}
    cqdm = {q: (L["E50"][q] + L["E51"][q]) / 2 for q in range(156)}
    between = {q: abs(expm[q] - cqdm[q]) for q in range(156)}
    avgro = {q: np.mean([K[t]["ro"][q] for t in K]) for q in range(156)}
    badq = {q for q in range(156) if avgro[q] >= 0.15 or min(L[t][q] for t in L) >= 0.3}
    he = {q: bool(K["E46"]["blocks"][q] & badq) for q in range(156)}
    hc = {q: bool(K["E50"]["blocks"][q] & badq) for q in range(156)}
    grp = [q for q in range(156) if he[q] != hc[q] and q not in badq]
    rest = [q for q in range(156) if he[q] == hc[q] and q not in badq]
    signed = [(expm[q] - cqdm[q]) * (1 if he[q] else -1) for q in grp]
    A["plan_dependence"] = dict(
        plans_differ=norm(K["E46"]["rounds"]) != norm(K["E50"]["rounds"]), each_plan_repeats_exactly=same_exp and same_cqd,
        median_change_same_plan=round(float(np.median(within)), 4),
        median_change_between_plans=round(float(np.median(list(between.values()))), 4),
        badly_faulty_qubits=sorted(badq),
        healthy_sentinels_next_to_bad_in_one_plan_only=len(grp),
        their_median_shift_toward_bad_neighbour=round(float(np.median(signed)), 4),
        mann_whitney_p=round(float(mannwhitneyu(signed, [expm[q] - cqdm[q] for q in rest]).pvalue), 3),
        largest=[dict(qubit=q, script_plan=round(expm[q], 3), doctor_plan=round(cqdm[q], 3),
                      bad_neighbour_script_plan=sorted(K["E46"]["blocks"][q] & badq),
                      bad_neighbour_doctor_plan=sorted(K["E50"]["blocks"][q] & badq))
                 for q in sorted(range(156), key=lambda q: -between[q])[:12]])

    # 7. causes of the phase-only flags (E46 -> E48 -> E49)
    C = {}
    for m in M:
        for q, v in w[m]["rows"].items():
            if v["group"] != "flagged":
                continue
            e = dr[m]["rows"].get(q)
            t = v["type"]
            if t == "own, echo fixes it":
                drift = e is not None and e["leak"][0] < 0.10 and max(e["leak"][1:]) - e["leak"][0] > 0.05
                cause = "frequency drift" if drift else "fails with no wait"
            elif t.startswith("own"):
                cause = "echo cannot cancel"
            else:
                cause = "crosstalk"
            C.setdefault(cause, {}).setdefault(m, []).append(dict(
                qubit=int(q), quiet_free=round(v["quiet_free"], 3), quiet_echo=round(v["quiet_echo"], 3),
                e0=round(v["e0"], 3), offset_khz=round(e["df_khz"], 1) if e and cause == "frequency drift" else None,
                waits_leak=[round(x, 3) for x in e["leak"]] if e else None))
    A["causes"] = dict(by_cause={c: {m: sorted(l, key=lambda x: x["qubit"]) for m, l in d.items()} for c, d in C.items()},
                       counts={c: {m: len(l) for m, l in d.items()} for c, d in C.items()},
                       totals={c: sum(len(l) for l in d.values()) for c, d in C.items()},
                       phase_only_total=sum(len(l) for d in C.values() for l in d.values()))
    offs = [x["offset_khz"] for d in C.get("frequency drift", {}).values() for x in d]
    A["causes"]["drift_offsets_khz_range"] = [min(offs), max(offs)]
    A["causes"]["chip_qubits_with_wait_growth"] = {m: dr[m]["chip"] for m in M}

    # 8. Thomas's two Phase 6 qubits
    A["phase6_qubits"] = {f"{tag} {m} q{q}": dict(flagged=v["witness_flag"], leak=v["leak_raw"], e0=round(v["e0"], 4),
                                                  e1=round(v["e1"], 4))
                          for tag in ("E46", "E47") for m in ("ibm_fez", "ibm_marrakesh")
                          for q, v in runs[(tag, m)]["E46e"].items()}

    A["notes"] = [
        "E49's prediction text says the targets were 'fez 11, kingston 4, marrakesh 3'; the committed code chose them by "
        "a fixed rule (E48 type 'own, echo fixes it'), which gave kingston 5 (including q130). Verdicts are unaffected.",
        "The 'submitted_utc' stored in E46_hw_ibm_marrakesh is the time its results were fetched after a stuck queue; "
        "the job's creation time from IBM (in 'jobs') is used here.",
        "Statuses in the kingston timeline use the 0.1.1 rules (borderline below max(0.15, flag line + 0.05)) for all four "
        "scans, so they compare alike.",
    ]
    (RES / "PHASE7_final_analysis.json").write_text(json.dumps(A, indent=1, default=str))
    print("verdicts", A["verdicts"]["passed"], "/", A["verdicts"]["total"], "| jobs", A["jobs"]["count"],
          "all after predictions:", A["jobs"]["all_after_predictions"], "| QPU s", A["jobs"]["qpu_seconds_total"])
    print("independent check: all match")
    print("scan ranges", A["scan_ranges"])
    print("kingston: all", A["kingston_timeline"]["flagged_in_all"], "once", A["kingston_timeline"]["flagged_once"],
          "some", A["kingston_timeline"]["flagged_some"])
    print("plan:", {k: v for k, v in A["plan_dependence"].items() if k != "largest"})
    print("causes", A["causes"]["totals"], A["causes"]["counts"], "offsets", A["causes"]["drift_offsets_khz_range"])
    print("E47 gaps (h)", A["E47_gap_hours"])
    print("phase 6 qubits", A["phase6_qubits"])


if __name__ == "__main__":
    fetch() if sys.argv[1:] == ["fetch"] else main()
