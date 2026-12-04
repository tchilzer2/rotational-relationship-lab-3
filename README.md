# Rotational Relationship Lab, Part 3: the Chilzer State Engine (Phase 7)

Phase 7 asks whether the Chilzer State Engine's built-in check can scan a whole quantum chip, qubit by qubit.
Tiled copies of the plane-17 field readout run side by side on IBM Heron r2 machines. Each copy carries one
**sentinel** qubit whose error the selection rule exposes (the local-witness law of Phase 6).

* Predictions, committed before any hardware job: [PREDICTIONS_PHASE7.md](PREDICTIONS_PHASE7.md)
* Code: `lab/tiling.py` (the sentinel split, the tiling, scoring helpers), `experiments/e46_tiled_scan.py`
* Tests: `python tests/test_tiling.py`

Earlier parts: Part 1 (Phases 1–4) https://doi.org/10.5281/zenodo.24737534 ·
Part 2 (Phases 5–6) https://doi.org/10.5281/zenodo.24791734 · node constraints https://doi.org/10.5281/zenodo.24639104

Author: Thomas Michael Chilzer Jr. Research assistant: Claude (Anthropic). Results will be added as they come in.
