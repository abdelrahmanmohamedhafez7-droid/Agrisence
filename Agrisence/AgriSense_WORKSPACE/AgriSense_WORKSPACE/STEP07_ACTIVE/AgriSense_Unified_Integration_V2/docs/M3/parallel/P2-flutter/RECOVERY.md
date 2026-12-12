# P2 recovery and continuation

Recover from the authenticated tip of `parallel/p2-flutter-handoff`. The CP04 independent review refers to the immutable CP03 subject `4ef826f76b695527dd0322d8dae4053cc8384b33` (tree `88f8b6c78afe83f072208eb078f37064b4d13361`). Backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, tree `2857740bc8733b6db5336f855138c854a476c451`. See `CP04_ACCEPTANCE.json`. Do not reset or replace unpublished work before verifying it.

From the package root, in a clean virtual environment with `mock/requirements.txt` installed, run:

```bash
python conformance/validate_cp03.py
python conformance/build_contract_manifest.py --check
python -m pytest -q -p no:cacheprovider conformance/test_cp02b_r2.py conformance/test_cp02b_r2a.py conformance/test_cp02b_r2b.py conformance/test_cp02b_r3.py conformance/test_cp03.py
python conformance/journey_runner_cp02b_r2b.py
python conformance/sample_contract_client.py --profile mock --journey all
```

The CP03 transfer inventory and `package_cp03.py --check` describe the immutable CP03 subject, not a later metadata-only successor. Do not regenerate historical evidence on the successor. The current artifact manifest covers all current package files except itself. A missing `rfc3339-validator` can break timestamp checks. Historical Git-pinned campaigns must be checked at their original subjects; do not reinsert stale PENDING markers.

Next: General Central reviews shared interface decisions; owner controls release and merge. No production, live staging, device operation or actual Flutter app acceptance is authorized by the lane.
