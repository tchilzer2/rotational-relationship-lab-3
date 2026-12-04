# Phase 7 results: a whole-chip health check, and the Chilzer QPU Doctor

**Rotational Relationship Lab, Part 3 · the Chilzer State Engine (Phase 7)** · Thomas Michael Chilzer Jr. · work done
with Claude (Anthropic) · hardware: IBM Heron r2 (ibm_fez, ibm_kingston, ibm_marrakesh), IBM Quantum Open plan ·
all jobs on 2026-12-04 (UTC)

Every number below is recomputed by `experiments/phase7_final_analysis.py` from the stored data and saved in
`results/PHASE7_final_analysis.json`. Predictions are in `PREDICTIONS_PHASE7.md`; each was committed to git before its
job was created (checked against IBM's job records, section 7).

## 1. Summary

Phase 6 showed that one qubit of the plane-17 readout acts as a **witness**: any outcome the selection rule forbids is
that qubit's own error. Phase 7 asked whether that can check **a whole chip, qubit by qubit, in one job**, and turned
the answer into software.

* **Yes.** Tiled 4-qubit patches checked all 156 qubits of a Heron r2 chip in one job of 8–9 circuits, charged
  11–12 s of QPU time. In 8 whole-chip scans on three machines, 96.4–100% of clean patches read the engine's known
  answer (class number 2), and every qubit with a 0 → 1 readout error of 10% or more was caught (6 scans with this
  check, no misses). Repeat readings of the same qubit agreed (r = 0.984–0.998); tiling did not disturb a patch.
* **The scan sees faults a readout check cannot.** 34 qubits on the three chips (20, 6 and 8 in the first scans) had
  clean readout but lost their phase. Follow-up tests on real hardware traced them: **18 are frequency drifts**
  (offsets of 18.5–290.5 kHz, measured; a spin echo cancels them), 9 are noise an echo cannot cancel, 6 are
  crosstalk from neighbouring gates, 1 fails even without waiting.
* **Qubits change within an hour.** On ibm_kingston, four scans over 2.6 hours found 9 qubits faulty every time and 8
  that came and went (including 4 that spiked together at 18:50 and were normal 40 minutes later).
* **The Chilzer QPU Doctor** (`cqd`, version 0.1.1) packages all of this: `check`, `diagnose`, `monitor`, `compare`,
  `avoid`, `demo`. Its final hardware test (E51) compared two checks an hour apart: it confirmed exactly the 9
  persistent qubits and cleared all 4 transient ones. For three of the 9 (127, 130, 149) IBM's listed readout
  error is under 5%.
* **Scorecard:** 51 scored predictions, **38 passed, 13 failed** (section 2). Every failure is reported with its cause.
* **Cost:** the whole Phase 7 hardware programme (14 jobs) was charged **176 s** of QPU time.

## 2. Every prediction

✓ = passed, ✗ = failed. Machines: fez / kingston / marrakesh.

| ID | What it predicted | fez | kingston | marrakesh |
|---|---|---|---|---|
| E46a | the chip reads the known answer in parallel (≥ 80% class number 2, median TV ≤ 0.10) | ✓ | ✓ | ✓ |
| E46b | locality: a healthy sentinel beside a grossly faulty block stays ≤ 0.10, and block TV is unrelated to sentinel leak | ✗ | ✓ | ✗ |
| E46c | the witness tracks its own qubit (ρ ≥ 0.4 with own e0; leak ≥ e0 − 0.01 for ≥ 95%) | ✓ | ✓ | ✓ |
| E46d | every sentinel with e0 ≥ 0.10 is flagged | ✓ | ✓ | ✓ |
| E46e | the two Phase 6 faulty qubits are flagged again and agree with the readout check | ✗ | – | ✗ |
| E46f | tiling does not disturb a patch (isolated vs tiled) | ✓ | ✓ | ✓ |
| E46g | repeat readings agree (r ≥ 0.7) | ✓ | ✓ | ✓ |
| E47 | a second scan ≥ 2 h later: leak r ≥ 0.6 and flag overlap (Jaccard) ≥ 0.5 | ✗ | ✓ | ✗ |
| E48a | most phase-only flags come from the neighbours | ✗ | ✗ | ✗ |
| E48b | most are a steady phase shift an echo cancels | ✓ | ✓ | ✗ |
| E48c | the flags persist hours later | ✓ | ✓ | ✓ |
| E48d | controls stay clean | ✓ | ✓ | ✓ |
| E49a | the fault needs waiting time (clean at W = 0, grows with W) | ✓ | ✓ | ✓ |
| E49b | the sine law of a steady offset predicts the longest wait | ✓ | ✓ | ✗ |
| E49c | controls stay clean at every wait | ✗ | ✓ | ✓ |
| E50a–c | the packaged doctor (0.1.0) runs, reads the answer, matches the E46 picture | | ✓ ✓ ✓ | |
| E50d | ≥ 3 of E46's 6 phase-only qubits flagged again | | ✗ | |
| E51a–c | doctor 0.1.1: still works; two-check rule keeps the persistent qubits and drops the transient ones | | ✓ ✓ ✓ | |

**The 13 failures, and why:**
* **E46b (fez, marrakesh).** The over-the-line sentinels beside faulty blocks had faults of their own: fez 58 (own
  readout 0.078, just under the readout line) and 75 (a frequency drift, 52 kHz in E49); marrakesh 138 (drift,
  86.5 kHz), 26 (noise) and 25. The prediction called a sentinel healthy from its readout alone, which proved too
  narrow. The second half held on every chip: |Spearman(block TV, sentinel leak)| was 0.14, 0.12 and 0.25 (< 0.3).
* **E46e (fez q123, marrakesh q39).** fez q123, faulty in Phase 6, is healthy now (leak 0.029 and 0.035, e0 under 0.005):
  repaired or recalibrated. marrakesh q39 read 0.115 and 0.107 in E46, just under marrakesh's flag line (0.123, twice
  its median), and 0.139 and 0.125 in E47 (flagged) with clean readout: still elevated, near the line.
