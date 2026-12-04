"""From counts to a per-qubit diagnosis. Thresholds are the ones tested on IBM Heron r2 hardware in Phase 7
(E46-E49, Rotational Relationship Lab Part 3)."""
from __future__ import annotations

import math

import numpy as np

from .engine import EXACT

N = 4
FLAG = 0.10            # leak / readout error at which a qubit is flagged
STRONG = 0.15          # at or above this (or 0.05 above the chip's flag line) a flag is firm; below it, borderline.
                       # Phase 7 (E47, E50): flags between the line and 0.15 often did not repeat an hour later.
DT = 4e-9              # IBM Heron sample time (s); the job spec carries the backend's own value


def bit_rates(counts: dict, nbits: int) -> np.ndarray:
    ones, tot = np.zeros(nbits), 0
    for bits, c in counts.items():
        v = int(bits, 2)
        tot += c
        for j in range(nbits):
            if (v >> j) & 1:
                ones[j] += c
    return ones / tot


def patch_marginals(counts: dict, npatch: int) -> np.ndarray:
    P, tot = np.zeros((npatch, 16)), 0
    for bits, c in counts.items():
        v = int(bits, 2)
        tot += c
        for i in range(npatch):
            P[i, (v >> (N * i)) & 15] += c
    return P / tot


def mitigate(p, e0, e1):
    t = np.asarray(p, float).reshape((2,) * N)
    for j in range(N):
        Minv = np.linalg.inv(np.array([[1 - e0[j], e1[j]], [e0[j], 1 - e1[j]]]))
        t = np.moveaxis(np.tensordot(Minv, t, axes=([1], [N - 1 - j])), 0, N - 1 - j)
    return t.reshape(-1)


def tv(a, b):
    return 0.5 * float(np.abs(np.asarray(a) - np.asarray(b)).sum())


# ---------------- check ----------------

def strong_line(thr: float) -> float:
    return max(STRONG, thr + 0.05)


def classify(leak, e0, e1, thr) -> str:
    """healthy / borderline / readout fault / phase fault / not covered, from a qubit's own numbers."""
    ro = max(e0, e1)
    if ro >= FLAG:
        return "readout fault" if ro >= STRONG else "borderline"
    if leak is None:
        return "not covered"
    if leak >= thr:
        return "phase fault" if leak >= strong_line(thr) else "borderline"
    return "healthy"


def _status_now(rep: dict) -> dict:
    """Statuses re-derived from each report's stored numbers with this version's rules, so reports of any version
    compare alike."""
    thr = rep["summary"]["flag_threshold"]
    return {int(q): classify(v["leak"], v["e0"], v["e1"], thr) for q, v in rep["qubits"].items()}


def confirm(previous: dict, latest: dict) -> dict:
    """The two-check rule. A qubit is CONFIRMED if it is not healthy in both checks, or firmly faulty in the latest;
    NEW if flagged now but healthy before; CLEARED if flagged before but healthy now."""
    a, b = _status_now(previous), _status_now(latest)
    bad = lambda s: s in ("borderline", "readout fault", "phase fault")
    firm = lambda s: s in ("readout fault", "phase fault")
    qs = sorted(set(a) & set(b))
    return dict(previous_check=previous.get("finished_utc"), previous_job=previous.get("job_id"),
                confirmed=[q for q in qs if (bad(a[q]) and bad(b[q])) or firm(b[q])],
                both_checks=[q for q in qs if bad(a[q]) and bad(b[q])],
                new=[q for q in qs if bad(b[q]) and not bad(a[q])],
                cleared=[q for q in qs if bad(a[q]) and not bad(b[q])],
                watch=[q for q in qs if b[q] == "borderline" and not bad(a[q])])

def analyze_check(spec: dict, counts: dict, listed: dict | None = None) -> dict:
    n = spec["n"]
    mm = {int(k): v for k, v in spec["block_measmap"].items()}
    e0 = bit_rates(counts["readout_0"], n)
    e1 = 1 - bit_rates(counts["readout_1"], n)
    reads, patches = {q: [] for q in range(n)}, []
    for i, rnd in enumerate(spec["rounds"]):
        P = patch_marginals(counts[f"round_{i}"], len(rnd))
        for j, (s, b) in enumerate(rnd):
            phys = [s] + [b[mm[k]] for k in range(3)]
            stuck = any(e0[q] + e1[q] >= 0.5 for q in phys)
            M = P[j].copy() if stuck else mitigate(P[j], [e0[q] for q in phys], [e1[q] for q in phys])
            leak = float(P[j][1::2].sum())
            reads[s].append(leak)
            patches.append(dict(round=i, sentinel=s, block=list(b), leak=leak, tv=tv(M, EXACT),
                                class_number=8 * math.sqrt(max(M[8], 0)), mitigated=not stuck))
    leaks = [float(np.mean(v)) for v in reads.values() if v]
    median = float(np.median(leaks))
    thr = max(FLAG, 2 * median)
    qubits = {}
    for q in range(n):
        lk = float(np.mean(reads[q])) if reads[q] else None
        status = classify(lk, float(e0[q]), float(e1[q]), thr)
        d = dict(status=status, leak=lk, leak_readings=reads[q], e0=float(e0[q]), e1=float(e1[q]))
        if listed and q in listed:
            d["listed_readout_error"] = listed[q].get("readout_error")
            d["listed_t2_us"] = listed[q].get("t2_us")
            d["missed_by_listed_calibration"] = status != "healthy" and (d["listed_readout_error"] or 0) < 0.05
        qubits[q] = d
    clean = [p for p in patches if all(max(e0[x], e1[x]) < FLAG for x in (p["sentinel"], *p["block"]))]
    summary = dict(
        qubits=n, sentinels=sum(1 for v in reads.values() if v), median_leak=median, flag_threshold=thr,
        healthy=sum(v["status"] == "healthy" for v in qubits.values()),
        readout_faults=sorted(q for q, v in qubits.items() if v["status"] == "readout fault"),
        phase_faults=sorted(q for q, v in qubits.items() if v["status"] == "phase fault"),
        borderline=sorted(q for q, v in qubits.items() if v["status"] == "borderline"),
        known_answer=dict(clean_patches=len(clean),
                          read_class_number_2=sum(1.5 <= p["class_number"] < 2.5 for p in clean),
                          median_tv=float(np.median([p["tv"] for p in clean])) if clean else None))
    if listed:
        summary["missed_by_listed_calibration"] = sorted(q for q, v in qubits.items()
                                                         if v.get("missed_by_listed_calibration"))
    return dict(kind="check", summary=summary, qubits=qubits, patches=patches)


