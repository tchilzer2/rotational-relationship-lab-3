"""Circuits of the Chilzer QPU Doctor (native IBM Heron gates: cz, rz, sx, x; plus delay and measure).

* **Patch** = sentinel s + a coupled 3-qubit path (x, y, z) with s coupled to one of them. The block runs plane 17's
  field on 3 qubits (H, diagonal phase, inverse QFT); the sentinel runs H, waits in |+> while the block runs, H. The
  4 measured bits read the exact plane-17 spectrum (k = sentinel bit + 2 * block value); every odd k is forbidden, and
  only the sentinel's own error can produce one.
* **Check** = rounds of disjoint patches until every qubit has been a sentinel, plus the standard readout check
  (all |0>, all |1>).
* **Diagnose** = quiet waits (one colour class at a time, neighbours in |0>), a spin echo, and the flagged qubits'
  patches re-run with and without the echo.
"""
from __future__ import annotations

import itertools
import random

import numpy as np
from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import DiagonalGate, QFTGate
from qiskit.quantum_info import Statevector
from qiskit.transpiler import CouplingMap

from .engine import EXACT, F8

N = 4
BASIS = ["cz", "rz", "sx", "x"]
LINE3 = CouplingMap([[0, 1], [1, 0], [1, 2], [2, 1]])


# ---------------- the block ----------------

def _block_logical() -> QuantumCircuit:
    qc = QuantumCircuit(3, 3)
    qc.h(range(3))
    qc.append(DiagonalGate([complex(x) for x in F8]), range(3))
    qc.append(QFTGate(3).inverse(), range(3))
    qc.measure(range(3), range(3))
    return qc


def measmap(qc: QuantumCircuit) -> dict:
    return {qc.find_bit(i.clbits[0]).index: qc.find_bit(i.qubits[0]).index
            for i in qc.data if i.operation.name == "measure"}


_BLOCK = None


def block() -> QuantumCircuit:
    """Fewest-CZ native compile of the block on a 3-qubit line, verified exactly against the data sheet."""
    global _BLOCK
    if _BLOCK is None:
        best = None
        for perm in itertools.permutations(range(3)):
            for s in range(16):
                t = transpile(_block_logical(), coupling_map=LINE3, basis_gates=BASIS, optimization_level=3,
                              initial_layout=list(perm), seed_transpiler=s)
                if t.num_qubits == 3:
                    n = t.count_ops().get("cz", 0)
                    if best is None or n < best[0]:
                        best = (n, t)
        t = best[1]
        probs = Statevector(t.remove_final_measurements(inplace=False)).probabilities()
        mm = measmap(t)
        p8 = np.zeros(8)
        for idx, pr in enumerate(probs):
            p8[sum(((idx >> mm[j]) & 1) << j for j in range(3))] += pr
        assert np.abs(p8 - EXACT[0::2]).max() < 1e-12, "block compile does not match the data sheet"
        _BLOCK = t
    return _BLOCK


def native_h(qc: QuantumCircuit, qubits):
    qc.rz(np.pi / 2, qubits)
    qc.sx(qubits)
    qc.rz(np.pi / 2, qubits)


# ---------------- planning ----------------

def adjacency(edges, n):
    adj = {q: set() for q in range(n)}
    for a, b in edges:
        adj[a].add(b); adj[b].add(a)
    return adj


def _block_for(s, adj, free, rng):
    c = []
    for a in adj[s] & free:
        for b in adj[a] & free:
            c += [(a, b, x) for x in adj[b] & free if x != a]          # s - a - b - x
            c += [(b, a, x) for x in adj[a] & free if x != b]          # s attached to the middle qubit a
    return rng.choice(c) if c else None