* **E47 (fez, marrakesh).** The per-qubit picture repeated on all three chips (r = 0.80, 0.97, 0.70), but the flag
  lists overlapped 0.47 and 0.43 (needed 0.5). Most flags that did not repeat sat near the line (section 4).
* **E48a (all three).** Only 20%, 17% and 12.5% of the phase-only qubits were clean when alone: the cause was mostly the
  qubit itself, not its neighbours. This failure led to E49 and the drift finding.
* **E48b (marrakesh).** Only 1 of 8 was fixed by an echo; marrakesh's flags are mostly noise.
* **E49b (marrakesh).** The sine law predicted the longest wait for 2 of 3 targets (needed 70%).
* **E49c (fez).** 6 of 10 controls stayed clean at every wait (needed 90%); the other 4 grew slowly and crossed 0.10
  only at the longest wait (0.101–0.116 at 4.6 µs).
* **E50d.** 2 of 6 (needed 3). Three of the six had been just over the line (0.101–0.113); qubit 45 really changed
  (0.26 → 0.06).

## 3. What the scan measures (one paragraph)

Plane 17 marks the "Hit" ticks of 1/17's 16-digit cycle, a field of ±1 signs over 4 qubits read by an inverse QFT; its
output distribution is known exactly, and P(8) = (2h/16)² gives the class number h(−51) = 2. Theorem 2 (Thomas
Michael Chilzer Jr.) makes the field repeat every half turn, so **every odd outcome is forbidden** and the top qubit is
never acted on. The readout therefore splits exactly into a 3-qubit block (12 CZ gates) and one **sentinel** that runs
H, waits in |+⟩ while its block runs (1.49 µs), H, and should read 0. When it reads 1, the cause is that qubit's own
phase error during the wait or its 0 → 1 readout error. Six rounds of disjoint patches let every qubit take the
sentinel role; the same job runs the standard readout check (all |0⟩, all |1⟩).

## 4. Findings

### 4.1 The whole chip in one job (E46, E47, E50, E51)

