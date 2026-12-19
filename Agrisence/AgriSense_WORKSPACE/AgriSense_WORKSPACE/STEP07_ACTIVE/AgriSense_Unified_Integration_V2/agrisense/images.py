"""Safe file validation and photography guidance (not a disease/OOD detector)."""
from __future__ import annotations
from io import BytesIO
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MIN_SIDE_PIXELS = 96  # engineering-only guard for unusably tiny images
RECOMMENDED_SHORT_SIDE = 1024  # guidance only; not a trained quality threshold
ALLOWED_FORMATS = {'JPEG', 'PNG'}
# Contentless-frame guard. This is INPUT SAFETY, not an out-of-distribution gate, not a
# confidence threshold and not an accuracy claim: it refuses frames that provably carry no
# image content (a uniform or near-uniform field such as a lens cap, a blank wall or a
# synthesised grey probe) before they can be scored as an accepted scientific result.
# MIN_CONTENT_STDDEV is in 8-bit grey levels on the luminance channel.
MIN_CONTENT_STDDEV = 1.0
MAX_COLOURS_FOR_CONTENTLESS = 4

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
    content = require_usable_content(out)
    return out, {'valid':True,'original_width':w,'original_height':h,
                 'content_check': content,
                 'oriented_width':out.width,'oriented_height':out.height,
                 'format':fmt,'warnings':warnings,
                 'note':'Image validation checks file usability, not disease validity or out-of-distribution confidence.'}


def require_usable_content(image: Image.Image) -> dict:
    """Refuse a demonstrably contentless frame. Returns the measurement it refused on.

    The approved models do not abstain on unusable input by themselves (measured: a uniform
    grey 640x480 frame is scored `Downy_Mildew 32.78 accepted` by the frozen cucumber package).
    The refusal therefore belongs to the boundary, not to the model: the frozen artifacts,
    weights and inference algorithms stay exactly as they are.
    """
    grey = image.convert('L')
    stat = ImageStat.Stat(grey)
    spread = float(max(stat.stddev) if stat.stddev else 0.0)
    colours = image.convert('RGB').getcolors(maxcolors=MAX_COLOURS_FOR_CONTENTLESS + 1)
    distinct = None if colours is None else len(colours)
    contentless = spread < MIN_CONTENT_STDDEV or (distinct is not None
                                                  and distinct <= MAX_COLOURS_FOR_CONTENTLESS)
    measurement = {'luminance_stddev': round(spread, 3), 'distinct_colours': distinct,
                   'min_luminance_stddev': MIN_CONTENT_STDDEV, 'contentless': contentless,
                   'note': ('Frame-usability guard only; not an OOD gate, not a confidence '
                            'threshold and not a diagnosis.')}
    if contentless:
        raise InvalidImage('Image contains no usable content (uniform or near-uniform frame); '
                           'refusing to publish a model result for it')
    return measurement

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
