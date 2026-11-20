
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
from ultralytics import YOLO
from torchvision import models
from portable_preprocessing import build_transform

import torch
import numpy as np
import json
import hashlib
import math

KEYS = (
    "predicted_class",
    "confidence",
    "status",
    "model_version"
)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(
            lambda: f.read(1024 * 1024), b""
        ):
            h.update(block)
    return h.hexdigest()


class CucumberHybrid:

    def __init__(self, package_dir=None, device=None):

        self.base = (
            Path(package_dir)
            if package_dir
            else Path(__file__).resolve().parent
        )

        self.policy = json.loads(
            (self.base / "frozen_policy.json").read_text(
                encoding="utf-8"
            )
        )

        p = self.policy

        if p["status"] != "frozen_for_reserved_test":
            raise RuntimeError("Policy not frozen")

        if (
            p["ood_policy"]["automatic_leaf_miner_abstention"]
            or p["ood_policy"]["knn_gate"]
        ):
            raise RuntimeError("Unexpected OOD gate")

        if tuple(p["output_contract"]) != KEYS:
            raise RuntimeError("Output contract mismatch")

        self.classifier_path = self.base / "bestmodel.pt"
        self.detector_path = (
            self.base / "lesion_detector_yolo11n.pt"
        )

        for part, file in (
            ("classifier", self.classifier_path),
            ("detector", self.detector_path)
        ):
            if sha256(file) != p[part]["sha256"]:
                raise RuntimeError(
                    part + " weights checksum mismatch"
                )

        self.device = torch.device(
            device or (
                "cuda" if torch.cuda.is_available()
                else "cpu"
            )
        )

        self.transform = build_transform()
        self.detector = YOLO(str(self.detector_path))

        self.detector_names = {
            int(k): str(v).strip().lower()
            for k, v in self.detector.names.items()
        }

        if set(self.detector_names.values()) != {
            "angular_lesions",
            "anthracnose",
            "healthy",
            "leaf_miner"
        }:
            raise RuntimeError("Unexpected detector labels")

        checkpoint = torch.load(
            self.classifier_path,
            map_location="cpu",
            weights_only=True
        )

        self.classes = list(checkpoint["classes"])

        if self.classes != p["classifier"]["classes"]:
            raise RuntimeError(
                "Unexpected classifier class order"
            )

        state = next(
            (
                checkpoint[k]
                for k in (
                    "model_state",
                    "model_state_dict",
                    "state_dict",
                    "model"
                )
                if isinstance(checkpoint.get(k), dict)
            ),
            None
        )

        if state is None:
            raise RuntimeError(
                "Classifier weights unavailable"
            )

        self.classifier = models.efficientnet_b0(
            weights=None
        )

        self.classifier.classifier[1] = torch.nn.Linear(
            self.classifier.classifier[1].in_features,
            len(self.classes)
        )

        self.classifier.load_state_dict(
            state,
            strict=True
        )

        self.classifier = (
            self.classifier.to(self.device).eval()
        )

        self.temperature = float(
            p["classifier"]["calibration_temperature"]
        )

        self.conf = float(
            p["detector"]["confidence_threshold"]
        )

        self.iou = float(
            p["detector"]["iou_threshold"]
        )

        self.imgsz = int(
            p["detector"]["imgsz"]
        )

        self.margin = float(
            p["detector"]["roi_margin"]
        )

        self.min_side = int(
            p["detector"]["min_roi_side_pixels"]
        )

    def read_image(self, source):

        try:
            if isinstance(source, Image.Image):
                image = ImageOps.exif_transpose(
                    source
                ).convert("RGB")

            else:
                with Image.open(source) as original:
                    image = ImageOps.exif_transpose(
                        original
                    ).convert("RGB")

            if image.width < 1 or image.height < 1:
                return None

            return image

        except (
            OSError,
            TypeError,
            ValueError,
            UnidentifiedImageError
        ):
            return None

    def _roi(self, image, prediction):

        width, height = image.size

        source_h, source_w = map(
            int, prediction.orig_shape
        )

        if source_h <= 0 or source_w <= 0:
            raise RuntimeError(
                "Invalid detector image dimensions"
            )

        scale_x = width / source_w
        scale_y = height / source_h

        candidates = []
        boxes = prediction.boxes

        if boxes is not None and len(boxes):

            for coords, conf, class_id in zip(
                boxes.xyxy.cpu().numpy(),
                boxes.conf.cpu().numpy(),
                boxes.cls.int().cpu().numpy()
            ):

                label = self.detector_names[
                    int(class_id)
                ]

                if label == "healthy":
                    continue

                box = np.asarray(
                    coords, dtype=float
                )

                if (
                    not np.isfinite(box).all()
                    or not math.isfinite(float(conf))
                ):
                    continue

                x1, y1, x2, y2 = box.tolist()

                x1 = float(np.clip(
                    x1 * scale_x, 0, width
                ))

                x2 = float(np.clip(
                    x2 * scale_x, 0, width
                ))

                y1 = float(np.clip(
                    y1 * scale_y, 0, height
                ))

                y2 = float(np.clip(
                    y2 * scale_y, 0, height
                ))

                bw = x2 - x1
                bh = y2 - y1

                if bw <= 0 or bh <= 0:
                    continue

                left = max(
                    0,
                    math.floor(x1 - self.margin * bw)
                )

                top = max(
                    0,
                    math.floor(y1 - self.margin * bh)
                )

                right = min(
                    width,
                    math.ceil(x2 + self.margin * bw)
                )

                bottom = min(
                    height,
                    math.ceil(y2 + self.margin * bh)
                )

                if (
                    right - left < self.min_side
                    or bottom - top < self.min_side
                ):
                    continue

                candidates.append((
                    float(conf),
                    label,
                    (left, top, right, bottom)
                ))

        if not candidates:
            return image.copy(), "none"

        _, label, box = max(
            candidates,
            key=lambda item: item[0]
        )

        return image.crop(box), label

    def predict_batch_with_debug(self, images):

        if not images:
            return [], []

        detections = self.detector.predict(
            source=images,
            imgsz=self.imgsz,
            conf=self.conf,
            iou=self.iou,
            max_det=100,
            device=(
                0 if self.device.type == "cuda"
                else "cpu"
            ),
            verbose=False
        )

        if len(detections) != len(images):
            raise RuntimeError(
                "Detector output count mismatch"
            )

        crop_pairs = [
            self._roi(image, detection)
            for image, detection
            in zip(images, detections)
        ]

        full_batch = torch.stack([
            self.transform(image)
            for image in images
        ]).to(self.device)

        roi_batch = torch.stack([
            self.transform(crop)
            for crop, _ in crop_pairs
        ]).to(self.device)

        with torch.inference_mode():

            pfull = torch.softmax(
                self.classifier(full_batch).float()
                / self.temperature,
                dim=1
            )

            proi = torch.softmax(
                self.classifier(roi_batch).float()
                / self.temperature,
                dim=1
            )

            fc, fi = pfull.max(dim=1)
            rc, ri = proi.max(dim=1)

        outputs = []
        debug = []

        for i, (_, roi_label) in enumerate(
            crop_pairs
        ):

            full = self.classes[int(fi[i])]
            roi = self.classes[int(ri[i])]

            use_roi = (
                roi_label == "anthracnose"
                and roi == "Anthracnose"
            )

            chosen = roi if use_roi else full

            conf = float(
                rc[i] if use_roi else fc[i]
            ) * 100

            output = {
                "predicted_class": chosen,
                "confidence": round(conf, 2),
                "status": "accepted",
                "model_version":
                    self.policy["model_version"]
            }

            if tuple(output) != KEYS:
                raise RuntimeError(
                    "Output contract mismatch"
                )

            outputs.append(output)

            debug.append({
                "full_prediction": full,
                "roi_prediction": roi,
                "roi_label": roi_label,
                "fusion_prediction": chosen
            })

        return outputs, debug

    def predict(self, source):

        image = self.read_image(source)

        if image is None:
            return {
                "predicted_class": "Not Supported",
                "confidence": 0.0,
                "status": "inconclusive",
                "model_version":
                    self.policy["model_version"]
            }

        return self.predict_batch_with_debug(
            [image]
        )[0][0]


_PIPELINE = None


def predict_cucumber_image(source):

    global _PIPELINE

    if _PIPELINE is None:
        _PIPELINE = CucumberHybrid()

    return _PIPELINE.predict(source)
