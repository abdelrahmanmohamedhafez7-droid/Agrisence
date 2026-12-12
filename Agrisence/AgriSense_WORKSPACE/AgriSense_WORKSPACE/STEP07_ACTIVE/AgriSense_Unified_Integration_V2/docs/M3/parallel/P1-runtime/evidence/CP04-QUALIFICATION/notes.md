# Same-runtime qualification

The first wrapper run misspelled `AGRISENCE_RUNTIME_ROOT`; GLX and preflight failed before touching the intended runtime. The P1-owned wrapper alone was corrected. The second run completed with exit 0; `result.json` captures the actual predicates. Neither historical script nor native binaries were altered. The GLX recheck compiled only a disposable test probe; no runtime library was rebuilt.

The historical E2 command installed `pytest==9.2.0` through `requirements-unified.txt` → `requirements.txt`. The frozen 123-entry reference explicitly includes it. This conflicts with the directive's separate instruction not to install pytest. No standalone pytest installation or test campaign was performed. The exact environment is preserved for Central's disposition; removing pytest would break byte-identical qualification. No unlisted test, broker, or build tool was added.

`distutils-precedence.pth` was supplied by the pinned setuptools 81.0.0 distribution. The A3 PTH baseline records the observed 151-byte shim; current bytes match its digest. It is executable setuptools startup code, not an owner-specific path addition. Package report archive hashes are index-provided archive metadata, not hashes derived from installed RECORD files. Declared licenses are recorded where available; redistribution and complete portable-input provenance require separate review.

The package environment is absolute-path and has not been tested for portability. A no-GPU result under the CPU execution settings does not prove physical GPU absence.
