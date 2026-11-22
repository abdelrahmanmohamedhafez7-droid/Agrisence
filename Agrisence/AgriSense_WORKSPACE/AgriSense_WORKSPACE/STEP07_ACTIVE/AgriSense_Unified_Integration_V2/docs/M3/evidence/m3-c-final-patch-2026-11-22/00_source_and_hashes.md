# Source commit and file hashes (verified 2026-11-22)

Tested source commit: `cafae74f9047a9d747c9b09f283f83a26f37e8bb`

```
$ git log --oneline -3
cafae74 M3-C: P0 post-conversion finite guard + P1 explicit ppm measurement basis + P1 criterion band evaluation status
9821230 M3-C closure: durable evidence capture for source commit 0e7918e (evidence-only; NOT the tested source commit)
0e7918e M3-C closure: correctness fixes for particle-size, sensor/lab, unit+criterion and authority boundary

$ git status --short   (clean)

$ sha256sum rules/nutrition_assessment.py tests/test_m3_c_reference_and_criteria.py tests/test_m3_c_api_integration.py
```
9ac4d92e9f743bed2950cdfd40fae1f366ec3b2b6e776146f834b24a52b51d63  rules/nutrition_assessment.py
28d5b4b666e1b79c4516b943232899fc5e7677dcd6fae9a7819686f6c3de3f41  tests/test_m3_c_reference_and_criteria.py
63dc5c40cf5b58ae543dada9cc9d3d260ed272346c36586084e43c3979d9777b  tests/test_m3_c_api_integration.py
