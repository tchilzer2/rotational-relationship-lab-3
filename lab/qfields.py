"""Phase 6: fields of the Chilzer State Engine on a qubit register, compiled to OpenQASM 2.0.

A Fermat plane (p = 17, 257, 65537; period m = 2^n) fills an n-qubit register exactly: tick t = basis state |t>,
tick bit j = qubit j. A field is a sign pattern f(t) = +-1 over the ticks (Hit field, class field, or a product of
planes at written offsets). Circuits:
  spectral readout:  H on every tick qubit, phase oracle (sign -1 on the ticks where f = -1), inverse QFT, measure;
  Hadamard test:     ancilla in |+>, field state, controlled-U (U = X on the top qubit, the Auxiliary Control),
                     H on the ancilla, measure the ancilla.
The oracle is synthesized from the truth table (one multi-controlled Z per marked tick, Toffoli ladders, as in
lab/qcompile.py); it is exact and meant for registers up to 8 qubits. Larger registers use apply_field_exact (the
field as an exact diagonal and the QFT as an exact FFT), labelled as such in every record.
Gates emitted are the ones lab/qcompile.simulate_qasm executes: h, x, z, cz, ccx, swap, cu1, measure.
Noise (Phase 6 Part B): simulate_noisy executes the same QASM with Pauli noise by trajectories.
"""
from __future__ import annotations

import math
import re

import numpy as np

from .core import class_bits, hit_indicator

FERMAT = {17: 4, 257: 8, 65537: 16}


def plane_field(p: int, kind: str = "hit", offset: int = 0) -> np.ndarray:
    """f(t) = (-1)^bit(t + offset) over one period (dial 0)."""
    b = hit_indicator(p, 10, 3, 1, 0) if kind == "hit" else class_bits(p, 10, 3, 1, 0)
    return 1 - 2 * np.roll(b.astype(np.int64), -offset)


def product_field(n: int, planes) -> np.ndarray:
    """planes: [(p, kind, offset)], each period dividing 2^n; returns the product field on the n-qubit register."""
    f = np.ones(2 ** n, np.int64)
    t = np.arange(2 ** n)
    for p, kind, o in planes:
        fp = plane_field(p, kind, 0)
        f = f * fp[(t + o) % len(fp)]
    return f


def spectrum_exact(f: np.ndarray) -> np.ndarray:
    """P(k) = |F(k)|^2, F(k) = (1/m) sum_t f(t) e^{-2 pi i k t / m} (the circuits' convention, see tests)."""
    return np.abs(np.fft.fft(f) / len(f)) ** 2


