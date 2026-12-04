# Chilzer QPU Doctor (pre-release 0.1.0)

**Per-qubit health and frequency-drift monitoring for quantum processors, built on the Chilzer State Engine.**

The doctor runs a short known-answer computation across a whole quantum chip and reads, for every qubit:
* whether its **readout** is faulty;
* whether it **loses its phase** while a computation runs next to it, which a readout check cannot see;
* and, with `diagnose`, **why**: crosstalk from neighbouring gates, a **frequency drift** (with the offset in kHz), or
  noise.

A full check of a 156-qubit IBM Heron chip takes about **12 seconds** of QPU time. It runs before your own job
(`check`) or on a schedule (`monitor`).

## How it works (in one paragraph)

The digits of 1/17 repeat every 16 places, and 16 = 2^4, so one cycle fills 4 qubits exactly. Marking the cycle's
"Hit" ticks (where 3 divides 17 plus the long-division remainder) and reading them with an inverse QFT gives an output
distribution known exactly in advance, including the class number h(-51) = 2. A theorem on these cycles (Theorem 2,
Thomas Michael Chilzer Jr.) makes the pattern repeat every half turn, so **every odd outcome is forbidden**, and the
top qubit is never touched. The doctor splits each 4-qubit patch exactly into a 3-qubit block and one **sentinel**
qubit that waits while the block runs; any odd outcome is that sentinel's own error. Tiling patches across the chip
and rotating the sentinel role checks every qubit.

## Install

```
pip install "chilzer-qpu-doctor[ibm] @ git+https://github.com/tchilzer2/rotational-relationship-lab-3"
```
or clone the repository and run `python -m cqd ...` from its folder (needs numpy, qiskit >= 1.3, matplotlib, and
qiskit-ibm-runtime for real hardware).

## Quick start

```
cqd demo                          # synthetic chip with planted faults; no account needed
cqd check ibm_kingston --dry-run  # build and verify the circuits for a real chip; submits nothing
cqd check ibm_kingston            # the scan (~12 s); asks before submitting (add --yes to skip)
cqd diagnose ibm_kingston         # explain the phase faults of the last check (~10-20 s)
cqd avoid ibm_kingston            # the qubits to keep your circuits off
cqd monitor ibm_kingston --every 6h --runs 4 --keep-seconds 60   # repeated checks with change alerts
cqd compare OLD.json NEW.json     # what changed between two checks
```

Real hardware uses **your own** IBM Quantum account. Save your key once with
`QiskitRuntimeService.save_account(...)` as IBM's quick-start shows; the doctor never asks for, reads or stores it.
Before submitting, it shows the estimated QPU time and your plan's remaining time, and `--keep-seconds` stops it from
going below a reserve you choose.

Reports go to `./cqd_reports/<backend>/`: a JSON record (including the job spec and job ID), a text summary, a chip
map (PNG), and the raw counts.

## What the statuses mean

| status | meaning | how it is found |
|---|---|---|
| healthy | sentinel leak below the flag line, readout fine | |
| readout fault | P(1 when 0 was prepared) or P(0 when 1 was prepared) >= 0.10 | the standard readout check in the same job |
| phase fault | sentinel leak >= max(0.10, 2 x the chip's median), readout fine | the selection rule |

`diagnose` causes: **crosstalk** (clean when alone, flips next to live gates), **frequency drift** (clean with no wait,
grows with waiting, cancelled by a spin echo; offset in kHz from the sine law), **noise** (the echo cannot cancel it),
**readout or gate error** (fails even with no wait).

## Tested on real hardware

Built and validated in Phase 7 of the Rotational Relationship Lab (IBM Heron r2: ibm_fez, ibm_kingston, ibm_marrakesh,
2026-12-04; every prediction committed to git before its job; full record in `RESULTS_PHASE7.md`):
* the whole-chip scan read the known answer (class number 2) on 97-100% of clean patches on all three chips;
* it caught every qubit with a 0 -> 1 readout error of 10% or more (6/6, 6/6, 19/19);
* repeat readings of the same qubit agreed (r = 0.98-0.998); running patches side by side did not disturb them;
* it flagged qubits whose readout was fine but whose phase was not: 20 on ibm_fez, 6 on ibm_kingston, 8 on
  ibm_marrakesh;
* the follow-up tests showed most of those are **frequency drifts** (e.g. ibm_fez qubit 82: flip rate 0.002, 0.947,
  0.106, 0.829 after waits of 0, 1.5, 3.1, 4.6 µs, an offset of about 290 kHz), some are noise, a few are crosstalk.

## Limits (read these)

* Tested on 156-qubit IBM Heron r2 chips. Other layouts are planned from the coupling map but are untested; the quiet
  tests need a two-colourable (bipartite) coupling graph, which heavy-hex is.
* The sentinel sees 0 -> 1 readout errors and phase errors; 1 -> 0 readout errors are covered by the readout check.
* Frequency offsets above about 325 kHz alias into the fitted range; small offsets (below ~30 kHz) also absorb
  ordinary dephasing, so treat them as upper bounds.
* Some drifts wander within an hour (seen on hardware); a check is a snapshot, which is what `monitor` is for.
* The QPU-time estimate (about 1.3 s per circuit at 4,096 shots) was measured on IBM's Open plan and may differ
  elsewhere.
* No quantum advantage is claimed: the answers are classically known, which is what makes this a test.

## License

Free for research, study and other non-commercial use: software under the **PolyForm Noncommercial License 1.0.0**,
documents and data under **CC BY-NC 4.0**, both with the **Stewardship & Peace Clause** (see `LICENSE.md`,
`LICENSE-DOCS.md`, `STEWARDSHIP.md`). **Any commercial use, or income derived from this work, requires a private
written agreement with the author.**

## Credits

The Chilzer State Engine, its planes and nodes, Theorem 2 and the direction of this work: **Thomas Michael Chilzer
Jr.** Code, analysis and documentation: written with **Claude** (Anthropic, Claude Opus 5.5), directed and reviewed by
the author. Builds on: the quantum Fourier transform, phase oracles, Ramsey and spin-echo measurements, tensored
readout mitigation, symmetry verification, and Qiskit.

Contact: https://github.com/tchilzer2 · tchilzer2@gmail.com · Discord: lightsoldier1779
· community server: https://discord.gg/TWa6tRzSux

Cite: Rotational Relationship Lab, Part 3 (Phase 7). Earlier parts: https://doi.org/10.5281/zenodo.24737534 and
https://doi.org/10.5281/zenodo.24791734.
