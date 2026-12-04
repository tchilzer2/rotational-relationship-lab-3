# Phase 7 predictions: a whole-chip health scan (E46, E47)

Committed to git **before any Phase 7 job is submitted**. Scoring code: `experiments/e46_tiled_scan.py` (`score`),
also committed now. Thresholds below are the ones that code uses.

## The question
Phase 6 found that the selection-rule leak of the plane-17 readout measures one qubit only (the local-witness law,
E44), and that this caught two faulty qubits IBM's listed calibration missed. One circuit checks one qubit. **Can
tiled copies check a whole chip, qubit by qubit, in one job?**

## The design (lab/tiling.py)
* **Sentinel split (exact).** The Hit field of plane 17 is unchanged by the half-turn (Theorem 2), so it never acts on
  the top tick qubit. Therefore the 4-qubit readout is exactly a 3-qubit block (the field's first 8 ticks, 3-qubit
  inverse QFT) plus one sentinel qubit that runs H, waits in |+> while its block runs, H, and is measured (ideal 0).
  `P16(2k') = P8(k')` and `P16(odd) = 0`; the compiled patch matches the data sheet to 10^-15 (tests).
  Compared with Phase 6, the compiler can no longer carry the sentinel's state across other qubits by swaps, so
  each sentinel reading belongs to **one physical qubit**. The block needs 12 CZ (Phase 6: 25–42).
* **What a sentinel reading measures (physically):** that qubit's phase stability while live gates run next to it
  (a Ramsey-type free evolution over the block's duration) plus its 0 -> 1 readout error. It cannot see 1 -> 0
  readout errors (the ideal parity is 0).
* **Tiling.** 6 wide circuits (rounds) of 29–34 disjoint patches each on the 156-qubit Heron r2 layout. Every qubit
  is a sentinel at least once; 31 qubits are sentinels twice (an internal repeat).
* **Controls in the same job:** `isolated` (one round-0 patch alone on the chip) and the standard readout check on
  all 156 qubits (`cal_0`: all |0>; `cal_1`: all |1>), giving each qubit's own e0 = P(1|0) and e1 = P(0|1).
* **Machines:** ibm_fez, ibm_marrakesh, ibm_kingston (the three Phase 6 machines; IBM Heron r2, Open plan).
  4,096 shots per circuit, 9 circuits per job, one job per machine.

## Definitions
* `leak_raw` of a sentinel = fraction of shots where its parity bit read 1. Per-qubit value = mean over its readings.
* **Witness flag:** leak_raw >= max(0.10, 2 x the machine's median leak_raw).
* **Readout flag (standard method):** own e0 or e1 >= 0.10.
* A patch is **clean** if all 4 of its qubits have own e0 and e1 < 0.10.
* `h_est = 8 sqrt(P(8))` and TV use readout-mitigated patch distributions (tensored, by physical qubit). Patches with
  a qubit whose e0 + e1 >= 0.5 are not mitigated (stuck qubit).

## E46 predictions (each machine, scored separately)
| ID | Prediction | Fails if |
|---|---|---|
| E46a | **The chip reads the answer in parallel.** Among clean tiled patches, >= 80% give h_est rounding to 2 (in [1.5, 2.5)), and the median mitigated TV from exact is <= 0.10. | < 80%, or median TV > 0.10 |
| E46b | **Locality holds on a full chip.** A patch whose block holds a gross fault (own e0 or e1 >= 0.30) but whose sentinel is healthy has sentinel leak_raw <= 0.10. Across all tiled patches, \|Spearman(block TV, sentinel leak_mit)\| < 0.3. | any such sentinel > 0.10, or \|rho\| >= 0.3 |
| E46c | **The witness tracks its own qubit.** Spearman(leak_raw, own e0 of the sentinel) >= 0.4, and leak_raw >= e0 − 0.01 for >= 95% of sentinels (the readout floor). | rho < 0.4, or < 95% |
| E46d | **Fault recall.** Every sentinel qubit with own e0 >= 0.10 is witness-flagged. (Scored only if such qubits exist.) | any missed |
| E46e | **The two Phase 6 faults (Thomas's question).** ibm_fez qubit 123 and ibm_marrakesh qubit 39 are witness-flagged again, and for each of them the witness agrees with the standard readout check (flagged iff own e0 >= 0.10). | either not flagged, or a disagreement |
| E46f | **Tiling does not disturb a patch.** The isolated patch vs the same patch in round 0: \|Δ leak_raw\| <= 0.02 and \|Δ TV_mit\| <= 0.04. | either exceeded |
| E46g | **Repeat readings agree.** For qubits read twice in the job, Pearson r between their two leak_raw values >= 0.7. | r < 0.7 |

Exploratory (reported, no pass/fail): **E46h**, qubits whose own readout differs from IBM's listed readout error by
more than 0.05; witness-flagged qubits that the listed calibration calls healthy (< 0.05); readout-flagged qubits.
**E46i**, the readout-corrected leak against listed T2.

## E47: replication (a second scan of the same machine, at least 2 hours after its E46 job)
| ID | Prediction | Fails if |
|---|---|---|
| E47 | Per-qubit leak_raw correlates between the two scans with Pearson r >= 0.6, and the witness-flagged sets overlap with Jaccard >= 0.5 (when any flags exist). | r < 0.6 or Jaccard < 0.5 |

## Budget
IBM Open plan, rolling 28-day window: 178 s left on 2026-12-04. Estimated about 12–20 s per job (9 circuits x 4,096
shots). Plan: E46 on 3 machines, then E47 on 3 machines, about 70–120 s in all, keeping a reserve.

## Credits
The Chilzer State Engine, the Auxiliary Control and Theorem 2 are Thomas Michael Chilzer Jr.'s. The question of
whether the two Phase 6 faulty qubits show up again (E46e) is his. Design, code and analysis: Claude (Anthropic,
Claude Opus 5.5).
