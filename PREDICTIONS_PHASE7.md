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

## E50: the packaged tool on real hardware (Chilzer QPU Doctor 0.1.0, `cqd check ibm_kingston`)
Written 2026-12-04 before the job. The released command, not the experiment scripts, scans ibm_kingston (8 circuits,
4,096 shots, about 12 s). Compared with kingston's E46 scan (job dc9fa9caia7s73eppjr0): readout flags
[92, 112, 113, 121, 127, 131, 146]; phase-only flags [45, 78, 101, 120, 130, 149].
| ID | Prediction | Fails if |
|---|---|---|
| E50a | **It runs and reads the known answer.** All 156 qubits checked as sentinels; >= 80% of clean patches read class number 2; median distance from exact <= 0.10. | any qubit uncovered, < 80%, or > 0.10 |
| E50b | **Same readout faults.** The doctor's readout faults overlap E46's readout flags with Jaccard >= 0.5. | Jaccard < 0.5 |
| E50c | **Same per-qubit picture.** Per-qubit sentinel leak correlates with E46's (Pearson r >= 0.6). | r < 0.6 |
| E50d | **Phase faults persist (in part).** At least 3 of E46's 6 phase-only qubits are not healthy again. Drifts were seen to wander within an hour, so this is the weakest prediction. | fewer than 3 |

## E51: the final hardware test (Chilzer QPU Doctor 0.1.1 on ibm_kingston, the last 13 s of the plan)
Written 2026-12-04 before the job. New in 0.1.1, from the E47 and E50 lessons: a **borderline** status (flagged, but
below max(0.15, flag line + 0.05)), and the **two-check rule**: a qubit is *confirmed* if it is not healthy in both the
previous and the latest check, or firmly faulty in the latest. The run is `cqd check ibm_kingston` with the E50 report
(18:50 UTC) in place as the previous check, so the confirmation is computed by the released code itself.
Kingston qubits not healthy in all three earlier scans (E46, E50, E47): **persistent** = [92, 112, 113, 121, 127, 130,
131, 146, 149]. Flagged only at 18:50 (E50) and normal by 19:30 (E47): **transient** = [6, 73, 87, 102].
| ID | Prediction | Fails if |
|---|---|---|
| E51a | **It still works.** All 156 qubits checked; >= 80% of clean patches read class number 2; median distance from exact <= 0.10; per-qubit leak correlates with E50 (r >= 0.6). | any uncovered, < 80%, > 0.10, or r < 0.6 |
| E51b | **The rule keeps what lasts.** At least 7 of the 9 persistent qubits are confirmed. | fewer than 7 |
| E51c | **The rule drops what passed.** At most 1 of the 4 transient qubits is confirmed. | 2 or more |

## Budget
IBM Open plan, rolling 28-day window: 178 s left on 2026-12-04. Estimated about 12–20 s per job (9 circuits x 4,096
shots). Plan: E46 on 3 machines, then E47 on 3 machines, about 70–120 s in all, keeping a reserve.

## Credits
The Chilzer State Engine, the Auxiliary Control and Theorem 2 are Thomas Michael Chilzer Jr.'s. The question of
whether the two Phase 6 faulty qubits show up again (E46e) is his. Design, code and analysis: Claude (Anthropic,
Claude Opus 5.5).

---

# E48: why do the witness-flagged sentinels flip? (added after E46 fez and kingston, before any E48 job)

**What E46 showed first.** On ibm_fez 20 qubits, and on ibm_kingston 6, were flagged by the witness while their own
readout check was clean (e0, e1 < 0.10). The sentinel waits only about 1.5 µs (the block's scheduled duration,
1.488 µs), so ordinary dephasing with T2 of 30–360 µs predicts leaks below about 0.03. Leaks of 0.10–0.93 need
another cause. Two candidates: (1) the **neighbours**: the live gates of nearby blocks shift the sentinel's phase
(spectator crosstalk); (2) the qubit's **own** frequency or noise during the wait.

**Design** (`experiments/e48_why.py`, one job per machine; Thomas approved on 2026-12-04):
* targets: every witness-only flagged qubit of the machine's E46 scan, plus 10 healthy controls (lowest-numbered
  sentinels with E46 leak below the median and e0 < 0.02);
* `quiet_free`: the qubit waits the same time alone: H, delay 1.536 µs, H. The chip is split into its two colour
  classes (no two coupled qubits in one class), so every neighbour sits in |0>. This covers all 156 qubits;
* `quiet_echo`: the same with an X in the middle of the wait (a spin echo; it cancels a steady phase drift);
* `active_free`: each target's E46 patch re-run as in E46; `active_echo`: the same with the sentinel's spin echo;
* `cal_0`, `cal_1`: the standard readout check. All ideal outcomes are 0 (checked exactly in simulation).

**Classification of each flagged qubit:** source = "neighbours" if quiet_free < 0.10, otherwise "own"; fixable =
echo brings the leak below 0.10 (active_echo for "neighbours", quiet_echo for "own").

| ID | Prediction | Fails if |
|---|---|---|
| E48a | **Most flags come from the neighbours.** >= 50% of the witness-only qubits have quiet_free < 0.10, and the machine's median quiet_free leak (all 156 qubits) is <= its E46 median leak. | < 50%, or the quiet median is higher |
| E48b | **Most of it is a steady phase shift an echo cancels.** >= 50% of the witness-only qubits have active_echo < 0.10. | < 50% |
| E48c | **The flags persist** (hours later, same patches): >= 70% of the witness-only qubits have active_free >= 0.10 again. | < 70% |
| E48d | **Controls stay clean:** >= 90% of the healthy controls are below 0.10 in all four conditions. | < 90% |

Exploratory: the count of each type (neighbours/own x echo fixes/does not), and the quiet map of all 156 qubits.

**Budget:** about 17 s per machine (14 circuits x 4,096 shots on ibm_fez).

---

# E49: is the echo-fixable leak a frequency drift? (added after E48, before any E49 job; Thomas approved 2026-12-04)

E48 found that most witness-only flags on ibm_fez and ibm_kingston come from the qubit itself (they leak just as much
when every neighbour rests in |0>) and that a spin echo removes them. A steady frequency offset df between the qubit
and its drive frame does exactly that; so could some gate errors. E49 separates the two.

**Design** (`experiments/e49_drift.py`): every qubit, one colour class at a time, runs H, waits W, H, measure, at
W = 0, 1.536, 3.072, 4.608 µs (8 circuits per machine, 4,096 shots; ibm_fez, ibm_kingston, ibm_marrakesh). Model for a
steady offset: leak(W) = c + a sin^2(pi df W), c = leak(0), a = 1 − 2c. |df| is fitted from W = 1.536 and 3.072 µs
(0–325 kHz; higher offsets alias into this range) and used to predict W = 4.608 µs.

Targets: the qubits E48 typed "own, echo fixes it" (fez 11, kingston 4, marrakesh 3); controls: E48's controls.

| ID | Prediction | Fails if |
|---|---|---|
| E49a | **The fault needs waiting time (drift, not a gate error).** >= 80% of the targets read leak(0) < 0.10, and >= 80% have a leak at some W > 0 that is more than 0.05 above leak(0). | either share < 80% |
| E49b | **The sine law holds.** For >= 70% of the targets, the df fitted from the two middle waits predicts leak(4.608 µs) within 0.10. | < 70% |
| E49c | **Controls stay clean** at every wait (all four below 0.10) for >= 90% of controls. | < 90% |

Exploratory: the table of |df| in kHz per target, and how many of the 156 qubits per chip show a wait-dependent leak.
