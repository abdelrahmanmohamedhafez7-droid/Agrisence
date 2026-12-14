# Image engineering and future transfer requirements

Exact BASE agrisense/images.py::read_upload accepts JPEG/PNG decoded with Pillow:
nonempty, <=15*1024*1024 bytes (15MiB), <=20,000,000 pixels, each side >=96pixels,
source.load, EXIF transpose, RGB conversion, safe decode rejection. A shorter side around
1024 is guidance only,NOT trained quality threshold; don't force camera output224x224.
F01 v2/v3 metadata permits JPEG ONLY,positive length<=15MiB,lowercase SHA256. Thus backend
PNG capability doesnot widen camera wire MIME. Byte hash must cover exact uploaded bytes,
not re-encoded RGB or metadata. Backend caps are not required ESP32-CAM resolution or
memory guarantees. Capture quality/pins/PSRAM/buffercount/nativebudget remain unresolved.

agrisense/adapters.py::get_adapter/predict selects registry crop/version/digest and validates
returned class/version/confidence; image validation != disease/OOD validity. Actual
models require qualified camera-domain evidence. CP05 doesnot execute Pillow/model/parser.
The inert adapter uses explicitly synthetic bytes and an injected decoder report. It
checks real synthetic byte length/hash against metadata and tests decoder rejection,
NOT real JPEG decode. Source limits statically pinned,not a reproduced backend campaign.

Future separately authorized HTTPS upload requires exact G03 identity/auth/scope/expiry,
certificate chain+hostname validation,revocation/rotation policy,redirect credential
protection,bounded streaming/time/memory,actual MIME/format/decode/pixel guards,exact byte
length/hash verification and atomic durable storage+receipt correlation/idempotency.
Receipt binds camera/boot/session/binding/deployment/resource/capture and bytes with
trusted owner proof. Durable image admission and inference jobs are distinct transactions.
No endpoint,path,hostname,authheader or implemented upload service is invented. MQTT
image_upload is metadata,NEVER an image blob channel. GeneralCentral owns final G03.
