# Public Libya image examples

The first two files are different published encodings of the same AI-generated image falsely captioned as showing a funeral in Libya. The third is a different image shown in a news-page screenshot. Misbar says both circulated funeral images were AI-generated. These are useful as smoke checks, not as a representative accuracy benchmark.

Source and fact-check: [Misbar, “Are the Images From the Funeral of Saif al-Islam Gaddafi?”](https://www.misbar.com/en/factcheck/2026/02/08/are-images-funeral-saif-al-islam-gaddafi). The files were downloaded from Misbar's public article assets for local evaluation only.

## Local model run

Run through the warmed local API with `include_fused=false`:

| File | Label per fact-check | AI detector | Community detector | New suspicion score | New result | Time |
|---|---|---:|---:|---:|---|---:|
| `misbar-ai-funeral-ar.png` | AI-generated | 71.44% | 0.01% | 71.44% | Conflicting evidence | 2.81 s |
| `misbar-ai-funeral-en.png` | AI-generated | 57.95% | 0.31% | 57.95% | Inconclusive | 1.12 s |
| `misbar-funeral-claim-second.png` | AI-generated | 97.40% | 0.02% | 97.40% | Conflicting evidence | 8.07 s |

These results exposed a weak point: averaging incompatible detector outputs hides a strong signal. The revised code uses the highest suspicion signal for triage and separately marks detector disagreement. The Community model's near-zero result remains visible; the revised aggregation does not claim the models agree. The first two rows are the same underlying scene and should not be counted as independent successes.
