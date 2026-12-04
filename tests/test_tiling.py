"""Phase 7 checks: the sentinel split is exact, the tiling is valid, and the scorer finds a planted fault."""
import sys
from pathlib import Path

import numpy as np
from qiskit import qasm2
from qiskit.quantum_info import Statevector
from qiskit.transpiler import CouplingMap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
from lab.tiling import EXACT, HIT, N, compile_block, measmap, plan_rounds, round_circuit  # noqa
import e46_tiled_scan as E  # noqa

B = compile_block()


def test_half_turn_invariance_and_selection_rule():
    assert np.array_equal(HIT[:8], HIT[8:])
    assert EXACT[1::2].max() < 1e-15
    assert abs(EXACT[8] - (2 * 2 / 16) ** 2) < 1e-15        # P(8) = (2h/16)^2, h(-51) = 2


def test_patch_is_exact_for_both_attachments():
    for blk in ((1, 2, 3), (2, 1, 3)):
        qc = round_circuit(4, [(0, blk)], B["circuit"])
        pr = Statevector(qc.remove_final_measurements(inplace=False)).probabilities()
        mm = measmap(qc)
        p = np.zeros(16)
        for idx, v in enumerate(pr):
            p[sum(((idx >> mm[j]) & 1) << j for j in range(N))] += v
        assert 0.5 * np.abs(p - EXACT).sum() < 1e-12


def heavy_hex():
    cm = CouplingMap.from_heavy_hex(5)
    return {tuple(sorted(e)) for e in cm.get_edges()}, cm.size()


def test_rounds_are_disjoint_coupled_and_cover_everything():
    edges, n = heavy_hex()
    rounds, left = plan_rounds(edges, n, seed=7, tries=50)
    assert left == []
    for r in rounds:
        used = [q for s, b in r for q in (s, *b)]
        assert len(used) == len(set(used))
        for s, (x, y, z) in r:
            assert tuple(sorted((x, y))) in edges and tuple(sorted((y, z))) in edges
            assert any(tuple(sorted((s, w))) in edges for w in (x, y, z))
    assert {s for r in rounds for s, _ in r} == set(range(n))


def synthetic_raw(fault=5, shots=4000, seed=1):
    """Plant one stuck-at-1 qubit; every other qubit gets small readout and dephasing errors."""
    rng = np.random.default_rng(seed)
    edges, n = heavy_hex()
    rounds, left = plan_rounds(edges, n, seed=7, tries=50)
    e0 = rng.uniform(0.005, 0.03, n); e1 = rng.uniform(0.01, 0.04, n); deph = rng.uniform(0.0, 0.02, n)
    e0[fault] = 0.97
    mm = measmap(B["circuit"])

    def sample(plist):
        k = rng.choice(16, (shots, len(plist)), p=EXACT)
        bits = np.zeros((shots, N * len(plist)), int)
        for i, (s, blk) in enumerate(plist):
            phys = [s] + [blk[mm[j]] for j in range(3)]
            kk = k[:, i] ^ (rng.random(shots) < deph[s]).astype(int)       # sentinel dephasing flips parity
            for j, q in enumerate(phys):
                b = (kk >> j) & 1
                flip = np.where(b == 0, rng.random(shots) < e0[q], rng.random(shots) < e1[q])
                bits[:, N * i + j] = b ^ flip
        return to_counts(bits)

    def to_counts(bits):
        c = {}
        for row in bits:
            key = "".join(str(x) for x in row[::-1])
            c[key] = c.get(key, 0) + 1
        return c

    counts = {f"round_{i}": sample(r) for i, r in enumerate(rounds)}
    iso = min(rounds[0], key=lambda sp: abs(sp[0] - n // 2))
    counts["isolated"] = sample([iso])
    c0 = (rng.random((shots, n)) < e0).astype(int)
    c1 = 1 - (rng.random((shots, n)) < e1).astype(int)
    counts["cal_0"], counts["cal_1"] = to_counts(c0), to_counts(c1)
    meta = dict(rounds=[[[s, list(b)] for s, b in r] for r in rounds], uncovered=left, isolated=[iso[0], list(iso[1])],
                block_qasm=qasm2.dumps(B["circuit"]), block_measmap=measmap(B["circuit"]))
    cal = dict(readout_error={q: 0.01 for q in range(n)}, t1_us={q: 200 for q in range(n)},
               t2_us={q: 150 for q in range(n)})
    return dict(backend="synthetic", num_qubits=n, tag="E46", job_id="x", shots=shots, meta=meta, counts=counts,
                calibration=cal)


def test_scorer_finds_the_planted_fault():
    r = E.score_run(synthetic_raw(fault=11))
    assert r["per_qubit"][11]["witness_flag"]
    assert r["E46h"]["witness_flagged"] == [11]
    assert r["E46a"]["pass"] and r["E46c"]["pass"] and r["E46f"]["pass"]


if __name__ == "__main__":
    for t in (test_half_turn_invariance_and_selection_rule, test_patch_is_exact_for_both_attachments,
              test_rounds_are_disjoint_coupled_and_cover_everything, test_scorer_finds_the_planted_fault):
        t()
        print("ok", t.__name__)