def plan_rounds(edges, n_qubits, exclude=(), seed=7, tries=300, max_rounds=12):
    """Rounds of disjoint patches until every coverable qubit has been a sentinel once (spare room gets repeat
    readings). Returns (rounds, uncovered qubits)."""
    adj = adjacency(edges, n_qubits)
    usable = set(range(n_qubits)) - set(exclude)
    rng = random.Random(seed)
    best = None
    for _ in range(tries):
        todo = {q for q in usable if adj[q] & usable}
        rounds = []
        while todo and len(rounds) < max_rounds:
            free, patches = set(usable), []
            for pool in (todo, None):
                cands = sorted(todo if pool is not None else free, key=lambda q: (len(adj[q] & free), rng.random()))
                for s in cands:
                    if s in free:
                        b = _block_for(s, adj, free - {s}, rng)
                        if b:
                            patches.append((s, b)); free -= {s, *b}
            if not patches:
                break
            todo -= {s for s, _ in patches}
            rounds.append(patches)
        key = (len(todo), len(rounds), -len(rounds[0]) if rounds else 0)
        if best is None or key < best[0]:
            best = (key, rounds, sorted(todo))
    return best[1], best[2]


def two_coloring(edges, n):
    adj = adjacency(edges, n)
    col = {}
    for s in range(n):
        if s in col:
            continue
        col[s] = 0
        st = [s]
        while st:
            q = st.pop()
            for w in adj[q]:
                if w not in col:
                    col[w] = 1 - col[q]; st.append(w)
                elif col[w] == col[q]:
                    raise ValueError("coupling graph is not bipartite; quiet tests need another split")
    return [sorted(q for q in col if col[q] == c) for c in (0, 1)]


def pack(patches, tries=2000, seed=11):
    def once(ps):
        rounds = []
        for p in ps:
            qs = {p[0], *p[1]}
            for r in rounds:
                if not qs & r[1]:
                    r[0].append(p); r[1].update(qs); break
            else:
                rounds.append(([p], set(qs)))
        return [r[0] for r in rounds]
    rng = random.Random(seed)
    best = once(patches)
    for _ in range(tries):
        o = list(patches); rng.shuffle(o)
        r = once(o)
        if len(r) < len(best):
            best = r
    return best


# ---------------- circuits ----------------

def patch_round(n, patches, echo_half_dt=None) -> QuantumCircuit:
    """All patches at once; classical bits of patch i: 4i = sentinel, 4i+1..4i+3 = block. With echo_half_dt, each
    sentinel runs delay, X, delay during its block (a spin echo)."""
    blk = block()
    gates = blk.remove_final_measurements(inplace=False)
    mm = measmap(blk)
    qc = QuantumCircuit(n, N * len(patches))
    sent = [s for s, _ in patches]
    allq = sorted({q for s, b in patches for q in (s, *b)})
    native_h(qc, sent)
    qc.barrier(allq)
    if echo_half_dt:
        qc.delay(echo_half_dt, sent, unit="dt"); qc.x(sent); qc.delay(echo_half_dt, sent, unit="dt")
    for s, b in patches:
        qc.compose(gates, qubits=list(b), inplace=True)
    qc.barrier(allq)
    native_h(qc, sent)
    for i, (s, b) in enumerate(patches):
        qc.measure(s, N * i)
        for j in range(3):
            qc.measure(b[mm[j]], N * i + 1 + j)
    return qc


def readout_check(n, ones: bool) -> QuantumCircuit:
    qc = QuantumCircuit(n, n)
    if ones:
        qc.x(range(n))
    qc.measure(range(n), range(n))
    return qc


def quiet_wait(n, qubits, half_dt: int, echo: bool) -> QuantumCircuit:
    """H, wait 2*half_dt [X in the middle], H, measure, on `qubits` (one colour class); all others stay in |0>."""
    qc = QuantumCircuit(n, len(qubits))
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


def unsupported(qc: QuantumCircuit, target) -> list:
    bad = []
    for ins in qc.data:
        if ins.operation.name == "barrier":
            continue
        qa = tuple(qc.find_bit(q).index for q in ins.qubits)
        if not target.instruction_supported(ins.operation.name, qa):
            bad.append((ins.operation.name, qa))
    return bad
