# Flutter handoff — no UI yet

For Flutter mobile, use `flutter_example/agrisense_api_client.dart` with the `http` package. It has three reusable methods: `predictDisease(cropType, imagePath)`, `imageGuidance(cropType)`, and `evaluateRule(ruleNumber, payload)`.

1. On the crop-selection screen, save `cropType` as exactly `cucumber` or `tomato` in application state. **No model runs simply from selecting the crop.**
2. On the photo screen, request `imageGuidance(cropType)` to show the right instructions, capture/pick a full-resolution JPEG/PNG, and call `predictDisease` with the chosen crop. Do not force 224x224 preprocessing in Flutter.
3. Show `prediction.predicted_class`, `confidence * 100`, and the `rule_5.details.guidance_status`. If `not_mapped`, show that the classification has no reviewed guidance, not a fabricated treatment. If `provisional_unreviewed`, show the specialist-review disclaimer. If `inconclusive`/`no_classification`, request a clearer photo or specialist review.
4. Other screens call the Rules endpoints with `Reading` metadata. For simulation screens, set `source=simulation` for synthetic samples and maintain scenario state on the simulation side.
5. `http://127.0.0.1:8000` from a phone is the phone itself, not the backend. Use LAN IP for physical phone, `http://10.0.2.2:8000` for Android emulator (only when API is accessible), and HTTPS/authentication before real deployment.
6. This example uses `MultipartFile.fromPath` for Flutter **mobile/desktop**. Flutter web needs a bytes-based upload (`MultipartFile.fromBytes`) and configured CORS origins. It is not a complete application.

The backend contains **no accounts/authentication** and binds locally in the README. Do not expose it directly to the public internet.
