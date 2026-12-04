"""Core arithmetic for the Rotational Relationship Lab.

A *plane* is (p, b, direction, dial):
    remainder r(t) = b^(direction*(t + dial)) mod p, period m = ord_p(b).
A *Hit* (earlier research, unchanged) is the event  h | p + r  with h = 3 by default.
On a Hit the class bit is 1 when 2h | p + r.

Everything here is exact integer arithmetic. NumPy is used only for speed on bounded ranges.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

# ---------------------------------------------------------------- number theory


def factorize(n: int) -> dict[int, int]:
    out, q = {}, 2
    while q * q <= n:
        while n % q == 0:
            out[q] = out.get(q, 0) + 1
            n //= q
        q += 1 if q == 2 else 2
    if n > 1:
        out[n] = out.get(n, 0) + 1
    return out


def is_prime_small(n: int) -> bool:
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    q = 3
    while q * q <= n:
        if n % q == 0:
            return False
        q += 2
    return True


def primes_upto(n: int) -> list[int]:
    s = np.ones(n + 1, bool)
    s[:2] = False
    for i in range(2, int(n ** 0.5) + 1):
        if s[i]:
            s[i * i::i] = False
    return [int(x) for x in np.nonzero(s)[0]]


@lru_cache(maxsize=None)
def order(b: int, p: int, fac: tuple | None = None) -> int:
    """Multiplicative order of b mod prime p (p - 1 factored by trial division unless given)."""
    if b % p == 0:
        raise ValueError("base divisible by p")
    m = p - 1
    f = dict(fac) if fac else factorize(m)
    for q in f:
        while m % q == 0 and pow(b, m // q, p) == 1:
            m //= q
    return m


def full_reptend(p: int, b: int = 10) -> bool:
    return p > 2 and is_prime_small(p) and b % p != 0 and order(b, p) == p - 1


def v2(n: int) -> int:
    return (n & -n).bit_length() - 1


# ---------------------------------------------------------------- planes


@dataclass(frozen=True)
class Plane:
    p: int
    b: int = 10
    direction: int = 1  # +1 forward, -1 reverse
    dial: int = 0

    @property
    def m(self) -> int:
        return order(self.b, self.p)

    def remainder(self, t: int) -> int:
        """Direct addressing: no enumeration, O(log t) multiplications."""
        e = self.direction * (t + self.dial)
        return pow(self.b, e % self.m, self.p)


@lru_cache(maxsize=4096)
def remainders(p: int, b: int = 10) -> np.ndarray:
    m = order(b, p)
    out = np.empty(m, np.int64)
    r = 1
    for t in range(m):
        out[t] = r
        r = r * b % p
    return out


def hit_indicator(p: int, b: int = 10, h: int = 3, direction: int = 1, dial: int = 0) -> np.ndarray:
    """Boolean array over one period: True where h | p + r(t) (with dial and direction applied)."""
    r = remainders(p, b)
    m = len(r)
    t = np.arange(m)
    idx = (direction * (t + dial)) % m
    return ((p + r[idx]) % h) == 0


def class_bits(p: int, b: int = 10, h: int = 3, direction: int = 1, dial: int = 0) -> np.ndarray:
    r = remainders(p, b)
    m = len(r)
    idx = (direction * (np.arange(m) + dial)) % m
    return ((p + r[idx]) % (2 * h)) == 0


def digits(p: int, b: int = 10) -> np.ndarray:
    """Digit t of 1/p in base b (t = 0 is the first digit after the point): floor(b * r_t / p)."""
    return (b * remainders(p, b)) // p


# ---------------------------------------------------------------- joint states (exact)


def merge(a: int, m: int, b: int, n: int):
    g = math.gcd(m, n)
    if (b - a) % g:
        return None
    v = n // g
    k = 0 if v == 1 else ((b - a) // g * pow(m // g, -1, v)) % v
    return (a + m * k) % (m // g * n)


def joint_ticks(phase_sets: list, moduli: list[int]):
    """All t mod T = lcm(moduli) with t mod m_i in phase_sets[i] for every i (generalized CRT)."""
    states, period = [0], 1
    for ph, n in zip(phase_sets, moduli):
        g = math.gcd(period, n)
        buckets: dict[int, list[int]] = {}
        for x in ph:
            buckets.setdefault(int(x) % g, []).append(int(x))
        states = [merge(a, period, x, n) for a in states for x in buckets.get(a % g, [])]
        period = math.lcm(period, n)
        if not states:
            break
    return sorted(states), period


def plane_phases(pl: Plane, h: int = 3) -> np.ndarray:
    return np.nonzero(hit_indicator(pl.p, pl.b, h, pl.direction, pl.dial))[0]


def joint(planes: list[Plane], h: int = 3):
    return joint_ticks([plane_phases(pl, h) for pl in planes], [pl.m for pl in planes])


def joint_count_bruteforce(planes: list[Plane], h: int = 3) -> int:
    T = math.lcm(*[pl.m for pl in planes])
    t = np.arange(T)
    ok = np.ones(T, bool)
    for pl in planes:
        ind = hit_indicator(pl.p, pl.b, h, pl.direction, pl.dial)
        ok &= ind[t % len(ind)]
    return int(ok.sum())


# ---------------------------------------------------------------- dial landscapes


def pair_landscape(p: int, q: int, b: int = 10, h: int = 3, bq: int | None = None) -> np.ndarray:
    """N(k) for the pair (p, q) as the relative dial k = dial_q - dial_p runs over Z_g, g = gcd(m_p, m_q).

    N(k) = sum_c A_c * B_{c+k}: the cyclic cross-correlation of the Hit histograms mod g (computed exactly, integer).
    """
    bq = b if bq is None else bq
    Hp, Hq = hit_indicator(p, b, h), hit_indicator(q, bq, h)
    g = math.gcd(len(Hp), len(Hq))
    A = np.bincount(np.nonzero(Hp)[0] % g, minlength=g).astype(np.int64)
    B = np.bincount(np.nonzero(Hq)[0] % g, minlength=g).astype(np.int64)
    # N(k) = #{(a, x): x - a == k mod g}; Hit at t needs t + dial_p in Hp and t + dial_q in Hq,
    # i.e. a = t + dial_p, x = t + dial_q, so x - a == dial_q - dial_p.
    return np.array([int(np.dot(A, np.roll(B, -k))) for k in range(g)], dtype=np.int64)


def pair_landscape_fft(p: int, q: int, b: int = 10, h: int = 3) -> np.ndarray:
    Hp, Hq = hit_indicator(p, b, h), hit_indicator(q, b, h)
    g = math.gcd(len(Hp), len(Hq))
    A = np.bincount(np.nonzero(Hp)[0] % g, minlength=g).astype(float)
    B = np.bincount(np.nonzero(Hq)[0] % g, minlength=g).astype(float)
    return np.rint(np.fft.ifft(np.conj(np.fft.fft(A)) * np.fft.fft(B)).real).astype(np.int64)


def triple_landscape(ps: tuple[int, int, int], b: int = 10, h: int = 3):
    """Exact N over all dial settings of a triple (dial_1 = 0 without loss: global shifts do not change N).

    Returns (values, weights): values of N for o2 in Z_{m2} and o3 in Z_{g'} (g' = gcd(lcm(m1,m2), m3)),
    each setting standing for an equal share of the uniform dial space.
    """
    p1, p2, p3 = ps
    H1, H2, H3 = (hit_indicator(p, b, h) for p in ps)
    m1, m2, m3 = len(H1), len(H2), len(H3)
    T12 = math.lcm(m1, m2)
    gp = math.gcd(T12, m3)
    B3 = np.bincount(np.nonzero(H3)[0] % gp, minlength=gp).astype(float)
    F3 = np.fft.fft(B3)
    ph1 = np.nonzero(H1)[0]
    out = np.empty((m2, gp), np.int64)
    for o2 in range(m2):
        ph2 = (np.nonzero(H2)[0] - o2) % m2
        J, _ = joint_ticks([ph1, ph2], [m1, m2])
        C = np.bincount(np.array(J, dtype=np.int64) % gp, minlength=gp).astype(float) if J else np.zeros(gp)
        # N(o3) = #{s in J, x in H3: x - s == o3 mod gp}
        out[o2] = np.rint(np.fft.ifft(np.conj(np.fft.fft(C)) * F3).real).astype(np.int64)
    return out


def independence_estimate(planes_m_h: list[tuple[int, int]]):
    """T * prod(h_p / m_p) as an exact Fraction."""
    from fractions import Fraction
    T = math.lcm(*[m for m, _ in planes_m_h])
    est = Fraction(T)
    for m, hcount in planes_m_h:
        est *= Fraction(hcount, m)
    return est
