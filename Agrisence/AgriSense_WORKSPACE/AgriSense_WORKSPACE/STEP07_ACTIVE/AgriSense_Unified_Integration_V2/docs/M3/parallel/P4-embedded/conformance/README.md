# Actual pinned-validator conformance — development only
From repository root create private venv; pip install -r <P4>/conformance/requirements.txt
(byte-identical BASE requirements-contract-tests.txt). Run:

    /path/to/private-venv/bin/python <P4>/conformance/verify_wire_package.py --results /tmp/results.json

Runner resolves repository root, verifies immutable source bytes and Git blobs BEFORE
import, and uses actual iot.f01_contracts with explicit protocol/deployment. No api.app,
DB, broker, device or network access. It refuses altered source rather than accepting
moving code. Requires Git object BASE in checkout. Deliberate malformed .wire files are
not ordinary JSON; only strict validator may decide rejection. Canonical files separately
preserve expected RFC8785 bytes. Schemas supplement, not replace raw validator.

Executed/passed counts are runner CHECKS (source pins, vectors, correlation, schema,
coverage, JCS), not prior628 host tests nor target MCU certification. No C/C++ or JS
implementation is claimed; portable exact vectors are provided for target-team testing.
Target-toolchain/physical capability not qualified, not silently marked passed.
