# AIMV smoke-check results

Run date: 2026-12-07. Images were submitted to the local `/v1/analyze` endpoint with FUSED localization disabled for the quick pass. One AI-generated sample was also run with FUSED enabled.

| Sample | Expected | Existing AI detector | Community Forensics | Face detector | FUSED edit map | Filter result | Quick time |
|---|---|---:|---:|---:|---:|---|---:|
| `ai-human-flux-1.jpg` | AI-generated | 40.61% | 0.51% | — | pending | Inconclusive | 1.44 s |
| `ai-human-flux-10.jpg` | AI-generated | 83.49% | 0.15% | 65.45% | 0.00% (full run) | Inconclusive | 1.02 s quick; 62.05 s full |
| `real-human-1.png` | Real photo | 20.47% | 1.16% | — | pending | Inconclusive | 1.92 s |
| `real-human-2.jpg` | Real photo | 15.01% | 0.00% | — | pending | Inconclusive | 2.52 s |

The quick results were fast, but the detector pair did not reliably separate these two generated examples from the real photos. The full FUSED pass on one generated sample took 62.05 seconds and returned 0.00% localized-edit evidence. This small sample does not establish accuracy; it shows that the current detector stack can miss AI-generated images and should return an uncertain result when its models disagree.