class FieldCircuit:
    def __init__(self, n: int, hadamard_test: bool = False):
        self.n = n
        self.reg = list(range(n))
        self.anc = list(range(n, n + max(0, n - 1)))  # ladder ancillas (one spare keeps the ladder simple)
        self.ctl = n + len(self.anc) if hadamard_test else None
        self.N = n + len(self.anc) + (1 if hadamard_test else 0)
        self.ops: list[str] = []

    def g(self, s):
        self.ops.append(s)

    def mcz(self, controls):
        L = len(controls)
        if L == 1:
            self.g(f"z q[{controls[0]}];"); return
        if L == 2:
            self.g(f"cz q[{controls[0]}],q[{controls[1]}];"); return
        a = self.anc
        ladder = [f"ccx q[{controls[0]}],q[{controls[1]}],q[{a[0]}];"]
        for i in range(2, L - 1):
            ladder.append(f"ccx q[{controls[i]}],q[{a[i - 2]}],q[{a[i - 1]}];")
        self.ops += ladder
        self.g(f"cz q[{a[L - 3]}],q[{controls[L - 1]}];")
        self.ops += ladder[::-1]

    def prepare(self, f: np.ndarray):
        for q in self.reg:
            self.g(f"h q[{q}];")
        marked = [int(t) for t in np.nonzero(f < 0)[0]]
        prev, full = 0, (1 << self.n) - 1
        for t in sorted(marked, key=lambda x: x ^ (x >> 1)):
            want = (~t) & full
            for b in range(self.n):
                if (prev ^ want) >> b & 1:
                    self.g(f"x q[{self.reg[b]}];")
            prev = want
            self.mcz(self.reg)
        for b in range(self.n):
            if prev >> b & 1:
                self.g(f"x q[{self.reg[b]}];")

    def cx(self, c, t):
        self.g(f"h q[{t}];"); self.g(f"cz q[{c}],q[{t}];"); self.g(f"h q[{t}];")

    def inverse_qft(self):
        e, m = self.reg, self.n
        for i in range(m // 2):
            self.g(f"swap q[{e[i]}],q[{e[m - 1 - i]}];")
        for j in range(m):
            for k in range(j):
                self.g(f"cu1({-math.pi / 2 ** (j - k):.17g}) q[{e[k]}],q[{e[j]}];")
            self.g(f"h q[{e[j]}];")

    def qasm(self, comment: str, measure) -> str:
        head = ["OPENQASM 2.0;", 'include "qelib1.inc";', *[f"// {c}" for c in comment.splitlines()],
                f"// qubits 0..{self.n - 1}: tick register (tick bit j = q[j]); ancillas start and end in 0"
                + (f"; q[{self.ctl}]: Hadamard-test control" if self.ctl is not None else ""),
                f"qreg q[{self.N}];", f"creg c[{len(measure)}];"]
        return "\n".join(head + self.ops + [f"measure q[{q}] -> c[{j}];" for j, q in enumerate(measure)]) + "\n"


def spectral_qasm(f: np.ndarray, comment: str, pre_x_top: bool = False) -> str:
    n = int(math.log2(len(f)))
    c = FieldCircuit(n)
    c.prepare(f)
    if pre_x_top:  # the Auxiliary Control applied before the readout
        c.g(f"x q[{n - 1}];")
    c.inverse_qft()
    return c.qasm(comment, c.reg)


def hadamard_test_qasm(f: np.ndarray, comment: str) -> str:
    n = int(math.log2(len(f)))
    c = FieldCircuit(n, hadamard_test=True)
    c.prepare(f)
    c.g(f"h q[{c.ctl}];")
    c.cx(c.ctl, n - 1)  # controlled Auxiliary Control
    c.g(f"h q[{c.ctl}];")
    return c.qasm(comment, [c.ctl])


def statevector_qasm(text: str) -> np.ndarray:
    """Final state before measurement (same gate semantics as lab.qcompile.simulate_qasm)."""
    return run_ops(text)[0]


def run_ops(text: str, noise: dict | None = None, rng=None):
    """Execute QASM text; optional Pauli noise: noise = {"p1": depolarizing prob. after each 1-qubit gate,
    "p2": after each 2/3-qubit gate (on every qubit it touches), "readout": bit-flip prob. per measured bit}.
    Returns (state, measured qubits, gate count)."""
    nq = int(re.search(r"qreg q\[(\d+)\]", text).group(1))
    psi = np.zeros(2 ** nq, complex)
    psi[0] = 1
    idx = np.arange(2 ** nq, dtype=np.int64)
    bit = lambda q: (idx >> q) & 1
    H = np.array([[1, 1], [1, -1]]) / math.sqrt(2)
    meas, gates = [], 0

    def pauli(q, which):
        nonlocal psi
        if which in (1, 2):  # X or Y (bit flip)
            psi = psi[idx ^ (1 << q)]
        if which in (2, 3):  # Y or Z (phase flip); Y's global phase is irrelevant
            psi = psi * (1 - 2 * bit(q))

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("//", "OPENQASM", "include", "qreg", "creg")):
            continue
        qs = [int(x) for x in re.findall(r"q\[(\d+)\]", line)]
        op = line.split()[0].split("(")[0]
        if op == "measure":
            meas.append(qs[0]); continue
        gates += 1
        if op == "h":
            s = psi.reshape(-1, 2, 2 ** qs[0])
            psi = np.einsum("ij,ajb->aib", H, s).reshape(-1)
        elif op == "x":
            psi = psi[idx ^ (1 << qs[0])]
        elif op == "z":
            psi = psi * (1 - 2 * bit(qs[0]))
        elif op == "cz":
            psi = psi * (1 - 2 * (bit(qs[0]) & bit(qs[1])))
        elif op == "ccx":
            psi = psi[idx ^ ((bit(qs[0]) & bit(qs[1])) << qs[2])]
        elif op == "swap":
            d = bit(qs[0]) ^ bit(qs[1])
            psi = psi[idx ^ (d << qs[0]) ^ (d << qs[1])]
        elif op == "cu1":
            lam = float(re.search(r"cu1\(([^)]+)\)", line).group(1))
            psi = psi * np.where(bit(qs[0]) & bit(qs[1]), np.exp(1j * lam), 1)
        else:
            raise ValueError(line)
        if noise:
            pr = noise.get("p1", 0) if len(qs) == 1 else noise.get("p2", 0)
            if pr:
                for q in qs:
                    if rng.random() < pr:
                        pauli(q, int(rng.integers(1, 4)))
    return psi, meas, gates


def distribution(text: str) -> tuple[np.ndarray, int]:
    psi, meas, gates = run_ops(text)
    probs = np.abs(psi) ** 2
    idx = np.arange(len(probs), dtype=np.int64)
    y = np.zeros(len(idx), np.int64)
    for j, q in enumerate(meas):
        y |= ((idx >> q) & 1) << j
    return np.bincount(y, weights=probs, minlength=2 ** len(meas)), gates


def sample_noisy(text: str, shots: int, noise: dict, rng) -> np.ndarray:
    """Counts over measured outcomes with Pauli noise by trajectories (one trajectory per batch of shots) and
    readout bit flips per shot."""
    nb = 0
    counts = None
    per = max(1, shots // 200)  # 200 trajectories
    while nb < shots:
        k = min(per, shots - nb)
        psi, meas, _ = run_ops(text, noise, rng)
        probs = np.abs(psi) ** 2
        idx = np.arange(len(probs), dtype=np.int64)
        y = np.zeros(len(idx), np.int64)
        for j, q in enumerate(meas):
            y |= ((idx >> q) & 1) << j
        dist = np.bincount(y, weights=probs, minlength=2 ** len(meas))
        ys = rng.choice(len(dist), k, p=dist / dist.sum())
        ro = noise.get("readout", 0)
        if ro:
            flips = (rng.random((k, len(meas))) < ro) @ (1 << np.arange(len(meas)))
            ys = ys ^ flips
        c = np.bincount(ys, minlength=len(dist))
        counts = c if counts is None else counts + c
        nb += k
    return counts
