"""E48 - Phase 7: why do the witness-flagged sentinels flip? Predictions: PREDICTIONS_PHASE7.md, E48 (committed
before any E48 job).

Targets: every qubit the E46 scan of this machine flagged by the witness only (own readout clean, e0 and e1 < 0.10),
plus 10 healthy controls (the lowest-numbered sentinels with E46 leak below the machine median and e0 < 0.02).
One job per machine, equal shots:
  quiet_free_A/B   every qubit of colour class A (or B) runs H, waits T, H; the other class stays in |0>
  quiet_echo_A/B   the same with an X in the middle of the wait (spin echo)
  active_free_r*   the targets' E46 patches re-run as in E46 (blocks live next to the sentinel)
  active_echo_r*   the same, with the sentinel's spin echo during the block
  cal_0, cal_1     the standard readout check on all qubits
T = 2 x 192 dt = 1.536 us, the block's scheduled duration (1.488 us) rounded up to a 16-dt multiple.
Usage: python experiments/e48_why.py plan|run <backend> [shots] ; python experiments/e48_why.py score
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from qiskit import qasm2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.record import RESULTS, save  # noqa
from lab.tiling import (N, bit_rates, calibration_circuit, check_isa, compile_block, pack, patch_marginals,  # noqa
                        ramsey_circuit, round_circuit, round_circuit_echo, two_coloring)

HALF_DT = 192
THR = 0.10


def targets(backend_name):
    scan = json.loads((RESULTS / "E46_E47_scan.json").read_text())
    r = [x for x in scan["runs"] if x["backend"] == backend_name and x["tag"] == "E46"][0]
    pq = r["per_qubit"]
    flagged = sorted(int(q) for q, v in pq.items() if v["witness_flag"] and max(v["e0"], v["e1"]) < 0.10)
    med = r["median_leak_raw"]
    controls = sorted(int(q) for q, v in pq.items() if v["leak_raw"] and np.mean(v["leak_raw"]) < med
                      and v["e0"] < 0.02 and not v["witness_flag"])[:10]
    patch_of = {}
    for p in r["patches"]:
        if p["circuit"] != "isolated" and p["sentinel"] not in patch_of:
            patch_of[p["sentinel"]] = (p["sentinel"], tuple(p["block"]))
    return flagged, controls, [patch_of[q] for q in flagged + controls], r


def build(backend, flagged, controls, patches):
    n = backend.num_qubits
    edges = {tuple(sorted(e)) for e in backend.coupling_map.get_edges()}
    A, Bc = two_coloring(edges, n)
    blk = compile_block()["circuit"]
    rounds = pack(patches)
    c = {"quiet_free_A": ramsey_circuit(n, A, HALF_DT, False), "quiet_free_B": ramsey_circuit(n, Bc, HALF_DT, False),
         "quiet_echo_A": ramsey_circuit(n, A, HALF_DT, True), "quiet_echo_B": ramsey_circuit(n, Bc, HALF_DT, True)}
    for i, r in enumerate(rounds):
        c[f"active_free_r{i}"] = round_circuit(n, r, blk)
        c[f"active_echo_r{i}"] = round_circuit_echo(n, r, blk, HALF_DT)
    c["cal_0"] = calibration_circuit(n, list(range(n)), False)
    c["cal_1"] = calibration_circuit(n, list(range(n)), True)
    meta = dict(flagged=flagged, controls=controls, colour_A=A, colour_B=Bc, half_dt=HALF_DT,
                rounds=[[[s, list(b)] for s, b in r] for r in rounds])
    return c, meta


def score_run(raw, e46):
    n, meta, C = raw["num_qubits"], raw["meta"], raw["counts"]
    e0 = bit_rates(C["cal_0"], n)
    e1 = 1 - bit_rates(C["cal_1"], n)
    quiet = {}
    for kind in ("free", "echo"):
        for cls in ("A", "B"):
            qs = meta[f"colour_{cls}"]
            rates = bit_rates(C[f"quiet_{kind}_{cls}"], len(qs))
            for j, q in enumerate(qs):
                quiet.setdefault(q, {})[kind] = float(rates[j])
    active = {}
    for i, r in enumerate(meta["rounds"]):
        for kind in ("free", "echo"):
            P = patch_marginals(C[f"active_{kind}_r{i}"], len(r))
            for j, (s, blk) in enumerate(r):
                active.setdefault(s, {})[kind] = float(P[j][1::2].sum())
    pq = e46["per_qubit"]
    rows = {}
    for q in meta["flagged"] + meta["controls"]:
        rows[q] = dict(group="flagged" if q in meta["flagged"] else "control", e46=float(np.mean(pq[str(q)]["leak_raw"])),
                       active_free=active[q]["free"], active_echo=active[q]["echo"],
                       quiet_free=quiet[q]["free"], quiet_echo=quiet[q]["echo"], e0=float(e0[q]), e1=float(e1[q]))
        v = rows[q]
        if v["group"] == "flagged":
            src = "neighbours" if v["quiet_free"] < THR else "own"
            fix = (v["active_echo"] < THR) if src == "neighbours" else (v["quiet_echo"] < THR)
            v["type"] = f"{src}, {'echo fixes it' if fix else 'echo does not fix it'}"
    F = [v for v in rows.values() if v["group"] == "flagged"]
    Cn = [v for v in rows.values() if v["group"] == "control"]
    allq = np.array([quiet[q]["free"] for q in range(n)])
    out = dict(backend=raw["backend"], job_id=raw["job_id"], rows=rows,
               quiet_all={q: dict(free=quiet[q]["free"], echo=quiet[q]["echo"], e0=float(e0[q])) for q in range(n)},
               types={t: sum(v.get("type") == t for v in F) for t in sorted({v["type"] for v in F})})
    out["E48a"] = dict(n=len(F), share_quiet_ok=float(np.mean([v["quiet_free"] < THR for v in F])) if F else None,
                       median_quiet_free_all=float(np.median(allq)), median_e46_all=e46["median_leak_raw"])
    out["E48a"]["pass"] = (out["E48a"]["share_quiet_ok"] >= 0.5 and
                           out["E48a"]["median_quiet_free_all"] <= out["E48a"]["median_e46_all"]) if F else None
    out["E48b"] = dict(share_active_echo_ok=float(np.mean([v["active_echo"] < THR for v in F])) if F else None)
    out["E48b"]["pass"] = out["E48b"]["share_active_echo_ok"] >= 0.5 if F else None
    out["E48c"] = dict(share_flag_persists=float(np.mean([v["active_free"] >= THR for v in F])) if F else None)
    out["E48c"]["pass"] = out["E48c"]["share_flag_persists"] >= 0.7 if F else None
    ok = [all(v[k] < THR for k in ("active_free", "active_echo", "quiet_free", "quiet_echo")) for v in Cn]
    out["E48d"] = dict(n=len(Cn), share_clean_everywhere=float(np.mean(ok)))
    out["E48d"]["pass"] = out["E48d"]["share_clean_everywhere"] >= 0.9
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd in ("plan", "run"):
        from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
        service = QiskitRuntimeService()
        backend = service.backend(sys.argv[2])
        flagged, controls, patches, _ = targets(backend.name)
        circs, meta = build(backend, flagged, controls, patches)
        for k, c in circs.items():
            print(f"{k:15s} cz={c.count_ops().get('cz', 0):4d} clbits={c.num_clbits:3d} "
                  f"isa_problems={len(check_isa(c, backend.target))}")
        print("flagged", flagged, "controls", controls, "active rounds", len(meta["rounds"]))
        if cmd == "run":
            shots = int(sys.argv[3]) if len(sys.argv) > 3 else 4096
            names = list(circs)
            job = SamplerV2(mode=backend).run([circs[k] for k in names], shots=shots)
            print("submitted job", job.job_id(), flush=True)
            res = job.result()
            counts = {k: res[i].data[list(res[i].data.keys())[0]].get_counts() for i, k in enumerate(names)}
            raw = dict(backend=backend.name, num_qubits=backend.num_qubits, job_id=job.job_id(), shots=shots,
                       finished_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), meta=meta, counts=counts,
                       qasm={k: qasm2.dumps(circs[k]) for k in names})
            out = RESULTS / f"E48_hw_{backend.name}_{job.job_id()}.json"
            out.write_text(json.dumps(raw))
            print("saved", out.name)
    elif cmd == "score":
        t0 = time.time()
        scan = json.loads((RESULTS / "E46_E47_scan.json").read_text())
        runs = []
        for p in sorted(RESULTS.glob("E48_hw_*.json")):
            raw = json.loads(p.read_text())
            e46 = [x for x in scan["runs"] if x["backend"] == raw["backend"] and x["tag"] == "E46"][0]
            r = score_run(raw, e46)
            runs.append(r)
            print(r["backend"], {k: r[k]["pass"] for k in ("E48a", "E48b", "E48c", "E48d")}, r["types"])
        save("E48_why", __file__, dict(runs=runs), t0)
