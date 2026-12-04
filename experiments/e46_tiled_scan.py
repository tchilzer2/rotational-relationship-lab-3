"""E46 / E47 - Phase 7: a whole-chip health scan from tiled plane-17 field readouts. Predictions: PREDICTIONS_PHASE7.md
(committed before any job is submitted).

One job per machine, 9 circuits, equal shots (SamplerV2 needs equal shots across the pubs of one job):
  round_0 .. round_5  wide circuits; each packs ~30 disjoint patches (sentinel + 3-qubit block, lab/tiling.py), and the
                      sentinels rotate until every qubit of the chip has been a sentinel at least once;
  isolated            one patch of round_0 alone on the chip (the tiling-crosstalk control);
  cal_0, cal_1        the standard readout check on every qubit at once: all |0>, and all |1> (X on every qubit).
Usage:
  python experiments/e46_tiled_scan.py plan <backend>               build + check the circuits; submits nothing
  python experiments/e46_tiled_scan.py run <backend> <tag> [shots]  submit one job, wait, save raw data (tag: E46 or E47)
  python experiments/e46_tiled_scan.py score                        score every saved run
"""
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from qiskit import qasm2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.record import RESULTS, save  # noqa
from lab.tiling import (EXACT, N, bit_rates, calibration_circuit, check_isa, compile_block, measmap, mitigate,  # noqa
                        patch_marginals, plan_rounds, round_circuit)

PLAN_SEED = 7
KNOWN = {"ibm_fez": [123], "ibm_marrakesh": [39]}   # the two faults found in Phase 6


def build(backend):
    edges = {tuple(sorted(e)) for e in backend.coupling_map.get_edges()}
    rounds, left = plan_rounds(edges, backend.num_qubits, seed=PLAN_SEED)
    B = compile_block()
    n = backend.num_qubits
    circs = {f"round_{i}": round_circuit(n, r, B["circuit"]) for i, r in enumerate(rounds)}
    # the isolated control: the round-0 patch whose sentinel is nearest the middle of the chip, alone
    iso = min(rounds[0], key=lambda sp: abs(sp[0] - n // 2))
    circs["isolated"] = round_circuit(n, [iso], B["circuit"])
    allq = list(range(n))
    circs["cal_0"] = calibration_circuit(n, allq, False)
    circs["cal_1"] = calibration_circuit(n, allq, True)
    meta = dict(rounds=[[[s, list(b)] for s, b in r] for r in rounds], uncovered=left, isolated=[iso[0], list(iso[1])],
                block_cz=B["cz"], block_qasm=qasm2.dumps(B["circuit"]), block_measmap=measmap(B["circuit"]), block_tv_exact=B["tv_exact"])
    return circs, meta


def snapshot(backend):
    t = backend.target
    out = dict(backend=backend.name, readout_error={}, sx_error={}, t1_us={}, t2_us={}, cz_error={})
    for q in range(backend.num_qubits):
        out["readout_error"][q] = t["measure"][(q,)].error
        out["sx_error"][q] = t["sx"][(q,)].error
        qp = backend.qubit_properties(q)
        out["t1_us"][q] = qp.t1 * 1e6 if qp.t1 else None
        out["t2_us"][q] = qp.t2 * 1e6 if qp.t2 else None
    for (a, b) in t["cz"]:
        out["cz_error"][f"{a}-{b}"] = t["cz"][(a, b)].error
    try:
        out["properties_last_update"] = str(backend.properties().last_update_date)
    except Exception:
        pass
    return out


def spearman(x, y):
    rx = np.argsort(np.argsort(x)); ry = np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1])


tv = lambda a, b: 0.5 * float(np.abs(np.asarray(a) - np.asarray(b)).sum())


