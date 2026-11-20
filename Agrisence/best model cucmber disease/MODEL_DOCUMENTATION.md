# Cucumber Disease Classification — Final Test Evidence

Model version: cucumber-model-v1.0.0

## Evaluation
Reserved internal Test: 4,192 images.
The evaluation was performed once using the frozen package.

| Metric | EfficientNet-B0 | Frozen Hybrid |
|---|---:|---:|
| Correct | 4157/4192 | 4156/4192 |
| Accuracy | 99.17% | 99.14% |
| Macro-F1 | 0.9911 | 0.9909 |
| Weighted-F1 | 0.9916 | 0.9914 |

## Evaluation integrity
- Frozen policy SHA-256: 1e2df3ace0b9f5214b8ce3e8406e56ea8af9099552feb37b20ee3c2144e0a530
- Inference package manifest SHA-256: b9c8f8b02de1860ff383dbb681b7a999a77f0b1004bf6867c2b67e4e0c5f6d8f
- Final report SHA-256: 77c935721a509cfa4b8d715b83d741f3fbc9325859f9547333bd4aafd5c30d3f
- No post-Test tuning or retraining
- No inference rerun for this evidence backup

## Limitations
- Internal held-out evaluation, not a new independent farm or camera study
- Six supported classes only
- General unknown-disease detection is not established
- Leaf Miner and kNN automatic OOD gates are disabled
- ROI classifier confidence has not been independently calibrated
- This is a research prototype, not a certified agronomic diagnosis

The frozen Hybrid pipeline made one additional classification
error relative to the full-image baseline on this internal Test.
No policy was changed in response.
