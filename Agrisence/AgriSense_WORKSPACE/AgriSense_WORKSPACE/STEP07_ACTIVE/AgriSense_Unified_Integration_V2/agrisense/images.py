"""Safe file validation and photography guidance (not a disease/OOD detector)."""
from __future__ import annotations
from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MIN_SIDE_PIXELS = 96  # engineering-only guard for unusably tiny images
RECOMMENDED_SHORT_SIDE = 1024  # guidance only; not a trained quality threshold
ALLOWED_FORMATS = {'JPEG', 'PNG'}

class InvalidImage(ValueError):
    pass

def read_upload(raw: bytes) -> tuple[Image.Image, dict]:
    if not raw:
        raise InvalidImage('Empty image file')
    if len(raw) > MAX_FILE_BYTES:
        raise InvalidImage('Image exceeds 15 MiB upload cap')
    try:
        with Image.open(BytesIO(raw)) as source:
            fmt = source.format
            if fmt not in ALLOWED_FORMATS:
                raise InvalidImage('Only JPEG and PNG are supported')
            w, h = source.size
            if w*h > MAX_IMAGE_PIXELS:
                raise InvalidImage('Image exceeds 20 megapixel safety cap')
            if min(w, h) < MIN_SIDE_PIXELS:
                raise InvalidImage('Image too small to process reliably (minimum 96 pixels on each side)')
            source.load()
            out = ImageOps.exif_transpose(source).convert('RGB')
    except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError) as exc:
        if isinstance(exc, InvalidImage):
            raise
        raise InvalidImage('The uploaded image cannot be decoded safely') from exc
    warnings=[]
    if min(out.size) < RECOMMENDED_SHORT_SIDE:
        warnings.append('For clearer detail, try a photo with the shorter side around 1024 px or more; this is a recommendation, not a model requirement.')
    warnings.append('Keep one complete leaf in focus, with even lighting; do not force the camera to output 224x224.')
    return out, {'valid':True,'original_width':w,'original_height':h,
                 'oriented_width':out.width,'oriented_height':out.height,
                 'format':fmt,'warnings':warnings,
                 'note':'Image validation checks file usability, not disease validity or out-of-distribution confidence.'}

def image_guidance(crop: str) -> dict:
    if crop not in ('cucumber','tomato'):
        raise ValueError('crop_type must be cucumber or tomato')
    return {'crop_type':crop,
            'camera':{'recommended_short_side_px':RECOMMENDED_SHORT_SIDE,
                      'recommendation_only':True,'framing':'Single leaf, complete and in focus, neutral even lighting, no excessive digital zoom',
                      'formats':['jpg','jpeg','png'],
                      'file_limit_mib':15,
                      'do_not_resize_to_model_tensor_on_phone':True},
            'model_preprocessing':(
                {'classifier_tensor_px':[224,224],
                 'method':'Preserve aspect ratio with thumbnail and gray square padding; YOLO branch runs at imgsz 640.'}
                if crop=='cucumber' else
                {'classifier_tensor_px':[224,224],
                 'method':'Direct resize to 224x224 (original training inference); aspect ratio may change.'}
            ),
            'validated_photo_quality_thresholds':False}
