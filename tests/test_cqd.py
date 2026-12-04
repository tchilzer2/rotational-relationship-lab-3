"""Chilzer QPU Doctor tests (no quantum hardware needed). Run: python tests/test_cqd.py"""
import sys
from pathlib import Path

import numpy as np
from qiskit.quantum_info import Statevector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cqd import analysis, jobs  # noqa
from cqd.circuits import measmap, patch_round, plan_rounds, quiet_wait  # noqa
from cqd.demo import SyntheticChip  # noqa
from cqd.engine import EXACT, HIT  # noqa
from lab.qfields import plane_field  # noqa


def dist(qc, nbits):
    pr = Statevector(qc.remove_final_measurements(inplace=False)).probabilities()
    mm = measmap(qc)
    p = np.zeros(2 ** nbits)
    for idx, v in enumerate(pr):
        p[sum(((idx >> mm[j]) & 1) << j for j in range(nbits))] += v
    return p


def test_engine_matches_the_lab():
    assert np.array_equal(HIT, plane_field(17, "hit"))


def test_patch_and_echo_patch_are_exact():
    for blk in ((1, 2, 3), (2, 1, 3)):
        for echo in (None, 192):
            p = dist(patch_round(4, [(0, blk)], echo_half_dt=echo), 4)
            assert 0.5 * np.abs(p - EXACT).sum() < 1e-12


def test_quiet_waits_are_ideal_zero():
    for h in (0, 192, 384):
        for echo in (False, True):
            assert dist(quiet_wait(2, [0, 1], h, echo), 2)[0] > 1 - 1e-12


def test_plan_covers_a_heavy_hex_chip():
    chip = SyntheticChip()
    rounds, left = plan_rounds(chip.edges, chip.n)
    assert left == [] and {s for r in rounds for s, _ in r} == set(range(chip.n))
    for r in rounds:
        used = [q for s, b in r for q in (s, *b)]
        assert len(used) == len(set(used))


def test_demo_finds_and_explains_every_planted_fault():
    chip = SyntheticChip()
    spec = jobs.check_spec("synthetic", chip.n, chip.edges)
    rep = analysis.analyze_check(spec, chip.sample(spec), chip.listed)
    s = rep["summary"]
    assert s["readout_faults"] == chip.planted["readout"]
    flagged = sorted(s["phase_faults"] + s["borderline"])           # the mildest planted drift (60 kHz) is borderline
    assert flagged == sorted(chip.planted["drift"] + chip.planted["noise"] + chip.planted["crosstalk"])
    ds = jobs.diagnose_spec("synthetic", chip.n, chip.edges, rep)
    d = analysis.analyze_diagnose(ds, chip.sample(ds))
    t = {int(q): v for q, v in d["targets"].items()}
    for q in chip.planted["drift"]:
        assert t[q]["cause"] == "frequency drift" and abs(t[q]["offset_khz"] - chip.df[q] / 1e3) < 10
    for q in chip.planted["noise"]:
        assert t[q]["cause"].startswith("noise")
    for q in chip.planted["crosstalk"]:
        assert t[q]["cause"].startswith("crosstalk")
    c = analysis.compare(rep, rep)
    assert c["new_faults"] == [] and c["cleared"] == []


def test_borderline_and_two_check_rule():
    thr = 0.10
    assert analysis.classify(0.05, 0.01, 0.01, thr) == "healthy"
    assert analysis.classify(0.12, 0.01, 0.01, thr) == "borderline"
    assert analysis.classify(0.20, 0.01, 0.01, thr) == "phase fault"
    assert analysis.classify(0.30, 0.12, 0.01, thr) == "borderline"       # readout just over the line
    assert analysis.classify(0.30, 0.25, 0.01, thr) == "readout fault"
    assert analysis.classify(None, 0.01, 0.01, thr) == "not covered"
    mk = lambda d: dict(summary=dict(flag_threshold=thr), qubits={q: dict(leak=l, e0=0.01, e1=0.01) for q, l in d.items()})
    first = mk({0: 0.05, 1: 0.12, 2: 0.12, 3: 0.30, 4: 0.30, 5: 0.05})
    second = mk({0: 0.05, 1: 0.12, 2: 0.05, 3: 0.30, 4: 0.05, 5: 0.25})
    c = analysis.confirm(first, second)
    assert c["confirmed"] == [1, 3, 5]          # borderline twice; firm twice; firm now (new but firm)
    assert c["cleared"] == [2, 4] and c["new"] == [5] and c["both_checks"] == [1, 3]


def test_two_checks_of_the_demo_chip_confirm_the_planted_faults():
    chip = SyntheticChip()
    spec = jobs.check_spec("synthetic", chip.n, chip.edges)
    r1 = analysis.analyze_check(spec, chip.sample(spec), chip.listed)
    r2 = analysis.analyze_check(spec, chip.sample(spec), chip.listed)
    planted = sorted(sum(chip.planted.values(), []))
    assert analysis.confirm(r1, r2)["confirmed"] == planted


if __name__ == "__main__":
    for t in (test_engine_matches_the_lab, test_patch_and_echo_patch_are_exact, test_quiet_waits_are_ideal_zero,
              test_plan_covers_a_heavy_hex_chip, test_demo_finds_and_explains_every_planted_fault,
              test_borderline_and_two_check_rule, test_two_checks_of_the_demo_chip_confirm_the_planted_faults):
        t()
        print("ok", t.__name__)
