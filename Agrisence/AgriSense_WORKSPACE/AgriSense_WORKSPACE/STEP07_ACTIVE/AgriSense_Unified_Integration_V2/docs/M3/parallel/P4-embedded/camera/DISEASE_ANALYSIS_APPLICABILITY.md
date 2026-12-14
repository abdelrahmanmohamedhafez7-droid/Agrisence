# Optional image and disease branch
Reuse accepted CP01 B/C/E/routing evidence; six exact journey rows in paired matrix.
J1/J2/J4/J5 preplant: no disease invocation/image requirement/automatic capture requirement.
J3/J6 existing crop: optional image disease branch,independent of R4 and greenhouse R3.
No image -> awaiting_leaf_image; no silent crop/model fallback. Only registered tomato
(v1 EfficientNet-B0,10classes) and cucumber(v1 EfficientNet-B0+YOLO11n,6classes) supported,
with development/external-camera-validation limitations. Catalog presence is not model
coverage. Tomato RGB direct224resize; cucumber aspect-preserving224graypad and detector640
are model transforms,NOT capture configuration. CP05 executes no inference or diagnosis.

CAPTURE_REQUESTED != IMAGE_CAPTURED != IMAGE_TRANSFERRED != DURABLE_IMAGE_ADMITTED !=
IMAGE_ELIGIBLE_FOR_INFERENCE != INFERENCE_RESULT_AVAILABLE. These are conceptual stages,
not new F01 wire enums. A durable image token can notify only under future trusted G03,
not predict a disease. R5 guidance never authorizes pump/window/chemical actions.
