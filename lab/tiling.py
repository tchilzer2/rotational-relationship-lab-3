"""Phase 7: tiling the plane-17 field readout across a whole chip, one sentinel qubit per patch.

The Hit field of plane 17 is unchanged by the half-turn t -> t + 8 (Theorem 2), so it never touches the top tick qubit
(f(t) = f(t + 8)). Splitting the register into that top qubit and the 3 lower ones gives an exact identity:

    P16(2k') = P8(k'),  P16(odd k) = 0,

where P8 is the spectrum of the 8-tick pattern f(0..7). So the 4-qubit readout is exactly
  * a 3-qubit **block**: H on 3 qubits, the field f(0..7) as a diagonal phase gate, the 3-qubit inverse QFT, measure
    k' (bits 1..3 of k); and
  * a 1-qubit **sentinel**: H, wait while the block runs (barriers hold it in |+>), H, measure bit 0 of k (ideal 0).
This is the local-witness law of Phase 6 (E44) made explicit: the parity bit's error is the sentinel's error alone.
Physically the sentinel is a free-evolution (Ramsey-type) check over the block's duration plus its 0 -> 1 readout
error, run inside a known-answer computation, next to live two-qubit gates.

A **patch** = sentinel s + a 3-qubit coupled path (x, y, z) with s coupled to one of them. Several wide circuits each
pack many disjoint patches; sentinels rotate until every usable qubit of the chip has been a sentinel once.
Classical bits of patch i: 4i = sentinel (k bit 0), 4i+1 .. 4i+3 = block (k bits 1..3).
"""
from __future__ import annotations

import itertools
import random

import numpy as np
from qiskit import QuantumCircuit, qasm2, transpile
from qiskit.circuit.library import DiagonalGate, QFTGate
from qiskit.quantum_info import Statevector
from qiskit.transpiler import CouplingMap

from .qfields import plane_field, spectrum_exact

N = 4
LINE3 = CouplingMap([[0, 1], [1, 0], [1, 2], [2, 1]])
BASIS = ["cz", "rz", "sx", "x"]
HIT = plane_field(17, "hit")
EXACT = spectrum_exact(HIT)            # P16(k); every odd k is exactly 0
F8 = HIT[:8]
assert np.array_equal(HIT[8:], F8)     # the half-turn invariance the split relies on


def block_logical() -> QuantumCircuit:
    qc = QuantumCircuit(3, 3)
    qc.h(range(3))
    qc.append(DiagonalGate([complex(x) for x in F8]), range(3))
    qc.append(QFTGate(3).inverse(), range(3))
    qc.measure(range(3), range(3))
    return qc


def measmap(qc: QuantumCircuit) -> dict[int, int]:
    """classical bit -> qubit index it is measured on."""
    return {qc.find_bit(i.clbits[0]).index: qc.find_bit(i.qubits[0]).index
            for i in qc.data if i.operation.name == "measure"}


def block_distribution(t: QuantumCircuit) -> np.ndarray:
    """Exact distribution of k' = 0..7 for a compiled 3-qubit block."""
    probs = Statevector(t.remove_final_measurements(inplace=False)).probabilities()
    mm = measmap(t)
    p = np.zeros(8)
    for idx, pr in enumerate(probs):
        p[sum(((idx >> mm[j]) & 1) << j for j in range(3))] += pr
    return p


def compile_block(seeds: int = 16) -> dict:
    """Fewest-CZ native-gate compile of the block on a 3-qubit line, checked exactly against the data sheet."""
    best = None
    for perm in itertools.permutations(range(3)):
        for s in range(seeds):
            t = transpile(block_logical(), coupling_map=LINE3, basis_gates=BASIS, optimization_level=3,
                          initial_layout=list(perm), seed_transpiler=s)
            if t.num_qubits != 3:
                continue
            ncz = t.count_ops().get("cz", 0)
            if best is None or ncz < best[0]:
                best = (ncz, t, perm, s)
    ncz, t, perm, s = best
    p8 = block_distribution(t)
    p16 = np.zeros(16)
    p16[0::2] = p8                    # k = 2k', sentinel bit 0 ideal
    tv = 0.5 * float(np.abs(p16 - EXACT).sum())
    assert tv < 1e-9, tv
    return dict(circuit=t, cz=ncz, layout=list(perm), seed=s, tv_exact=tv)


