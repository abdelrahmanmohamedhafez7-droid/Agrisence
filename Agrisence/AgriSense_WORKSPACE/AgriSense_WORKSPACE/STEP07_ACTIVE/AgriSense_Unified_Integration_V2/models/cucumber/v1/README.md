# Cucumber AI Inference Package v1.0.0

Files:
- bestmodel.pt: EfficientNet-B0 classifier checkpoint
- lesion_detector_yolo11n.pt: auxiliary YOLO detector
- frozen_policy.json: frozen decision policy
- portable_preprocessing.py: original preprocessing
- inference.py: standalone inference interface
- verify_standalone.py: reproducibility checks

Usage:

```python
from inference import predict_cucumber_image
result = predict_cucumber_image("leaf.jpg")
print(result)
```

Output has exactly four fields:
predicted_class, confidence, status, model_version.

The frozen policy uses selective ROI fusion for Anthracnose.
Automatic Leaf Miner abstention and the kNN OOD gate
are disabled after failing known-class compatibility tests.

Not Supported currently represents an unreadable or
unusable image, NOT certified general unknown-disease
detection.

The ROI classifier confidence has not been independently
calibrated for cropped images.

Research prototype. Not an agronomic diagnosis.
