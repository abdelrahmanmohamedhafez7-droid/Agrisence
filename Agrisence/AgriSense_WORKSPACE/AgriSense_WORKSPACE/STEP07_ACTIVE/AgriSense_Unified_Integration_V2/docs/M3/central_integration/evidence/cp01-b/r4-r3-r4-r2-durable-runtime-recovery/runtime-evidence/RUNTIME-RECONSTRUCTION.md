# Runtime reconstruction — measured record

RECONSTRUCTION_ALLOWANCE_CONSUMED=1 of MAXIMUM_ADDITIONAL_RUNTIME_RECONSTRUCTIONS=1

```
SOURCE_ARCHIVES=11/11 verified against pinned SHA-256 (no substitution)
BUILD_TOOL meson=1.9.2
BUILD_TOOL ninja=1.13.0.git.kitware.jobserver-pipe-1
BUILD_TOOL pkg-config=3.0.7
BUILD_EXIT=0
LOCAL_RUNTIME_PREFLIGHT=PASS
```

## Measured identity (new, not copied from history)

| Property | Measured value |
|---|---|
| CPython | 3.12.12 |
| SQLite | 3.50.4 |
| SQLite source id | 2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3 |
| OpenSSL | 3.0.20 |
| zlib | 1.3.1 |
| architecture | x86_64 |
| interpreter sha256 | 2fbe83b4377251640d150ecba193695e21a3e0b55d88ed9c97a615e1243c7d52 |
| package freeze entries | 123 |
| package freeze sha256 | 75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597 |
| pip check | No broken requirements found |

The package freeze reproducing the historical digest over 123 entries is a genuine
independent result: the same constraint set resolved to the same inventory.

## Native population

The rebuilt runtime yields 6 real ELF objects plus 15 reviewed symlinks, not the
historical 9 files. This is expected and permitted by the checkpoint ("do not impose
historical compiled native binary equality"; new source-attributable identities are
permitted). Newly measured hashes are frozen in native-hashes.sha256 and were not
back-filled with the old digests.

Reviewed symlinks are all legitimate SONAME or system-library links; four point at
in-system libraries (libX11, libXext, libffi, liblzma) that the build links against
rather than vendoring.

## Suppressed startup

`python -S` reports `no_site=1` with `prefix == base_prefix == .../runtime/python312`,
matching the corrected CPython 3.12.12 startup distinction. Controlled venv
activation and package visibility were verified separately (torch 2.11.0+cu130,
tensorflow 2.20.0, cv2 5.1.0, `torch.cuda.is_available() == False`).

`YOLO_AUTOINSTALL=False` sets `ultralytics.utils.AUTOINSTALL=False`; the runtime.sh
preflight gate asserts this and passed. Without the documented lane environment the
default is `True`; the lane always sets it, as recorded here.