def score_run(raw):
    n = raw["num_qubits"]
    meta = raw["meta"]
    e0 = bit_rates(raw["counts"]["cal_0"], n)            # P(read 1 | prepared 0), per physical qubit
    e1 = 1 - bit_rates(raw["counts"]["cal_1"], n)        # P(read 0 | prepared 1)
    mm = {int(j): int(q) for j, q in meta["block_measmap"].items()}   # block bit j -> block line position
    patches = []
    names = [f"round_{i}" for i in range(len(meta["rounds"]))] + ["isolated"]
    for name in names:
        plist = meta["rounds"][int(name.split("_")[1])] if name.startswith("round") else [meta["isolated"]]
        P = patch_marginals(raw["counts"][name], len(plist))
        for i, (s, blk) in enumerate(plist):
            phys = [s] + [blk[mm[j]] for j in range(3)]   # k bit j -> physical qubit
            unmitigable = any(e0[q] + e1[q] >= 0.5 for q in phys)   # a stuck qubit: inverting its readout is meaningless
            M = P[i].copy() if unmitigable else mitigate(P[i], [e0[q] for q in phys], [e1[q] for q in phys])
            even = P[i][0::2] / max(P[i][0::2].sum(), 1e-12)   # block outcome k' given sentinel read 0
            patches.append(dict(
                circuit=name, sentinel=s, block=blk, qubits=phys, unmitigable=unmitigable,
                leak_raw=float(P[i][1::2].sum()), leak_mit=float(M[1::2].sum()),
                tv_raw=tv(P[i], EXACT), tv_mit=tv(M, EXACT),
                tv_block=tv(even, EXACT[0::2] / EXACT[0::2].sum()),
                P8_mit=float(M[8]), h_est=8 * math.sqrt(max(M[8], 0)), H_est=8 * (1 - math.sqrt(max(M[0], 0))),
                max_fault=float(max(max(e0[q], e1[q]) for q in phys)),
                block_fault=float(max(max(e0[q], e1[q]) for q in blk))))
    tiled = [p for p in patches if p["circuit"] != "isolated"]
    snap = raw["calibration"]
    listed = {int(q): v for q, v in snap["readout_error"].items()}
    # per-qubit table
    perq = {}
    for q in range(n):
        reads = [p["leak_raw"] for p in tiled if p["sentinel"] == q]
        perq[q] = dict(e0=float(e0[q]), e1=float(e1[q]), listed_readout=listed.get(q),
                       t1_us=snap["t1_us"].get(str(q), snap["t1_us"].get(q)),
                       t2_us=snap["t2_us"].get(str(q), snap["t2_us"].get(q)),
                       leak_raw=reads, leak_mit=[p["leak_mit"] for p in tiled if p["sentinel"] == q])
    lk = np.array([np.mean(v["leak_raw"]) for v in perq.values() if v["leak_raw"]])
    med = float(np.median(lk))
    thr = max(0.10, 2 * med)
    for q, v in perq.items():
        v["witness_flag"] = bool(v["leak_raw"]) and float(np.mean(v["leak_raw"])) >= thr
        v["readout_flag"] = max(v["e0"], v["e1"]) >= 0.10
        v["listed_flag"] = v["listed_readout"] is not None and v["listed_readout"] >= 0.10
    sent = [q for q in perq if perq[q]["leak_raw"]]
    L = np.array([np.mean(perq[q]["leak_raw"]) for q in sent])
    E0 = np.array([perq[q]["e0"] for q in sent])
    Lmit = np.array([np.mean(perq[q]["leak_mit"]) for q in sent])
    r = dict(backend=raw["backend"], job_id=raw["job_id"], tag=raw["tag"], shots=raw["shots"],
             usage_seconds=raw.get("usage_seconds"), n_patches_tiled=len(tiled), n_sentinels=len(sent),
             median_leak_raw=med, witness_threshold=thr, patches=patches, per_qubit=perq)
    # ---------------- predictions ----------------
    clean = [p for p in tiled if p["max_fault"] < 0.10]
    r["E46a"] = dict(clean_patches=len(clean),
                     share_h_rounds_to_2=float(np.mean([1.5 <= p["h_est"] < 2.5 for p in clean])),
                     median_tv_mit=float(np.median([p["tv_mit"] for p in clean])))
    r["E46a"]["pass"] = r["E46a"]["share_h_rounds_to_2"] >= 0.80 and r["E46a"]["median_tv_mit"] <= 0.10
    gross = [p for p in tiled if p["block_fault"] >= 0.30 and max(e0[p["sentinel"]], e1[p["sentinel"]]) < 0.10]
    rho_bt = spearman([p["tv_block"] for p in tiled], [p["leak_mit"] for p in tiled])
    r["E46b"] = dict(patches_with_gross_block_fault=len(gross),
                     their_sentinel_leaks=[p["leak_raw"] for p in gross],
                     spearman_blockTV_vs_leak_mit=rho_bt)
    r["E46b"]["pass"] = all(p["leak_raw"] <= 0.10 for p in gross) and abs(rho_bt) < 0.3
    r["E46c"] = dict(spearman_leak_vs_e0=spearman(L, E0),
                     share_leak_at_least_e0_minus_001=float(np.mean(L >= E0 - 0.01)))
    r["E46c"]["pass"] = r["E46c"]["spearman_leak_vs_e0"] >= 0.4 and r["E46c"]["share_leak_at_least_e0_minus_001"] >= 0.95
    bad0 = [q for q in sent if perq[q]["e0"] >= 0.10]
    r["E46d"] = dict(qubits_e0_ge_010=bad0, flagged=[q for q in bad0 if perq[q]["witness_flag"]])
    r["E46d"]["pass"] = (len(bad0) == len(r["E46d"]["flagged"])) if bad0 else None
    known = KNOWN.get(raw["backend"], [])
    r["E46e"] = {str(q): dict(witness_flag=perq[q]["witness_flag"], leak_raw=perq[q]["leak_raw"], e0=perq[q]["e0"],
                              e1=perq[q]["e1"], listed=perq[q]["listed_readout"],
                              agrees_with_own_cal=perq[q]["witness_flag"] == (perq[q]["e0"] >= 0.10))
                 for q in known}
    r["E46e_pass"] = (all(v["witness_flag"] for v in r["E46e"].values()),
                      all(v["agrees_with_own_cal"] for v in r["E46e"].values())) if known else None
    iso = [p for p in patches if p["circuit"] == "isolated"][0]
    twin = [p for p in tiled if p["circuit"] == "round_0" and p["sentinel"] == iso["sentinel"]][0]
    r["E46f"] = dict(isolated=dict(leak_raw=iso["leak_raw"], tv_mit=iso["tv_mit"]),
                     tiled=dict(leak_raw=twin["leak_raw"], tv_mit=twin["tv_mit"]),
                     d_leak=abs(iso["leak_raw"] - twin["leak_raw"]), d_tv=abs(iso["tv_mit"] - twin["tv_mit"]))
    r["E46f"]["pass"] = r["E46f"]["d_leak"] <= 0.02 and r["E46f"]["d_tv"] <= 0.04
    twice = [q for q in sent if len(perq[q]["leak_raw"]) >= 2]
    a = np.array([perq[q]["leak_raw"][0] for q in twice]); b = np.array([perq[q]["leak_raw"][1] for q in twice])
    r["E46g"] = dict(n=len(twice), pearson=float(np.corrcoef(a, b)[0, 1]) if len(twice) > 2 else None)
    r["E46g"]["pass"] = r["E46g"]["pearson"] is not None and r["E46g"]["pearson"] >= 0.7
    # exploratory
    own = {q: (perq[q]["e0"] + perq[q]["e1"]) / 2 for q in perq}
    r["E46h"] = dict(
        listed_vs_own_off_by_005=[q for q in perq if perq[q]["listed_readout"] is not None
                                  and abs(own[q] - perq[q]["listed_readout"]) > 0.05],
        witness_flagged=[q for q in perq if perq[q]["witness_flag"]],
        witness_flagged_listed_healthy=[q for q in perq if perq[q]["witness_flag"]
                                        and (perq[q]["listed_readout"] or 0) < 0.05],
        readout_flagged=[q for q in perq if perq[q]["readout_flag"]])
    t2 = np.array([perq[q]["t2_us"] or np.nan for q in sent], float)
    ok = ~np.isnan(t2)
    r["E46i"] = dict(spearman_leak_mit_vs_T2=spearman(Lmit[ok], t2[ok]) if ok.sum() > 3 else None,
                     median_leak_mit=float(np.median(Lmit)), median_e0=float(np.median(E0)))
    return r


