"""Job specs (plain data, saved with every report) and the circuits they stand for."""
from __future__ import annotations

from .circuits import block, measmap, pack, patch_round, plan_rounds, quiet_wait, readout_check, two_coloring

SECONDS_PER_CIRCUIT = 1.3     # measured on IBM Heron r2 at 4,096 shots (Phase 7: 9 circuits in 12 s, 14 in 15-17 s)
BLOCK_HALF_DT = 192           # half the block's scheduled duration (1.488 us), rounded up to 16 dt; Heron dt = 4 ns


def check_spec(name: str, n: int, edges, exclude=()) -> dict:
    rounds, left = plan_rounds(edges, n, exclude=exclude)
    return dict(kind="check", backend=name, n=n, rounds=[[[s, list(b)] for s, b in r] for r in rounds],
                uncovered=left, block_measmap=measmap(block()))


def check_circuits(spec: dict) -> dict:
    n = spec["n"]
    c = {f"round_{i}": patch_round(n, [(s, tuple(b)) for s, b in r]) for i, r in enumerate(spec["rounds"])}
    c["readout_0"], c["readout_1"] = readout_check(n, False), readout_check(n, True)
    return c


def diagnose_spec(name: str, n: int, edges, check_report: dict, extra=(), dt: float = 4e-9) -> dict:
    """Targets: the check's phase faults (plus any `extra` qubits). Their patches from the check are re-run."""
    q = check_report["qubits"]
    targets = sorted({int(k) for k, v in q.items() if v["status"] in ("phase fault", "borderline")} | {int(x) for x in extra})
    patch_of = {}
    for p in check_report["patches"]:
        patch_of.setdefault(int(p["sentinel"]), (int(p["sentinel"]), tuple(p["block"])))
    rounds = pack([patch_of[t] for t in targets if t in patch_of]) if targets else []
    A, B = two_coloring(edges, n)
    return dict(kind="diagnose", backend=name, n=n, dt=dt, targets=targets, colour_A=A, colour_B=B,
                waits_half_dt=[0, BLOCK_HALF_DT, 2 * BLOCK_HALF_DT], echo_half_dt=BLOCK_HALF_DT,
                rounds=[[[s, list(b)] for s, b in r] for r in rounds])


def diagnose_circuits(spec: dict) -> dict:
    n, c = spec["n"], {}
    for cls in ("A", "B"):
        qs = spec[f"colour_{cls}"]
        for h in spec["waits_half_dt"]:
            c[f"wait{2 * h}_{cls}"] = quiet_wait(n, qs, h, False)
        c[f"echo_{cls}"] = quiet_wait(n, qs, spec["echo_half_dt"], True)
    for i, r in enumerate(spec["rounds"]):
        pr = [(s, tuple(b)) for s, b in r]
        c[f"active_free_{i}"] = patch_round(n, pr)
        c[f"active_echo_{i}"] = patch_round(n, pr, echo_half_dt=spec["echo_half_dt"])
    return c


def estimate_seconds(n_circuits: int, shots: int) -> float:
    return round(n_circuits * SECONDS_PER_CIRCUIT * shots / 4096 + 2, 1)
