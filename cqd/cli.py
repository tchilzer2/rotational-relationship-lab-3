"""cqd - the Chilzer QPU Doctor command line.

  cqd demo                                   try everything on a synthetic chip with planted faults (no account)
  cqd check <backend> [--shots N] [--yes]    whole-chip health scan (~12 s of QPU time on a 156-qubit Heron)
  cqd diagnose <backend> [--from REPORT]     why the phase faults flip: crosstalk, frequency drift (kHz) or noise
  cqd monitor <backend> --every 6h [--runs K] [--keep-seconds S]   repeated checks with change alerts
  cqd compare OLD.json NEW.json              what changed between two checks
  cqd avoid [REPORT]                         the qubits to keep circuits off, as a Python list
Reports go to ./cqd_reports/<backend>/ (JSON + text + chip map PNG).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import __version__, analysis, jobs, report

OUT = Path("cqd_reports")


def _stamp():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def _reports(backend, kind="check"):
    d = OUT / backend
    return sorted(d.glob(f"{kind}_*.json")) if d.exists() else []


def _latest(backend, kind="check"):
    files = _reports(backend, kind)
    if not files:
        sys.exit(f"no {kind} report for {backend} in {OUT / backend}; run `cqd {kind} {backend}` first")
    return files[-1]


def _confirm(est, remaining, yes, keep):
    msg = f"estimated QPU time: {est} s"
    if remaining is not None:
        msg += f"; your plan has {remaining} s left"
        if remaining - est < keep:
            sys.exit(msg + f" - not submitting (would leave less than --keep-seconds {keep})")
    print(msg)
    if not yes:
        if input("submit? [y/N] ").strip().lower() != "y":
            sys.exit("not submitted")


def cmd_check(a, chip=None):
    if chip is None:
        from . import hardware
        svc = hardware.service()
        backend, edges, listed = hardware.backend_info(svc, a.backend)
        spec = jobs.check_spec(backend.name, backend.num_qubits, edges)
        circs = jobs.check_circuits(spec)
        from .circuits import unsupported
        bad = [k for k, c in circs.items() if unsupported(c, backend.target)]
        if bad:
            sys.exit(f"circuits not supported by {backend.name}: {bad}")
        if a.dry_run:
            print(f"dry run: {len(circs)} circuits, {len(spec['rounds'])} rounds, uncovered {spec['uncovered']}, "
                  f"estimated {jobs.estimate_seconds(len(circs), a.shots)} s of QPU time; nothing submitted")
            return None
        _confirm(jobs.estimate_seconds(len(circs), a.shots), hardware.remaining_seconds(svc), a.yes, a.keep_seconds)
        counts, job_id, when = hardware.run(backend, circs, a.shots)
        name = backend.name
    else:
        edges, listed, name = chip.edges, chip.listed, "synthetic"
        spec = jobs.check_spec(name, chip.n, edges)
        counts, job_id, when = chip.sample(spec, a.shots), "synthetic", _stamp()
    rep = analysis.analyze_check(spec, counts, listed)
    rep.update(backend=name, job_id=job_id, finished_utc=when, shots=a.shots, spec=spec, cqd_version=__version__)
    prev = _reports(name)
    if prev:
        rep["confirmation"] = analysis.confirm(json.loads(prev[-1].read_text()), rep)
    base = OUT / name / f"check_{_stamp()}"
    report.save(rep, base.with_suffix(".json"))
    report.save(dict(counts=counts), base.parent / (base.name.replace("check_", "rawcounts_") + ".json"))
    txt = report.text_check(rep, name)
    base.with_suffix(".txt").write_text(txt)
    report.chip_map(rep, edges, base.with_suffix(".png"), f"{name}: sentinel leak per qubit ({when})")
    print(txt)
    print(f"  saved {base}.json/.txt/.png")
    return rep


def cmd_diagnose(a, chip=None, check_rep=None):
    name = "synthetic" if chip else a.backend
    rep = check_rep or json.loads(Path(a.from_report or _latest(name)).read_text())
    extra = [int(x) for x in (a.qubits.split(",") if getattr(a, "qubits", None) else [])]
    if chip is None:
        from . import hardware
        svc = hardware.service()
        backend, edges, _ = hardware.backend_info(svc, a.backend)
        spec = jobs.diagnose_spec(backend.name, backend.num_qubits, edges, rep, extra, dt=backend.target.dt)
        circs = jobs.diagnose_circuits(spec)
        if a.dry_run:
            print(f"dry run: {len(spec['targets'])} targets {spec['targets']}, {len(circs)} circuits, estimated "
                  f"{jobs.estimate_seconds(len(circs), a.shots)} s of QPU time; nothing submitted")
            return None
        _confirm(jobs.estimate_seconds(len(circs), a.shots), hardware.remaining_seconds(svc), a.yes, a.keep_seconds)
        counts, job_id, when = hardware.run(backend, circs, a.shots)
    else:
        spec = jobs.diagnose_spec(name, chip.n, chip.edges, rep, extra)
        counts, job_id, when = chip.sample(spec, a.shots), "synthetic", _stamp()
    d = analysis.analyze_diagnose(spec, counts)
    d.update(backend=name, job_id=job_id, finished_utc=when, spec=spec, cqd_version=__version__)
    base = OUT / name / f"diagnose_{_stamp()}"
    report.save(d, base.with_suffix(".json"))
    txt = report.text_diagnose(d, name)
    base.with_suffix(".txt").write_text(txt)
    print(txt)
    print(f"  saved {base}.json/.txt")
    return d


def cmd_compare(a):
    old, new = (json.loads(Path(p).read_text()) for p in (a.old, a.new))
    c = analysis.compare(old, new)
    print(json.dumps(c, indent=1))
    return c


def cmd_avoid(a):
    """Two-check rule: with two checks, avoid what both flag plus anything firmly faulty now; borderline-only qubits
    go on a watch list. With one check, avoid the firm faults and watch the borderline ones."""
    if a.report:
        files = [Path(a.report)]
    else:
        files = _reports(a.backend)[-2:] or [_latest(a.backend)]
    reps = [json.loads(f.read_text()) for f in files]
    rep = reps[-1]
    if len(reps) == 2:
        c = analysis.confirm(reps[0], rep)
        bad, watch = c["confirmed"], sorted(set(c["new"]) - set(c["confirmed"]))
        basis = f"two checks ({reps[0]['finished_utc']} and {rep['finished_utc']})"
    else:
        st = analysis._status_now(rep)
        bad = sorted(q for q, s in st.items() if s in ("readout fault", "phase fault"))
        watch = sorted(q for q, s in st.items() if s == "borderline")
        basis = f"one check ({rep['finished_utc']}); run another check to confirm"
    print(f"# {rep['backend']}: {len(bad)} qubits to avoid, from {basis}")
    print(f"avoid = {bad}")
    print(f"watch = {watch}   # flagged once or only just over the line")
    print("# e.g. keep these out of a Qiskit layout: choose initial_layout from qubits not in `avoid`")
    return bad


def _seconds(s: str) -> int:
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return int(float(s[:-1]) * units[s[-1]]) if s[-1] in units else int(s)


def cmd_monitor(a):
    every = _seconds(a.every)
    prev = None
    for i in range(a.runs):
        rep = cmd_check(a)
        if prev is not None:
            c = analysis.compare(prev, rep)
            if rep.get("confirmation"):
                c["confirmed"] = rep["confirmation"]["confirmed"]
            print(f"[monitor] change since last check: new faults {c['new_faults']}, cleared {c['cleared']}, "
                  f"big moves {[m[0] for m in c['big_moves']]}, leak correlation {c['leak_correlation']}")
            with (OUT / rep["backend"] / "monitor_log.jsonl").open("a") as f:
                f.write(json.dumps(dict(time=rep["finished_utc"], **c)) + "\n")
        prev = rep
        if i < a.runs - 1:
            print(f"[monitor] next check in {a.every}")
            time.sleep(every)


def cmd_demo(a):
    from .demo import SyntheticChip
    chip = SyntheticChip()
    print(f"Synthetic {chip.n}-qubit heavy-hex chip with planted faults: {chip.planted}\n")
    a.shots = a.shots or 4096
    rep = cmd_check(a, chip=chip)
    print()
    a.qubits, a.from_report = None, None
    cmd_diagnose(a, chip=chip, check_rep=rep)


def main(argv=None):
    p = argparse.ArgumentParser(prog="cqd", description="Chilzer QPU Doctor " + __version__ +
                                ": per-qubit health and frequency-drift monitoring for quantum processors, built on "
                                "the Chilzer State Engine.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, needs_backend=True):
        if needs_backend:
            sp.add_argument("backend")
        sp.add_argument("--shots", type=int, default=4096)
        sp.add_argument("--yes", action="store_true", help="submit without asking")
        sp.add_argument("--keep-seconds", type=float, default=0, help="never go below this much plan time")
        sp.add_argument("--dry-run", action="store_true", help="build and check the circuits; submit nothing")

    common(sub.add_parser("check", help="whole-chip health scan"))
    d = sub.add_parser("diagnose", help="explain the phase faults of the last check")
    common(d)
    d.add_argument("--from", dest="from_report"); d.add_argument("--qubits", help="extra qubits, e.g. 3,17")
    m = sub.add_parser("monitor", help="repeated checks with change alerts")
    common(m)
    m.add_argument("--every", default="6h"); m.add_argument("--runs", type=int, default=4)
    c = sub.add_parser("compare"); c.add_argument("old"); c.add_argument("new")
    v = sub.add_parser("avoid"); v.add_argument("backend", nargs="?", default="synthetic"); v.add_argument("report", nargs="?")
    dm = sub.add_parser("demo", help="try it on a synthetic chip")
    dm.add_argument("--shots", type=int, default=4096)
    dm.set_defaults(dry_run=False, yes=True, keep_seconds=0)
    a = p.parse_args(argv)
    return dict(check=cmd_check, diagnose=cmd_diagnose, monitor=cmd_monitor, compare=cmd_compare, avoid=cmd_avoid,
                demo=cmd_demo)[a.cmd](a)


if __name__ == "__main__":
    main()