def compare_runs(runs):
    """E47: the same machine scanned twice; per-qubit leak correlation and flag stability."""
    out = {}
    by = {}
    for r in runs:
        by.setdefault(r["backend"], []).append(r)
    for bk, rs in by.items():
        e46 = [r for r in rs if r["tag"] == "E46"]
        e47 = [r for r in rs if r["tag"] == "E47"]
        if not e46 or not e47:
            continue
        a, b = e46[0]["per_qubit"], e47[0]["per_qubit"]
        qs = [q for q in a if a[q]["leak_raw"] and b[q]["leak_raw"]]
        x = np.array([np.mean(a[q]["leak_raw"]) for q in qs]); y = np.array([np.mean(b[q]["leak_raw"]) for q in qs])
        fa = {q for q in qs if a[q]["witness_flag"]}; fb = {q for q in qs if b[q]["witness_flag"]}
        jac = len(fa & fb) / len(fa | fb) if fa | fb else None
        out[bk] = dict(n=len(qs), pearson=float(np.corrcoef(x, y)[0, 1]), flags_first=sorted(fa),
                       flags_second=sorted(fb), jaccard=jac,
                       pass_=float(np.corrcoef(x, y)[0, 1]) >= 0.6 and (jac is None or jac >= 0.5))
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd in ("plan", "run", "fetch"):
        from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
        service = QiskitRuntimeService()
        backend = service.backend(sys.argv[2])
        circs, meta = build(backend)
        for k, c in circs.items():
            bad = check_isa(c, backend.target)
            print(f"{k:9s} qubits used={len({c.find_bit(q).index for i in c.data for q in i.qubits}):3d} "
                  f"cz={c.count_ops().get('cz', 0):4d} depth={c.depth():3d} clbits={c.num_clbits:3d} isa_problems={len(bad)}")
        print("rounds", [len(r) for r in meta["rounds"]], "uncovered", meta["uncovered"], "block cz", meta["block_cz"])
    if cmd in ("run", "fetch"):
            tag = sys.argv[3]
            names = list(circs)
            snap = snapshot(backend)
            if cmd == "run":
                shots = int(sys.argv[4]) if len(sys.argv) > 4 else 4096
                job = SamplerV2(mode=backend).run([circs[k] for k in names], shots=shots)
                print("submitted job", job.job_id(), flush=True)
            else:   # collect a job already submitted by `run` (same deterministic circuits; snapshot taken now)
                job = service.job(sys.argv[4])
                shots = 4096
                snap["note"] = "calibration snapshot taken at fetch time, not at submission"
            res = job.result()
            counts = {k: res[i].data[list(res[i].data.keys())[0]].get_counts() for i, k in enumerate(names)}
            usage = None
            try:
                usage = job.usage()
            except Exception:
                pass
            raw = dict(backend=backend.name, num_qubits=backend.num_qubits, tag=tag, job_id=job.job_id(), shots=shots,
                       submitted_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), usage_seconds=usage,
                       calibration=snap, meta=meta, counts=counts,
                       qasm={k: qasm2.dumps(circs[k]) for k in names})
            out = RESULTS / f"{tag}_hw_{backend.name}_{job.job_id()}.json"
            out.write_text(json.dumps(raw))
            print("saved", out.name, "usage seconds", usage)
    elif cmd == "score":
        t0 = time.time()
        runs = [score_run(json.loads(p.read_text())) for p in sorted(RESULTS.glob("E4[67]_hw_*.json"))]
        for r in runs:
            print(r["tag"], r["backend"], "median leak", round(r["median_leak_raw"], 4),
                  {k: r[k].get("pass") for k in ("E46a", "E46b", "E46c", "E46d", "E46f", "E46g")}, "E46e", r["E46e_pass"])
        save("E46_E47_scan", __file__, dict(runs=runs, replication=compare_runs(runs)), t0)
