# Graduation Thesis

This repository tracks my undergraduate thesis research on energy-aware scheduling for large language model inference. 

## Current Progress

- Completed a first review of the prior thesis and documented its hardware monitoring, energy modeling, and TCES scheduling methods.
- Reviewed the HwGauge data collection and inference energy measurement code. Verified that the system collector records memory metrics to CSV under WSL.
- Exploring how TCES schedules requests across inference workers with different processing speeds. Reproducing the TCES experiments depends on access to the scheduler code and suitable hardware.
