# Graduation Thesis

This repository documents my undergraduate thesis research on energy-aware scheduling for large language model inference.

## Current Progress

- Reviewed the prior thesis and documented its hardware monitoring, energy modeling, and TCES scheduling methods.
- Reviewed the HwGauge data collection and inference energy measurement code. Verified that the system collector records memory metrics to CSV under WSL.
- Ran QEMU live migration experiments on a single WSL2 host. During the CPC simulated inference experiment, the client received the end-of-stream marker on the original HTTP connection after migration, without resending the request.
- Ran experiment 1: master/worker communication and CPU inference on one laptop, with real request trace replay.

## Repository Guide

- [Prior research and code analysis](previous-work/README.md)
- [QEMU live migration experiment notes (Chinese)](experiments/vm-live-migration/qemu-live-migration-lab-zh.md)
- [QEMU live migration experiment notes (Korean)](experiments/vm-live-migration/qemu-live-migration-lab.md)
- [Experiment 1 plan: master/worker communication and CPU inference (Korean)](experiments/cpu-inference/plan.md) · [Chinese](experiments/cpu-inference/plan-zh.md)
- [Experiment 1 run notes: steps 0–6 (Korean)](experiments/cpu-inference/notes.md) · [Chinese](experiments/cpu-inference/notes-zh.md)
