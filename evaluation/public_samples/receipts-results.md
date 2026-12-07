# Receipt tampering smoke test

Dataset: [Find it again! — Receipt Dataset for Document Forgery Detection](https://l3i-share.univ-lr.fr/2023Finditagain/), official test split. Its `test.txt` labels distinguish 218 held-out scans; the published split has 35 forgeries. Images were fetched by HTTP byte ranges from the 674 MB ZIP, sent directly to the local API, and discarded. No receipt images were written into this project.

The first eight cases were four forged and four genuine, unannotated receipts. The model path tested was the quick, existing whole-image stack (`include_fused=false`), which detects AI-generated images; it is not trained for altered receipt text.

| Test image ID | Expected | Suspicion score after max-signal change | Result |
|---|---:|---:|---|
| `X51005230616.png` | Forged | 25.98% | Inconclusive |
| `X51005433556.png` | Forged | 8.04% | Inconclusive |
| `X51005442361.png` | Forged | 7.37% | Inconclusive |
| `X51005447851.png` | Forged | 1.96% | Inconclusive |
| `X51005230657.png` | Genuine | 11.80% | Inconclusive |
| `X51005268275.png` | Genuine | 0.74% | Inconclusive |
| `X51005268408.png` | Genuine | 1.37% | Inconclusive |
| `X51005447839.png` | Genuine | 8.17% | Inconclusive |

This confirms a task mismatch: the AI-generation models do not reliably detect manually altered receipt fields. No accuracy or replacement threshold is claimed from eight examples. A document/receipt tampering model and a larger held-out evaluation are required before AIMV can present a strong receipt verdict. The main image pipeline now keeps the strongest suspicion signal instead of averaging detectors, but that change does not turn an AI-generation model into a receipt-forgery detector.
