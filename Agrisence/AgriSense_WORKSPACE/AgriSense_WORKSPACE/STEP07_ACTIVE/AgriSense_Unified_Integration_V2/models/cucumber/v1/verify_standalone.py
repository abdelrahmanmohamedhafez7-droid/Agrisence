
from pathlib import Path
from collections import defaultdict
import csv
import sys

from inference import CucumberHybrid

if len(sys.argv) != 2:
    raise RuntimeError(
        "Pass validation audit CSV path"
    )

source = Path(sys.argv[1])

with source.open(
    encoding="utf-8",
    newline=""
) as f:
    rows = list(csv.DictReader(f))

assert len(rows) == 4193

by_class = defaultdict(list)

for row in rows:
    by_class[row["true_label"]].append(row)

selected = []

for label in sorted(by_class):

    group = by_class[label]

    for index in (
        0,
        len(group) // 3,
        2 * len(group) // 3,
        len(group) - 1
    ):
        selected.append(group[index])

# Additional ROI, leaf-alert and invalid-box cases.
for predicate in (
    lambda r: (
        r["roi_label"] == "anthracnose"
        and r["roi_prediction"] == "Anthracnose"
    ),
    lambda r: (
        str(r["leaf_miner_alert"]).lower()
        == "true"
    ),
    lambda r: (
        int(r["invalid_lesion_boxes"]) > 0
    )
):
    selected.extend([
        r for r in rows
        if predicate(r)
    ][:3])

unique = []
seen = set()

for row in selected:
    if row["path"] not in seen:
        unique.append(row)
        seen.add(row["path"])

assert len(unique) >= 24

pipe = CucumberHybrid()
verified = 0

for start in range(0, len(unique), 8):

    batch = unique[start:start + 8]

    imgs = [
        pipe.read_image(r["path"])
        for r in batch
    ]

    if any(x is None for x in imgs):
        raise RuntimeError(
            "Validation image not readable"
        )

    outputs, debug = pipe.predict_batch_with_debug(
        imgs
    )

    for reference, output, internal in zip(
        batch, outputs, debug
    ):

        for key in (
            "full_prediction",
            "roi_prediction",
            "fusion_prediction",
            "roi_label"
        ):
            if internal[key] != reference[key]:
                raise RuntimeError(
                    "Standalone mismatch for "
                    + reference["path"]
                    + " field " + key
                )

        if (
            output["predicted_class"]
            != reference["fusion_prediction"]
        ):
            raise RuntimeError(
                "Standalone class mismatch"
            )

        if list(output) != [
            "predicted_class",
            "confidence",
            "status",
            "model_version"
        ]:
            raise RuntimeError(
                "Unexpected output contract"
            )

        if (
            output["status"] != "accepted"
            or not 0 <= output["confidence"] <= 100
        ):
            raise RuntimeError(
                "Invalid prediction"
            )

        verified += 1

invalid = pipe.predict(
    "/path/that/does/not/exist.jpg"
)

assert invalid == {
    "predicted_class": "Not Supported",
    "confidence": 0.0,
    "status": "inconclusive",
    "model_version": "cucumber-model-v1.0.0"
}

print(
    "STANDALONE_REFERENCE_MATCHES:",
    verified
)

print(
    "STANDALONE_INVALID_INPUT_CONTRACT: PASS"
)

print("STANDALONE_INFERENCE_VERIFIED")
