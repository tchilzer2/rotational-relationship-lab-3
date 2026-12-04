"""A synthetic chip with planted faults, so the doctor can be tried (and tested) without quantum hardware.

Every qubit gets small readout errors and a little dephasing. Planted on top: readout faults, frequency drifts (a
steady offset df: flip probability sin^2(pi df W) over a wait W, cancelled by a spin echo), noisy qubits (strong
dephasing the echo cannot cancel) and crosstalk qubits (flip only while neighbouring blocks run). The sampler knows
what each circuit of a job spec does and draws counts from that model; it does not simulate gates.
"""
from __future__ import annotations

import numpy as np
from qiskit.transpiler import CouplingMap

from .engine import EXACT

BLOCK_S = 1.536e-6


class SyntheticChip:
    def __init__(self, distance: int = 5, seed: int = 3):
        cm = CouplingMap.from_heavy_hex(distance)
        self.n = cm.size()
        self.edges = sorted({tuple(sorted(e)) for e in cm.get_edges()})
        rng = np.random.default_rng(seed)
        self.rng = rng
        n = self.n
        self.e0 = rng.uniform(0.003, 0.03, n)
        self.e1 = rng.uniform(0.008, 0.045, n)
        self.df = rng.uniform(0, 20e3, n)                  # small offsets everywhere (Hz)
        self.tphi = rng.uniform(80e-6, 300e-6, n)
        self.xt = np.zeros(n)
        q = rng.permutation(n)
        self.planted = dict(readout=sorted(q[:3].tolist()), drift=sorted(q[3:7].tolist()),
                            noise=sorted(q[7:9].tolist()), crosstalk=sorted(q[9:11].tolist()))
        self.e0[self.planted["readout"]] = [0.25, 0.15, 0.97]
        for i, k in enumerate(self.planted["drift"]):
            self.df[k] = [290e3, 140e3, 80e3, 60e3][i]
        self.tphi[self.planted["noise"]] = 4e-6
        self.xt[self.planted["crosstalk"]] = 0.3
        self.listed = {k: dict(readout_error=0.01, t1_us=150.0, t2_us=120.0) for k in range(n)}

    # flip probability of a qubit that should read 0 after H - wait W - H
    def _flip(self, q, w, echo=False, active=False):
        coh = 0.0 if echo else np.sin(np.pi * self.df[q] * w) ** 2
        deph = 0.5 * (1 - np.exp(-w / self.tphi[q]))
        p = coh * (1 - 2 * deph) + deph
        if active:
            x = self.xt[q] * (0.2 if echo else 1.0)
            p = p * (1 - x) + (1 - p) * x
        return float(np.clip(p, 0, 1))

    def _read(self, bits, qubits):
        """bits: (shots, len(qubits)) ideal bits -> apply readout flips."""
        e0 = self.e0[qubits]; e1 = self.e1[qubits]
        r = self.rng.random(bits.shape)
        flip = np.where(bits == 0, r < e0, r < e1)
        return bits ^ flip

    @staticmethod
    def _counts(bits):
        """rows of bits (column j = classical bit j) -> Qiskit-style counts (bit 0 is the rightmost character)."""
        out = {}
        for row in bits[:, ::-1].astype(np.uint8):
            k = (row + 48).tobytes().decode("ascii")   # 0/1 -> "0"/"1"
            out[k] = out.get(k, 0) + 1
        return out

    def _patches(self, rnd, shots, echo=False, mm=None):
        mm = mm or {0: 0, 1: 1, 2: 2}
        cols = []
        for s, b in rnd:
            kprime = self.rng.choice(8, shots, p=EXACT[0::2] / EXACT[0::2].sum())
            noisy = self.rng.random(shots) < 0.08                                   # block depolarizing
            kprime = np.where(noisy, self.rng.integers(0, 8, shots), kprime)
            sent = (self.rng.random(shots) < self._flip(s, BLOCK_S, echo, active=True)).astype(int)
            ideal = np.stack([sent, kprime & 1, (kprime >> 1) & 1, (kprime >> 2) & 1], 1)
            cols.append(self._read(ideal, [s] + [b[mm[k]] for k in range(3)]))
        return self._counts(np.concatenate(cols, 1))

    def sample(self, spec: dict, shots: int = 4096) -> dict:
        """Counts for every circuit of a check or diagnose job spec (classical bit layout as in the real circuits)."""
        n, out = self.n, {}
        if spec["kind"] == "check":
            for i, r in enumerate(spec["rounds"]):
                out[f"round_{i}"] = self._patches(r, shots, mm={int(k): v for k, v in spec["block_measmap"].items()})
            allq = list(range(n))
            out["readout_0"] = self._counts(self._read(np.zeros((shots, n), int), allq))
            out["readout_1"] = self._counts(self._read(np.ones((shots, n), int), allq))
        else:
            for cls in ("A", "B"):
                qs = spec[f"colour_{cls}"]
                for h in spec["waits_half_dt"]:
                    w = 2 * h * spec.get("dt", 4e-9)
                    ideal = np.stack([(self.rng.random(shots) < self._flip(q, w)).astype(int) for q in qs], 1)
                    out[f"wait{2 * h}_{cls}"] = self._counts(self._read(ideal, qs))
                w = 2 * spec["echo_half_dt"] * spec.get("dt", 4e-9)
                ideal = np.stack([(self.rng.random(shots) < self._flip(q, w, echo=True)).astype(int) for q in qs], 1)
                out[f"echo_{cls}"] = self._counts(self._read(ideal, qs))
            for i, r in enumerate(spec["rounds"]):
                out[f"active_free_{i}"] = self._patches(r, shots)
                out[f"active_echo_{i}"] = self._patches(r, shots, echo=True)
        return out