# ---------------- diagnose ----------------

def _fit_offset(leaks, waits_s):
    """|frequency offset| from leak(W) = c + a sin^2(pi df W) (c = leak at W = 0, a = 1 - 2c); fitted on the
    non-zero waits, 0-325 kHz (higher offsets alias into this range for the waits used)."""
    c = leaks[0]
    a = max(1 - 2 * c, 0.05)
    grid = np.arange(0, 325e3, 250.0)
    err = sum((c + a * np.sin(np.pi * grid * w) ** 2 - l) ** 2 for w, l in zip(waits_s[1:], leaks[1:]))
    return float(grid[int(np.argmin(err))])


def analyze_diagnose(spec: dict, counts: dict) -> dict:
    n, dt = spec["n"], spec.get("dt", DT)
    waits_s = [2 * h * dt for h in spec["waits_half_dt"]]
    quiet = {q: dict(waits=[None] * len(waits_s)) for q in range(n)}
    for cls in ("A", "B"):
        qs = spec[f"colour_{cls}"]
        for i, h in enumerate(spec["waits_half_dt"]):
            r = bit_rates(counts[f"wait{2 * h}_{cls}"], len(qs))
            for j, q in enumerate(qs):
                quiet[q]["waits"][i] = float(r[j])
        r = bit_rates(counts[f"echo_{cls}"], len(qs))
        for j, q in enumerate(qs):
            quiet[q]["echo"] = float(r[j])
    active = {}
    for i, rnd in enumerate(spec["rounds"]):
        for kind in ("free", "echo"):
            P = patch_marginals(counts[f"active_{kind}_{i}"], len(rnd))
            for j, (s, b) in enumerate(rnd):
                active.setdefault(s, {})[kind] = float(P[j][1::2].sum())
    ti = spec["waits_half_dt"].index(spec["echo_half_dt"])   # the wait matching the block's duration
    out = {}
    for q in spec["targets"]:
        w = quiet[q]["waits"]
        a = active.get(q, {})
        d = dict(quiet_waits=w, quiet_echo=quiet[q]["echo"], active=a.get("free"), active_echo=a.get("echo"))
        if w[0] >= FLAG:
            d["cause"] = "readout or gate error (fails with no wait)"
        elif w[ti] < FLAG and (a.get("free") or 0) >= FLAG:
            d["cause"] = "crosstalk from neighbouring gates"
            d["echo_fixes"] = (a.get("echo") or 1) < FLAG
        elif quiet[q]["echo"] < FLAG:
            d["cause"] = "frequency drift"
            d["offset_khz"] = _fit_offset(w, waits_s) / 1e3
        else:
            d["cause"] = "noise (dephasing the echo cannot cancel)"
        out[q] = d
    offs = {q: _fit_offset(quiet[q]["waits"], waits_s) / 1e3 for q in range(n)
            if quiet[q]["waits"][0] < FLAG and quiet[q]["echo"] < FLAG and max(quiet[q]["waits"]) - quiet[q]["waits"][0] > 0.05}
    causes = {}
    for d in out.values():
        causes[d["cause"]] = causes.get(d["cause"], 0) + 1
    return dict(kind="diagnose", targets=out, causes=causes, frequency_offsets_khz=offs,
                note="Offsets are |df| in kHz from a sine fit without decay; for small offsets they also absorb "
                     "ordinary dephasing, so treat values below ~30 kHz as upper bounds.")


def compare(old: dict, new: dict) -> dict:
    """Two check reports of one machine: what changed."""
    o = {str(k): v for k, v in old["qubits"].items()}
    n = {str(k): v for k, v in new["qubits"].items()}
    keys = set(o) & set(n)
    so, sn = _status_now(old), _status_now(new)
    became = sorted(int(q) for q in keys if so[int(q)] == "healthy" and sn[int(q)] != "healthy")
    cleared = sorted(int(q) for q in keys if so[int(q)] != "healthy" and sn[int(q)] == "healthy")
    moved = sorted(((int(q), o[q]["leak"], n[q]["leak"]) for q in keys if o[q]["leak"] is not None
                    and n[q]["leak"] is not None and abs(n[q]["leak"] - o[q]["leak"]) >= 0.10), key=lambda x: x[0])
    xs = [o[q]["leak"] for q in keys if o[q]["leak"] is not None and n[q]["leak"] is not None]
    ys = [n[q]["leak"] for q in keys if o[q]["leak"] is not None and n[q]["leak"] is not None]
    return dict(new_faults=became, cleared=cleared, big_moves=moved,
                leak_correlation=float(np.corrcoef(xs, ys)[0, 1]) if len(xs) > 2 else None)