def _adj(edges, n):
    adj = {q: set() for q in range(n)}
    for a, b in edges:
        adj[a].add(b); adj[b].add(a)
    return adj


def plan_rounds(edges: set, n_qubits: int, exclude=(), seed: int = 7, tries: int = 300, max_rounds: int = 12):
    """Rounds of disjoint patches (s, (x, y, z)) until every coverable qubit has been a sentinel once. Each round is
    one wide circuit. Randomized greedy; keeps the plan with the fewest rounds, then the most patches."""
    adj = _adj(edges, n_qubits)
    usable = set(range(n_qubits)) - set(exclude)
    rng = random.Random(seed)
    best = None
    for _ in range(tries):
        todo = set(q for q in usable if adj[q] & usable)
        rounds = []
        while todo and len(rounds) < max_rounds:
            free = set(usable)
            patches = []
            order = sorted(todo, key=lambda q: (len(adj[q] & free), rng.random()))
            for s in order:
                if s not in free:
                    continue
                blk = _block_for(s, adj, free - {s}, rng)
                if blk:
                    patches.append((s, blk))
                    free -= {s, *blk}
            if not patches:
                break
            for s in sorted(free, key=lambda q: (len(adj[q] & free), rng.random())):   # fill: repeat readings
                if s not in free:
                    continue
                blk = _block_for(s, adj, free - {s}, rng)
                if blk:
                    patches.append((s, blk))
                    free -= {s, *blk}
            todo -= {s for s, _ in patches}
            rounds.append(patches)
        key = (len(todo), len(rounds), -sum(len(r) for r in rounds[:1]))
        if best is None or key < best[0]:
            best = (key, rounds, todo)
    return best[1], sorted(best[2])


def _block_for(s, adj, free, rng):
    """A coupled path x - y - z inside `free`, with s coupled to one of its qubits."""
    cands = []
    for a in adj[s] & free:
        for b in adj[a] & free:
            for c in adj[b] & free:
                if c != a:
                    cands.append((a, b, c))          # s - a - b - c (s at an end)
            for c in adj[a] & free:
                if c != b:
                    cands.append((b, a, c))          # s attached to the middle qubit a
    if not cands:
        return None
    return rng.choice(cands)


def native_h(qc: QuantumCircuit, qubits):
    """H = RZ(pi/2) SX RZ(pi/2) up to a global phase (Heron's native gates)."""
    qc.rz(np.pi / 2, qubits)
    qc.sx(qubits)
    qc.rz(np.pi / 2, qubits)


def round_circuit(n_qubits: int, patches: list, block: QuantumCircuit) -> QuantumCircuit:
    """One wide circuit: every patch's sentinel H | block | sentinel H, all measured at the end."""
    qc = QuantumCircuit(n_qubits, N * len(patches))
    sent = [s for s, _ in patches]
    allq = sorted({q for s, b in patches for q in (s, *b)})
    gates = block.remove_final_measurements(inplace=False)
    mm = measmap(block)                             # block bit j -> block line position
    native_h(qc, sent)
    qc.barrier(allq)                                # every sentinel is in |+> before any block gate starts
    for s, blk in patches:
        qc.compose(gates, qubits=list(blk), inplace=True)
    qc.barrier(allq)                                # ... and stays there until every block gate is done
    native_h(qc, sent)
    for i, (s, blk) in enumerate(patches):
        qc.measure(s, N * i)
        for j in range(3):
            qc.measure(blk[mm[j]], N * i + 1 + j)
    return qc


def calibration_circuit(n_qubits: int, qubits: list, ones: bool) -> QuantumCircuit:
    qc = QuantumCircuit(n_qubits, len(qubits))
    if ones:
        qc.x(qubits)
    qc.measure(qubits, range(len(qubits)))
    return qc


def check_isa(qc: QuantumCircuit, target) -> list:
    bad = []
    for ins in qc.data:
        name = ins.operation.name
        if name == "barrier":
            continue
        qargs = tuple(qc.find_bit(q).index for q in ins.qubits)
        if not target.instruction_supported(name, qargs):
            bad.append((name, qargs))
    return bad


def patch_marginals(counts: dict, n_patches: int) -> np.ndarray:
    """(n_patches, 16) outcome probabilities, k = bit0 (sentinel) + 2 * k' (block)."""
    P = np.zeros((n_patches, 16))
    tot = 0
    for bits, c in counts.items():
        v = int(bits, 2)
        tot += c
        for i in range(n_patches):
            P[i, (v >> (N * i)) & 15] += c
    return P / tot


