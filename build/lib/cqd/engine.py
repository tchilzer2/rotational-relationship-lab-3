"""The Chilzer State Engine pieces the doctor needs: plane 17's Hit field and its exact spectrum.

Plane p = 17 (a full-reptend prime in base 10, period 16 = 2^4) fills a 4-qubit register: tick t = basis state |t>.
At tick t the long division of 1/17 leaves remainder r_t = 10^t mod 17; tick t is a **Hit** when 3 divides 17 + r_t.
The Hit field f(t) = -1 on Hits, +1 elsewhere. Theorem 2 (Thomas Michael Chilzer Jr.): the half-turn t -> t + 8 sends
r -> 17 - r and keeps every Hit, so f(t + 8) = f(t). Consequences used here:
  * the spectrum P(k) = |FFT(f)(k) / 16|^2 is exactly 0 on every odd k (the selection rule);
  * P(8) = (2h/16)^2 with h = h(-51) = 2, a class number;
  * the top tick qubit is never touched by the field, so the readout splits exactly into a 3-qubit block plus one
    sentinel qubit (H, wait, H; ideal 0) whose error alone shows up on the odd outcomes (the local-witness law).
"""
import numpy as np

P = 17
M = 16


def remainders(p: int = P, base: int = 10) -> np.ndarray:
    r, out = 1, []
    for _ in range(p - 1):
        out.append(r)
        r = r * base % p
    return np.array(out)


def hit_field(p: int = P) -> np.ndarray:
    r = remainders(p)
    return np.where((p + r) % 3 == 0, -1, 1)


def spectrum(f: np.ndarray) -> np.ndarray:
    return np.abs(np.fft.fft(f) / len(f)) ** 2


HIT = hit_field()
EXACT = spectrum(HIT)                       # P(k), k = 0..15
F8 = HIT[:8]                                # the block's field (the first half-turn)
assert np.array_equal(HIT[8:], F8)          # Theorem 2
assert EXACT[1::2].max() < 1e-15            # selection rule
assert abs(EXACT[8] - (2 * 2 / 16) ** 2) < 1e-15
