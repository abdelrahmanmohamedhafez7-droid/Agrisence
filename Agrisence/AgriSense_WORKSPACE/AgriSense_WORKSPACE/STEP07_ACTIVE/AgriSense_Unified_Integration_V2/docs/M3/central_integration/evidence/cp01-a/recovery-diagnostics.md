# Runtime verification diagnostics

The native/CPython/package build itself completed and its pinned preflight passed.
Two subsequent evidence-capture invocation issues were preserved and corrected;
neither required a rebuild or changed the runtime.

1. **Independent dependency probe, attempt 1:** the direct probe omitted
   `LD_LIBRARY_PATH=<runtime>/deps/lib:<runtime>/deps/lib64`, so `cv2` could not
   resolve `libGL.so.1`. The original traceback is retained as
   `runtime/runtime-dependency-preflight-attempt1-fail.log`, original SHA-256
   `d07e16b791ff646c6b34a5b0be5c4c57358d307ed684cd6e794dbdba64cc5cd4`.
   The corrected isolated invocation used the same private library path as
   `runtime.sh` and passed all dependency assertions, with no application import
   and in-memory SQLite only.
2. **Native hash capture, attempt 1:** `find -type f` intentionally excluded the
   `libz.so.1`, `libGL.so.1`, and `libGLX.so.0` symlinks. The partial capture is
   retained as `runtime/runtime-native-hashes-attempt1-partial.sha256`, original
   SHA-256 `bbdad21d79ecbd66a5e8b21f92262fd2a3be1b957c9ef4658da190ccf691384a`.
   The final capture follows those symlinks for content hashing while retaining
   their alias paths. `native-linkage.txt` independently records their resolved
   private dependencies.

The full build log remains byte-identical at `runtime/runtime-build.log`, SHA-256
`849a58187c0f73d019d5accf08c6640ad09e590b87f98a82a276f2f67d5b72dc`.
No failed attempt was deleted or presented as a successful integrated test.
