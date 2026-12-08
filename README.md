# Rotational Relationship Lab, Part 3: the Chilzer State Engine (Phase 7) and the Chilzer QPU Doctor

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://quantum.chilzer.com/brand/chilzer-qpu-doctor-logo.png">
  <img alt="Chilzer QPU Doctor" src="https://quantum.chilzer.com/brand/chilzer-qpu-doctor-logo-light.png" width="420">
</picture>

**Thomas Michael Chilzer Jr.** · written with Claude (Anthropic) · hardware: IBM Heron r2 (ibm_fez, ibm_kingston,
ibm_marrakesh), 2026-12-04 · DOI [10.5281/zenodo.24847073](https://doi.org/10.5281/zenodo.24847073)

Phase 7 asked whether the Chilzer State Engine's built-in check can test a whole quantum chip, qubit by qubit, in one
job. It can. The answer became software: the **Chilzer QPU Doctor™** (`cqd`), per-qubit health and frequency-drift
monitoring for quantum processors, built on the Chilzer State Engine.

## The Chilzer QPU Doctor

For people who run circuits on quantum processors every day. In one short job (about 11 s of QPU time on a 156-qubit
IBM Heron chip) it tests every qubit in the situation your circuits put it in: waiting while gates run next to it. It
tells you which qubits to keep your circuits off, including ones with a low listed readout error in the provider's
calibration, and why they fail.

```
pip install "chilzer-qpu-doctor[ibm] @ git+https://github.com/tchilzer2/rotational-relationship-lab-3"
cqd demo                      # try it on a simulated chip, no account needed
cqd check ibm_kingston        # whole-chip check; shows the cost and asks before submitting
cqd avoid ibm_kingston        # the qubits to keep your circuits off
```

* **User guide** (what each command does, how to read every line of a report): [`cqd/README.md`](cqd/README.md)
* **How it works** (the method in plain language, with real hardware examples): [`docs/HOW_IT_WORKS.md`](docs/HOW_IT_WORKS.md)

Version 0.1.1, pre-release.

## What Phase 7 found

* **A whole chip in one job.** Tiled 4-qubit patches checked all 156 qubits at once. In 8 whole-chip scans on three
  machines, 96.4–100% of clean patches computed the engine's known answer (class number 2), and every qubit with a
  0 → 1 readout error of 10% or more was caught.
* **Faults a readout check cannot see.** 34 qubits with clean readout lost their phase while waiting next to running
  gates. Hardware tests traced them: 18 frequency drifts (18.5–290.5 kHz off, cancelled by a spin echo), 9 noise,
  6 crosstalk, 1 failing even without a wait.
* **Qubits change within the hour.** On ibm_kingston, 9 qubits were flagged in all four checks of the afternoon and 8
  came and went. The doctor's two-check rule confirmed exactly the 9 and cleared the 4 that had spiked an hour earlier.
* **51 predictions, committed before their jobs: 38 passed, 13 failed.** Every failure is reported with its cause.

![ibm_kingston: the same qubits in four whole-chip checks](charts/p7_kingston_timeline.png)

Full record: [`RESULTS_PHASE7.md`](RESULTS_PHASE7.md). Predictions: [`PREDICTIONS_PHASE7.md`](PREDICTIONS_PHASE7.md).

## What is in this repository

| Path | What |
|---|---|
| `cqd/` | the Chilzer QPU Doctor (package and user guide) |
| `docs/HOW_IT_WORKS.md` | the method, explained |
| `RESULTS_PHASE7.md`, `PREDICTIONS_PHASE7.md` | the experimental record |
| `experiments/` | the Phase 7 experiment scripts (E46, E48, E49), the final analysis, the chart scripts and the document checker |
| `results/` | raw counts, job plans, calibration and scores for every hardware job; `PHASE7_final_analysis.json` holds every number quoted |
| `charts/` | the figures |
| `lab/` | engine and tiling code used by the experiment scripts (`core.py`, `qfields.py` and `record.py` are shared with Part 2 unchanged, and were published there under MIT) |
| `tests/` | `python tests/test_cqd.py` and `python tests/test_tiling.py` |

**Check it yourself.** `python experiments/phase7_final_analysis.py` rebuilds every number from the stored data
(including an independent recount from raw counts); `python experiments/verify_phase7_docs.py` checks every number
quoted in the documents against it.

## Help confirm it

Our quantum time for this phase is used up. If you run on real machines, please confirm and benchmark the doctor: on
other chips, with `cqd diagnose` on hardware, and against your own circuits. Every contributor is credited by name.
See "An open invitation" in the [user guide](cqd/README.md) and [`CONTRIBUTIONS.md`](CONTRIBUTIONS.md).

## License

Free for research, study and other non-commercial use: software under the **PolyForm Noncommercial License 1.0.0**,
documents and data under **CC BY-NC 4.0**, both with the **Stewardship & Peace Clause** ([`LICENSE.md`](LICENSE.md),
[`LICENSE-DOCS.md`](LICENSE-DOCS.md), [`STEWARDSHIP.md`](STEWARDSHIP.md)). Any commercial use, or income derived from
this work, requires a private written agreement with the author. Earlier commits of this repository carried the MIT
license.

## Credits and contact

The Chilzer State Engine, its planes and nodes, Theorem 2 and the direction of this work: **Thomas Michael Chilzer
Jr.** Experiments, code, analysis and documents: written with **Claude** (Anthropic, Claude Opus 5.5), directed and
reviewed by the author. Details: [`CONTRIBUTIONS.md`](CONTRIBUTIONS.md).

Contact: https://github.com/tchilzer2 · tchilzer2@gmail.com · Discord: lightsoldier1779
· community server: https://discord.gg/TWa6tRzSux

## Cite

Chilzer, Thomas Michael Jr. *Rotational Relationship Lab, part 3: the Chilzer State Engine (Phase 7) and the Chilzer
QPU Doctor*, v0.1.1. Zenodo, 2026. https://doi.org/10.5281/zenodo.24847073 (see `CITATION.cff`)

Earlier parts: Part 1 (Phases 1–4) https://doi.org/10.5281/zenodo.24737534 · Part 2 (Phases 5–6)
https://doi.org/10.5281/zenodo.24791734 · node constraints https://doi.org/10.5281/zenodo.24639104

## Home

The home of this work is the **Chilzer Quantum Labs** at <https://quantum.chilzer.com>: every part of the lab, the Library of DOIs, the Chilzer QPU Doctor and the Board. Also: <https://chilzer.com> · Hugging Face <https://huggingface.co/LightSoldier7> · GitHub <https://github.com/tchilzer2>


## Trademarks

CHILZER Laboratories™ and the CHILZER Laboratories logo, Chilzer Labs™, Chilzer Quantum Labs™ and the Chilzer Quantum Labs logo, Chilzer State Engine™, Chilzer QPU Doctor™ and the Chilzer QPU Doctor logo, Chilzer AI™, Chilzer Autonomous Mobile Intelligence™, CAMI³™, the CAMI Coin logo, Context Attention Management Integrations™, Chilzer Cycles™, Rotational Relationship Lab™, Project White Hole™, LightSoldier7™ and the slogan Deciding Our Intent™ are trademarks of Thomas Michael Chilzer Jr. The licenses do not grant any right to use these names; see [TRADEMARKS.md](TRADEMARKS.md).


[![LS7 Intention](https://ls7-white-hole.vercel.app/api/intent-widget)](https://ls7-white-hole.vercel.app/api/intent-click?target=https://chilzer.com/)