def bit_rates(counts: dict, n_bits: int) -> np.ndarray:
    ones = np.zeros(n_bits)
    tot = 0
    for bits, c in counts.items():
        v = int(bits, 2)
        tot += c
        for j in range(n_bits):
            if (v >> j) & 1:
                ones[j] += c
    return ones / tot


def mitigate(p: np.ndarray, e0, e1) -> np.ndarray:
    """Tensored per-bit readout correction (borrowed method); e0/e1 indexed by k bit j."""
    t = np.asarray(p, float).reshape((2,) * N)
    for j in range(N):
        Minv = np.linalg.inv(np.array([[1 - e0[j], e1[j]], [e0[j], 1 - e1[j]]]))
        t = np.moveaxis(np.tensordot(Minv, t, axes=([1], [N - 1 - j])), 0, N - 1 - j)
    return t.reshape(-1)


def dump(qc: QuantumCircuit) -> str:
    return qasm2.dumps(qc)


# ---------------- Phase 7, E48: why do flagged sentinels flip? ----------------

def two_coloring(edges, n_qubits):
    """Heavy-hex is bipartite: colour 0/1 so that no two coupled qubits share a colour."""
    adj = _adj(edges, n_qubits)
    col = {}
    for start in range(n_qubits):
        if start in col:
            continue
        col[start] = 0
        stack = [start]
        while stack:
            q = stack.pop()
            for w in adj[q]:
                if w not in col:
                    col[w] = 1 - col[q]; stack.append(w)
                elif col[w] == col[q]:
                    raise ValueError("graph is not bipartite")
    return [sorted(q for q in col if col[q] == c) for c in (0, 1)]


def ramsey_circuit(n_qubits: int, qubits: list, half_dt: int, echo: bool) -> QuantumCircuit:
    """'Quiet' sentinel test: the listed qubits run H, wait 2*half_dt [X in the middle if echo], H, measure; every
    other qubit stays in |0> (so no neighbour is active or in superposition when the qubits are one colour class).
    Ideal outcome 0 in both variants."""
    qc = QuantumCircuit(n_qubits, len(qubits))
    native_h(qc, qubits)
    if half_dt:
        qc.delay(half_dt, qubits, unit="dt")
    if echo:
        qc.x(qubits)
    if half_dt:
        qc.delay(half_dt, qubits, unit="dt")
    native_h(qc, qubits)
    qc.measure(qubits, range(len(qubits)))
    return qc


def round_circuit_echo(n_qubits: int, patches: list, block: QuantumCircuit, half_dt: int) -> QuantumCircuit:
    """As round_circuit, but each sentinel runs delay, X, delay while its block runs (a spin echo; ideal parity 0)."""
    qc = QuantumCircuit(n_qubits, N * len(patches))
    sent = [s for s, _ in patches]
    allq = sorted({q for s, b in patches for q in (s, *b)})
    gates = block.remove_final_measurements(inplace=False)
    mm = measmap(block)
    native_h(qc, sent)
    qc.barrier(allq)
    qc.delay(half_dt, sent, unit="dt")
    qc.x(sent)
    qc.delay(half_dt, sent, unit="dt")
    for s, blk in patches:
        qc.compose(gates, qubits=list(blk), inplace=True)
    qc.barrier(allq)
    native_h(qc, sent)
    for i, (s, blk) in enumerate(patches):
        qc.measure(s, N * i)
        for j in range(3):
            qc.measure(blk[mm[j]], N * i + 1 + j)
    return qc


def pack(patches: list, tries: int = 2000, seed: int = 11) -> list:
    """Put patches (s, block) into as few rounds as possible with no shared qubit inside a round (randomized greedy,
    keeps the fewest rounds; deterministic for a given seed)."""
    rng = random.Random(seed)
    best = _pack_once(patches)
    for _ in range(tries):
        order = list(patches)
        rng.shuffle(order)
        r = _pack_once(order)
        if len(r) < len(best):
            best = r
    return best


def _pack_once(patches: list) -> list:
    rounds = []
    for p in patches:
        qs = {p[0], *p[1]}
        for r in rounds:
            if not (qs & r["used"]):
                r["patches"].append(p); r["used"] |= qs
                break
        else:
            rounds.append(dict(patches=[p], used=set(qs)))
    return [r["patches"] for r in rounds]
