"""E49 - Phase 7: is the echo-fixable leak a frequency drift? Measure it. Predictions: PREDICTIONS_PHASE7.md, E49
(committed before any E49 job).

Every qubit of the chip, one colour class at a time (all neighbours in |0>), runs H, waits W, H, measure, at four
waits W = 0, 384, 768, 1152 dt (0, 1.536, 3.072, 4.608 us). 8 circuits per machine, no calibration circuits (W = 0
is the floor: readout plus the two H gates).
A qubit whose frequency is off by df from its drive frame gives, for a steady (coherent) drift,
    leak(W) = c + a * sin^2(pi * df * W),
with c = leak(0) and a = 1 - 2c (the readout contrast, approximated). A gate error instead gives a leak that does not
depend on W.
Usage: python experiments/e49_drift.py plan|run <backend> [shots] ; python experiments/e49_drift.py score
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from qiskit import qasm2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.record import RESULTS, save  # noqa
from lab.tiling import bit_rates, check_isa, ramsey_circuit, two_coloring  # noqa

HALVES = [0, 192, 384, 576]            # half-waits in dt; full wait = 2x
DT = 4e-9
THR = 0.10


def build(backend):
    n = backend.num_qubits
    A, B = two_coloring({tuple(sorted(e)) for e in backend.coupling_map.get_edges()}, n)
    c = {}
    for h in HALVES:
        c[f"wait{2 * h}_A"] = ramsey_circuit(n, A, h, False)
        c[f"wait{2 * h}_B"] = ramsey_circuit(n, B, h, False)
    return c, dict(colour_A=A, colour_B=B, waits_dt=[2 * h for h in HALVES])


def model(c, a, df_hz, w_s):
    return c + a * np.sin(np.pi * df_hz * w_s) ** 2


def fit_df(leaks, waits_s):
    """|df| from the two middle waits (grid search 0-325 kHz, 0.25 kHz steps; offsets above 325 kHz alias); returns df and the prediction at the last."""
    c = leaks[0]
    a = max(1 - 2 * c, 0.05)
    grid = np.arange(0, 325e3, 250.0)   # below 1/(2 x 1.536 us): higher offsets alias onto this range
    err = sum((model(c, a, grid, waits_s[i]) - leaks[i]) ** 2 for i in (1, 2))
    df = float(grid[int(np.argmin(err))])
    return df, float(model(c, a, df, waits_s[3]))


def score_run(raw, e48):
    n, meta, C = raw["num_qubits"], raw["meta"], raw["counts"]
    waits_s = [w * DT for w in meta["waits_dt"]]
    leak = {q: [0.0] * 4 for q in range(n)}
    for i, w in enumerate(meta["waits_dt"]):
        for cls in ("A", "B"):
            qs = meta[f"colour_{cls}"]
            r = bit_rates(C[f"wait{w}_{cls}"], len(qs))
            for j, q in enumerate(qs):
                leak[q][i] = float(r[j])
    rows = {}
    for q in range(n):
        df, pred = fit_df(leak[q], waits_s)
        rows[q] = dict(leak=leak[q], df_khz=df / 1e3, pred_last=pred, resid_last=abs(pred - leak[q][3]))
    drift = [int(q) for q, v in e48["rows"].items() if v.get("type") == "own, echo fixes it"]
    ctrl = [int(q) for q, v in e48["rows"].items() if v["group"] == "control"]
    out = dict(backend=raw["backend"], job_id=raw["job_id"], rows=rows, drift_qubits=drift, controls=ctrl)
    if drift:
        D = [rows[q] for q in drift]
        a1 = np.mean([v["leak"][0] < THR for v in D])
        a2 = np.mean([max(v["leak"][1:]) - v["leak"][0] > 0.05 for v in D])
        out["E49a"] = dict(share_floor_ok=float(a1), share_grows_with_wait=float(a2), **{"pass": a1 >= 0.8 and a2 >= 0.8})
        b = np.mean([v["resid_last"] <= 0.10 for v in D])
        out["E49b"] = dict(share_sine_predicts_last=float(b), **{"pass": b >= 0.7})
        out["drift_table"] = {q: dict(df_khz=rows[q]["df_khz"], leak=rows[q]["leak"]) for q in drift}
    cc = np.mean([max(rows[q]["leak"]) < THR for q in ctrl]) if ctrl else None
    out["E49c"] = dict(share_controls_clean=float(cc) if cc is not None else None, **{"pass": cc is not None and cc >= 0.9})
    allf = np.array([rows[q]["df_khz"] for q in range(n)])
    ok = np.array([max(rows[q]["leak"][1:]) - rows[q]["leak"][0] > 0.05 for q in range(n)])
    out["chip"] = dict(qubits_with_growth=int(ok.sum()), median_df_khz_of_those=float(np.median(allf[ok])) if ok.any() else None)
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd in ("plan", "run"):
        from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2
        service = QiskitRuntimeService()
        backend = service.backend(sys.argv[2])
        circs, meta = build(backend)
        for k, c in circs.items():
            print(f"{k:12s} clbits={c.num_clbits:3d} isa_problems={len(check_isa(c, backend.target))}")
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
            out = RESULTS / f"E49_hw_{backend.name}_{job.job_id()}.json"
            out.write_text(json.dumps(raw))
            print("saved", out.name)
    elif cmd == "score":
        t0 = time.time()
        e48 = {r["backend"]: r for r in json.loads((RESULTS / "E48_why.json").read_text())["runs"]}
        runs = []
        for p in sorted(RESULTS.glob("E49_hw_*.json")):
            raw = json.loads(p.read_text())
            r = score_run(raw, e48[raw["backend"]])
            runs.append(r)
            print(r["backend"], {k: r[k]["pass"] for k in ("E49a", "E49b", "E49c") if k in r}, r["chip"])
        save("E49_drift", __file__, dict(runs=runs), t0)