| Scan | Machine | Clean patches reading h = 2 | Median TV from exact | Repeat r | e0 ≥ 0.10 caught |
|---|---|---|---|---|---|
| E46 | fez | 97.4% (151) | 0.068 | 0.984 | 6 / 6 |
| E46 | kingston | 99.3% (153) | 0.057 | 0.998 | 6 / 6 |
| E46 | marrakesh | 100% (97) | 0.070 | 0.998 | 19 / 19 |
| E47 | fez | 96.4% (140) | 0.061 | 0.991 | 6 / 6 |
| E47 | kingston | 98.2% (164) | 0.055 | 0.998 | 4 / 4 |
| E47 | marrakesh | 100% (122) | 0.069 | 0.998 | 13 / 13 |
| E50 (doctor 0.1.0) | kingston | 98.1% (154) | 0.056 | | |
| E51 (doctor 0.1.1) | kingston | 97.5% (161) | 0.054 | | |

(Patch counts include the qubits read twice. marrakesh has fewer clean patches because more of its qubits have poor
readout.)

### 4.2 Faults a readout check cannot see, and their causes (E48, E49)

The first scans flagged 20 (fez), 6 (kingston) and 8 (marrakesh) qubits whose own readout was clean. A sentinel waits
only about 1.5 µs, so ordinary dephasing predicts leaks under about 0.04 (IBM's listed T2 is 19–298 µs for 90% of
these qubits); these leaked 0.10–0.93.
E48 re-ran them alone (every neighbour in |0⟩), with and without a spin echo; E49 ran every qubit with waits of 0,
1.5, 3.1 and 4.6 µs.

| Cause | How it shows | fez | kingston | marrakesh | All |
|---|---|---|---|---|---|
| **frequency drift** | clean with no wait; grows with waiting; an echo cancels it | 11 | 4 | 3 | **18** |
| noise | an echo cannot cancel it (2 of these, fez 58 and 65, sit at a readout floor just under 0.10) | 5 | 0 | 4 | 9 |
| crosstalk | clean alone; flips only next to live gates | 4 | 1 | 1 | 6 |
| fails with no wait | leaks already at W = 0 (kingston 130) | 0 | 1 | 0 | 1 |

![Causes of the 34 phase-only flags, by chip](charts/p7_causes.png)

The drifts follow the law of a steady frequency offset, leak(W) = c + a·sin²(π·Δf·W). Measured offsets:

| Machine | Qubit | Δf (kHz) | leak at 0 / 1.5 / 3.1 / 4.6 µs |
|---|---|---|---|
| fez | 82 | 290.5 | 0.002 / 0.947 / 0.106 / 0.829 |
| fez | 49 | 136.0 | 0.011 / 0.411 / 0.890 / 0.768 |
| marrakesh | 138 | 86.5 | 0.028 / 0.211 / 0.536 / 0.824 |
| kingston | 149 | 79.5 | 0.010 / 0.340 / 0.415 / 0.516 |
| fez | 25 | 79.2 | 0.021 / 0.171 / 0.474 / 0.771 |
| fez | 0 | 78.2 | 0.017 / 0.232 / 0.441 / 0.502 |

(All 18 are in the JSON. Offsets under about 30 kHz also absorb ordinary dephasing and are upper bounds.) Each offset
is fitted from the 1.5 and 3.1 µs waits; the 4.6 µs wait is held out and predicted. The prediction was within 0.10 for
73% (fez), 80% (kingston) and 67% (marrakesh) of the drift qubits (E49b); in the table above, fez 0 and kingston 149
are misses (predicted 0.81 and 0.83, measured 0.50 and 0.52).

On ibm_fez, qubit 82 is the clearest: it flips almost completely after 1.5 µs, comes back at 3.1 µs and flips again at 4.6 µs, a full
fringe. Its readout is clean (e0 = 0.002), so a readout check passes it.

![Four drift qubits against the steady-offset law](charts/p7_drift_fringes.png)

### 4.3 Qubits change within an hour (ibm_kingston, four scans)

