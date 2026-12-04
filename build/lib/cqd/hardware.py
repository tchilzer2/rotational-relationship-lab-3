"""IBM Quantum access through the user's own saved account (qiskit-ibm-runtime). The doctor never asks for, reads or
stores an API key: save yours once with QiskitRuntimeService.save_account(...) as IBM's quick-start shows."""
from __future__ import annotations

import time


def service():
    from qiskit_ibm_runtime import QiskitRuntimeService
    return QiskitRuntimeService()


def backend_info(svc, name: str):
    b = svc.backend(name)
    edges = sorted({tuple(sorted(e)) for e in b.coupling_map.get_edges()})
    t = b.target
    listed = {}
    for q in range(b.num_qubits):
        qp = b.qubit_properties(q)
        listed[q] = dict(readout_error=t["measure"][(q,)].error,
                         t1_us=qp.t1 * 1e6 if qp and qp.t1 else None, t2_us=qp.t2 * 1e6 if qp and qp.t2 else None)
    return b, edges, listed


def remaining_seconds(svc):
    try:
        return svc.usage().get("usage_remaining_seconds")
    except Exception:
        return None


def run(backend, circuits: dict, shots: int) -> tuple[dict, str, str]:
    from qiskit_ibm_runtime import SamplerV2
    names = list(circuits)
    job = SamplerV2(mode=backend).run([circuits[k] for k in names], shots=shots)
    print(f"submitted job {job.job_id()} on {backend.name}; waiting for the queue ...", flush=True)
    res = job.result()
    counts = {k: res[i].data[list(res[i].data.keys())[0]].get_counts() for i, k in enumerate(names)}
    return counts, job.job_id(), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
