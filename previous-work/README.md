# Prior Research and Code Analysis

## Materials

| Path | Contents |
| --- | --- |
| [Research overview](01_overview.md) | Research problem and overall approach of the prior thesis |
| [Research questions](02_questions.md) | Open questions about the prior thesis, its validation, and follow-up research |
| [Chapter notes](thesis-analysis/) | Notes and key terms for Chapters 1–6 |
| [Code analysis](code-analysis/) | Notes on the codebase, deployment, and verification |
| [HwGauge materials](code-analysis/HwGauge/) | Code, deployment configurations, and results received on October 19, 2026 |

The reference thesis PDF is in this directory.

## Suggested Reading Order

1. Read the [research overview](01_overview.md) for the overall approach.
2. Read the [chapter notes](thesis-analysis/) and consult the [research questions](02_questions.md) for open issues.
3. Review the [codebase structure](code-analysis/01_structure.md) to see what was included and what was tested.
4. Read the [code walkthrough](code-analysis/code-reading-notes.md) for hardware metrics collection and inference energy measurement.

## Progress as of November 16, 2026

- Completed a first reading of the prior thesis and summarized Chapters 1–6.
- Reviewed how HwGauge collects hardware metrics and associates power readings with inference request intervals.
- Built and ran the HwGauge system collector in a local copy under WSL. Verified that it writes memory metrics to CSV. Reproducing inference energy measurements and the TCES experiments remains pending.
- Began exploring how different worker processing speeds affect TCES request assignment and latency. Further experiments depend on access to the original scheduler code and suitable hardware.