Statuses use the 0.1.1 rules for every scan: **R** readout fault, **P** phase fault, **b** borderline, **·** healthy.
Cells: status, sentinel leak.

| Qubit | E46 17:15 | E50 18:50 | E47 19:31 | E51 19:49 | |
|---|---|---|---|---|---|
| 92 | b 0.16 | b 0.12 | b 0.10 | b 0.14 | every scan |
| 112 | b 0.51 | b 0.27 | b 0.47 | b 0.28 | every scan |
| 113 | R 0.62 | R 0.21 | R 0.65 | R 0.44 | every scan |
| 121 | R 0.20 | R 0.22 | R 0.23 | R 0.21 | every scan |
| 127 | R 0.20 | b 0.12 | b 0.14 | b 0.12 | every scan |
| 130 | P 0.58 | R 0.54 | P 0.56 | P 0.48 | every scan |
| 131 | b 0.14 | P 0.45 | b 0.10 | P 0.45 | every scan |
| 146 | R 0.51 | R 0.49 | R 0.51 | R 0.50 | every scan |
| 149 | P 0.39 | P 0.34 | P 0.37 | P 0.33 | every scan |
| 6 | · 0.03 | **P 0.17** | · 0.02 | · 0.02 | 18:50 only |
| 73 | · 0.06 | **R 0.25** | · 0.06 | · 0.04 | 18:50 only (readout 0.02 → 0.20 → 0.02) |
| 87 | · 0.06 | **b 0.14** | · 0.07 | · 0.08 | 18:50 only |
| 102 | · 0.05 | **P 0.22** | · 0.05 | · 0.06 | 18:50 only |
| 45 | **P 0.26** | · 0.06 | · 0.04 | · 0.08 | 17:15 only (a drift by E48, already small in E49) |
| 78 | **b 0.10** | · 0.05 | · 0.06 | · 0.04 | 17:15 only |
| 120 | **b 0.11** | · 0.04 | · 0.09 | · 0.08 | 17:15 only |
| 101 | b 0.11 | · 0.03 | b 0.11 | · 0.03 | see 4.4 |

![The kingston timeline: the same 17 qubits in four checks](charts/p7_kingston_timeline.png)

Two lessons went into the doctor (0.1.1): flags just over the line often do not repeat (**borderline**), and a single
check is a snapshot (**the two-check rule**). In E47 the unrepeated flags peaked at a median leak of 0.139 (fez),
0.113 (kingston) and 0.163 (marrakesh), against 0.17–0.28 for the flags that repeated
(`results/E47_borderline_exploratory.json`, exploratory).

### 4.4 A reading belongs to the qubit in its patch

The experiment scripts (E46, E47) and the doctor (E50, E51) tile the chip with different patch plans; each repeats its
own plan exactly. Comparing them on kingston:

* **In bulk the plan does not matter.** Changing plan moved a qubit's reading by a median of 0.0053; repeating the same
  plan moved it by 0.0049. Healthy sentinels that sat beside a badly faulty qubit in one plan only (11 of them) showed
  no shift (median −0.001, Mann–Whitney p = 0.80).
* **Beside a badly faulty qubit, some readings rise:** 131 reads 0.45 when its block contains 130 and 0.12 otherwise;
  112 reads 0.49 beside 113 and 0.28 otherwise; 101 reads 0.11 beside 121 and 0.03 otherwise.

So a flagged qubit next to a confirmed bad one may be partly flagged by its neighbour. For the avoid list this changes
little (112 and 131 also have borderline readout of their own; 101 is never confirmed), but it is a real limit, stated
in the user guide.

### 4.5 The Chilzer QPU Doctor on real hardware (E50, E51)

* **E50 (0.1.0, 18:50):** the released `cqd check ibm_kingston` read 98.1% of clean patches as h = 2, matched the E46
  picture (r = 0.79; readout-fault overlap 0.56) and flagged the four-qubit spike of section 4.3.
