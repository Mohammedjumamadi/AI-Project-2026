# Public image samples for AIMV smoke checks

These four labeled examples were selected from the MIT-licensed [Mirage-Test dataset](https://huggingface.co/datasets/Yunncheng/Mirage-Test), pinned to dataset revision `820a191`. Only four images were downloaded; the full dataset is 41.2 GB.

| Local file | Expected label | Dataset path |
|---|---|---|
| `ai-human-flux-1.jpg` | AI-generated | `Human/1_fake/Flux_xhs_v2/img_1.jpg` |
| `ai-human-flux-10.jpg` | AI-generated | `Human/1_fake/Flux_xhs_v2/img_10.jpg` |
| `real-human-1.png` | Real photo | `Human/0_real/0000b3149603b8e81dbef89f7abe7e52cb24043d406748b4bfaaa09927cc444d.png` |
| `real-human-2.jpg` | Real photo | `Human/0_real/00074a3c30ddf0053f3babdd4d795ef66b94f317d32e6b8f0c838bb4bc819d8b.jpg` |

See [results.md](results.md) for the local analyzer outputs. These are smoke-check examples, not a representative accuracy benchmark.

Additional targeted checks:

- [Fact-checked Libya image samples and local results](libya/README.md)
- [Photoshop-composited spider example](manipulated/README.md)
- [Receipt forgery smoke-test results](receipts-results.md)
