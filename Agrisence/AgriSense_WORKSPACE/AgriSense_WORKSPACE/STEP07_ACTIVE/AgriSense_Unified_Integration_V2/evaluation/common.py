"""Small, deterministic test-dataset utilities (Python stdlib + Pillow)."""
from __future__ import annotations
import csv
import hashlib
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageOps

# Exact PlantDoc class folder names, from upstream PlantDoc classification split.
# The yellow-virus label is underspecified and MUST be reviewed before scoring.
PLANTDOC_TOMATO_MAPPING = {
    'Tomato Early blight leaf': ('Tomato___Early_blight', 'dataset_label'),
    'Tomato Septoria leaf spot': ('Tomato___Septoria_leaf_spot', 'dataset_label'),
    'Tomato leaf': ('Tomato___healthy', 'dataset_label'),
    'Tomato leaf bacterial spot': ('Tomato___Bacterial_spot', 'dataset_label'),
    'Tomato leaf late blight': ('Tomato___Late_blight', 'dataset_label'),
    'Tomato leaf mosaic virus': ('Tomato___Tomato_mosaic_virus', 'dataset_label'),
    'Tomato leaf yellow virus': ('Tomato___Tomato_Yellow_Leaf_Curl_Virus', 'needs_label_review'),
    'Tomato mold leaf': ('Tomato___Leaf_Mold', 'dataset_label'),
    'Tomato two spotted spider mites leaf': ('Tomato___Spider_mites Two-spotted_spider_mite', 'dataset_label'),
}

MANIFEST_FIELDS = ['image_path','crop_type','expected_class','source_dataset','source_split',
                   'source_id','source_url','source_folder','label_status','label_reviewed_by_specialist',
                   'eligibility','hold_reason','sha256','dhash','notes']
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png'}


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dhash_bytes(raw: bytes) -> int:
    with Image.open(BytesIO(raw)) as orig:
        im = ImageOps.exif_transpose(orig).convert('L').resize((9, 8))
        p = list(im.getdata())
        h = 0
        for y in range(8):
            for x in range(8):
                h = (h << 1) | int(p[y * 9 + x] > p[y * 9 + x + 1])
    return h


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def write_manifest(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as fp:
        writer=csv.DictWriter(fp, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows([{key: row.get(key, '') for key in MANIFEST_FIELDS} for row in rows])


def read_manifest(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as fp:
        rd=csv.DictReader(fp)
        required={'image_path','crop_type','expected_class','eligibility','source_dataset','source_split'}
        if not required.issubset(rd.fieldnames or []):
            raise ValueError(f'Manifest missing required columns: {sorted(required-set(rd.fieldnames or []))}')
        return list(rd)
