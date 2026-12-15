# Historical CP02-R1 250-entry manifest snapshot

This directory preserves the pre-recovery current-manifest envelope byte-for-byte before Directive 07 regeneration. It is historical evidence, not the current handoff pointer.

- Original manifest SHA-256: `2ee2924f827adc81430db1f6686b623239ee0f422b206b5e1ecff36428ab79cb` (250 entries).
- Original sidecar SHA-256: `667f6dbb6f1c6618521c5d5f041edc0eb5f08b24408edef6c9002460d1856b1b`.
- Original verification receipt SHA-256: `d7a9e9e87c6b75b736b6a742e85f732cb3ecd4cb0bf0f22ed6937ed065ef37a7`.
- Original current-pointer SHA-256: `d516c080aa27709d41da8e032687e9f990fffe43fb30ae9bf5cabc7a60de0f99`.

The historical receipt records its original 250-entry verification. During Directive 07 preflight, seven referenced generated `.pyc` paths were absent because runtime caches had not survived. No bytecode/cache files were restored or inferred from the receipt. The envelope is retained unchanged to preserve provenance; the authoritative current manifest is regenerated separately with lane-local runtime-artifact exclusions.
