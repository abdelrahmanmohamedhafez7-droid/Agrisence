# Gate04 M11D — Real disease weight invocation diagnostic

M11D confirms the direct M11B multipart API path with **unmocked** installed disease prediction for cucumber and tomato when running in the real Windows environment. Synthetic locally created PNG images are used by default; this verifies basic runtime loading and contract only, not diagnostic performance. Optional human-provided images can be given via explicit paths. No images or predictions of synthetic images are logged as agronomic recommendations.

The script checks ten pinned M11C critical source SHA256 values against both installed files and source manifest, and requires the accepted M11C Windows and real-model evidence; then invokes the existing V1.5 disease predictor plus Rule5 through M11B using local TestClient, without replacing or monkeypatching the predictor. Fail closed on missing evidence, mismatched source, model-loading error, invalid image, incorrect crop scope, or unsafe output. All files under project root remain untouched.

No new candidate crop activated, no threshold changed, no device command, no persistence, no network weather and no actual simulator execution. This test does not substitute for reproducible curated real leaf-image evaluation or field assessment.