* **E51 (0.1.1, 19:49), the final test:** with the 18:50 report in place as the previous check, the doctor reported

  ```
  confirmed (9) : [92, 112, 113, 121, 127, 130, 131, 146, 149]
  cleared       : [6, 73, 87, 102]
  avoid = [92, 112, 113, 121, 127, 130, 131, 146, 149]
  ```
  exactly the qubits that were faulty in all four scans, and none of the transient ones. For 127, 130 and 149, IBM's
  listed readout error is under 5%. Per-qubit leak matched 18:50 at r = 0.906.

## 5. What is new here, and what is borrowed

**New in this work:** the exact sentinel split of the plane-17 readout (from Theorem 2), giving a known-answer test
whose forbidden outcomes belong to one physical qubit; tiling it so one job checks every qubit of a 156-qubit chip;
the finding, on three IBM Heron r2 chips, that about half of the phase faults invisible to a readout check are steady
frequency drifts, measured in kHz; the two-check rule tested against a real transient; and the Chilzer QPU Doctor.

**Borrowed, standard tools:** the quantum Fourier transform; phase oracles; Ramsey and spin-echo measurements;
tensored readout mitigation; symmetry verification; heavy-hex two-colouring; Qiskit and IBM Quantum.

## 6. Limits

* Three machines of one family (IBM Heron r2, 156 qubits) on one day. Other layouts are planned from the coupling map
  but untested on hardware.
* The packaged `cqd diagnose` command has run on a simulated chip only; its measurements were run on hardware as E48
  and E49. Confirmation and benchmarks on real machines by others are invited (`cqd/README.md`, "An open
  invitation").
* The sentinel sees phase errors and 0 → 1 readout errors; 1 → 0 errors are covered by the readout check in the same
  job.
* A reading describes a qubit in its patch; beside a badly faulty qubit it can be inflated (section 4.4).
* Offsets above about 325 kHz alias into the fitted range; offsets under about 30 kHz are upper bounds.
* The classical answer is known in advance; no quantum advantage is claimed. That is what makes it a test.

## 7. Integrity checks

* **Predictions before jobs.** All 14 jobs were created after the commit holding their predictions (IBM job records,
  `results/PHASE7_job_metadata.json`); the closest margin was 15 s. E47 ran 2.27–2.42 h after E46 (required ≥ 2 h).
* **Independent recount.** E47's correlation and flag overlap on all three machines, and E50/E51's readings and
  E51's confirmed and cleared lists, were recomputed from raw counts with separate code and matched the stored scores
  exactly.
* **Corrections, stated plainly.** (1) E49's prediction text says "kingston 4" targets; its committed rule chose 5
  (including 130); verdicts are unaffected. (2) The stored E46 "submitted" time for marrakesh is when its results were
  fetched after a stuck queue; IBM's creation time (17:08:18) is used here. (3) An earlier draft of the user guide said
  "most" phase-only flags are drifts; the measured share is 18 of 34, and the guide now says so.

## 8. Data and code

| File | What |
|---|---|
| `results/E4x_hw_*.json`, `results/E50_cqd_kingston/`, `results/E51_cqd_kingston/` | raw counts, plans, calibration, per job |
| `results/E46_E47_scan.json`, `E48_why.json`, `E49_drift.json`, `E50_score.json`, `E51_score.json` | scoring as run |
| `results/PHASE7_final_analysis.json` | every number in this file |
| `results/PHASE7_job_metadata.json` | IBM job records: creation time, charged QPU seconds |
| `experiments/` | the experiment scripts and `phase7_final_analysis.py` |
| `cqd/` | the Chilzer QPU Doctor; `cqd/README.md` is the user guide; `docs/HOW_IT_WORKS.md` explains the method |

## Credits

The Chilzer State Engine, its planes and nodes, Theorem 2, the question behind E46e and the direction of Phase 7:
**Thomas Michael Chilzer Jr.** Design, code, analysis and writing: **Claude** (Anthropic, Claude Opus 5.5), directed
and reviewed by the author.

Licensed: software under PolyForm Noncommercial 1.0.0, documents and data under CC BY-NC 4.0, with the Stewardship &
Peace Clause (`LICENSE.md`, `LICENSE-DOCS.md`, `STEWARDSHIP.md`).
