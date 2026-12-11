# A7 immutable reuse surface — actual source reads at the certified executable

A7_EXECUTABLE f0ec82adf501d39b0ef71a9ae18cc9ab891f0599 (tree a70c5fcdc7b9a133c53dd600ea491933be159c1d)

Nothing below is imported, copied or merged. Reads only.

## f01reuse.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/f01reuse.py, first 30 lines)
```python
"""Read-only reuse of the accepted F01 contract authorities.

Nothing in this module re-implements F01. It loads, by file path and without
importing any application package or startup code:

  * ``iot/f01_contracts.py``      - accepted structural validator (stdlib + rfc8785)
  * ``contracts/f01/v3/message.schema.json`` - accepted v3 structural projection
  * ``contracts/f01/vectors/v2/vectors.json`` - accepted interoperability vectors

The loader verifies the validator's SHA-256 against the accepted baseline value
before use, and refuses to run if the file differs. The expected protocol
version and the expected deployment are always supplied by the caller from
server-owned state; the wire can never select them.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ACCEPTED_VALIDATOR_SHA256 = "2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452"
ACCEPTED_V3_SCHEMA_SHA256 = "5d3e43e992079c5cd21411bbde31c409578a9abb8a2e184677330332a9ba4648"
ACCEPTED_V2_VECTORS_SHA256 = "2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848"

_VALIDATOR_REL = "iot/f01_contracts.py"
```

## trusted_context.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/trusted_context.py, first 30 lines)
```python
"""Trusted transport context evaluation for the A7-CP01 isolated harness.

This module models the *server-owned* decision that a future F02-B4 ingestion
boundary would have to make, using only:

  * broker-derived transport metadata (the authenticated principal, the source
    topic, the transport flags), and
  * synthetic server-owned state (``synthetic.SyntheticRegistry``), and
  * the accepted F01 authorities (``f01reuse.F01Authorities``).

It is an isolated feasibility model. It is NOT an authoritative registry, NOT a
replay ledger, NOT a command ledger and NOT a production gateway. It records no
durable state: every evaluation is a pure function of its inputs plus the
in-memory synthetic state of the current experiment.

Stage naming is deliberately explicit so each negative control can report the
actual causal rejection stage.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .f01reuse import F01Authorities
from .synthetic import SyntheticRegistry
```

## acl_preflight.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/acl_preflight.py, first 34 lines)
```python
"""Narrow development ACL check for an envelope-mode candidate.

This is not a complete broker configuration preflight. It does not validate
listeners, authentication, plugins, config includes, path races, or the ACL
actually read by a broker. Do not use this result as authorization evidence.
"""
from __future__ import annotations

import hashlib

from a7h.infra import build_acl_text


class UnsafeACL(ValueError):
    pass


def validate_synthetic_acl(text: str, registry, *, boundary_principal: str, observer_principal: str) -> str:
    """Reject all ACL deviations from the finite synthetic baseline.

    Exact comparison rejects extra lines, anonymous grants, patterns and
    includes. The independent prefix check also rejects any write grant
    outside the literal source namespace, even if a generator regresses.
    """
    expected = build_acl_text(registry, boundary_principal=boundary_principal,
                              observer_principal=observer_principal)
    if text != expected:
        raise UnsafeACL("ACL differs from finite synthetic baseline")
    active_user = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
```

## gate_a_tls_acceptance.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/gate_a_tls_acceptance.py, first 30 lines)
```python
"""Gate A acceptance: the actual TLS consuming rule, through deterministic fixtures.

Every case below is fed to the *real* consumed verifier (``r3_verify._verify_one`` via
``verify_controls``) using the contract this repository actually ships for the control. No rule is
simulated and no verdict is written here by hand.

Two disciplines make these causal rather than decorative:

1. **Only the named predicate changes.** Each mutation alters exactly the field under test and
   leaves every other required positive condition intact, so a refusal cannot be satisfied by an
   unrelated predicate collapsing.

2. **The refusal must name its predicate.** The contract maps each field to the predicate code it is
   refused under, so ``WRONG_LISTENER_IDENTITY`` is only a success if the verdict carries
   ``REFUSED_FOR_LISTENER_IDENTITY`` -- not merely "something failed".

The historical defect this replaces: ``OUTSIDE_OBSERVATION_WINDOW`` previously deleted the required
diagnostic text, so it demonstrated diagnostic-content refusal and was recorded as a window refusal.
Here the window case keeps valid diagnostic text and moves only the window.
"""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
from pathlib import Path

from a7h import r3_verify
```

## gate_d_authorization_acceptance.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/gate_d_authorization_acceptance.py, first 30 lines)
```python
"""Gate D acceptance: the real pre-dispatch authorization decision.

The previous evidence exercised ``r3_cli._verifier_stage``, which is post-selection verification:
it runs after the population has been chosen. Central asked for the actual pre-dispatch decision,
which is ``r3_cli._authoritative_authorized``. This module drives that function directly, with an
isolated disposable assignment and an isolated disposable authorization record.

The discipline that makes the positive case meaningful: the *permitted* population is established
independently, from the consumed manifest and the reviewed mode, before any record is written. The
record is then compared against that authority. A record that agreed only with a correspondingly
mutated assignment would prove nothing, so the assignment is held fixed at the exact authorized
population while the record is mutated.

Interpretation stated plainly: the mutated records are *supposed* to be refusable, and a refusal is
the correct outcome. Where a mutation is refused only because the authority does not exist in this
host (no Central authorization record is issued in R3), the result is recorded as a refusal of that
kind rather than as a causal proof about the mutated field.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import os
import tempfile
from pathlib import Path

from a7h import r3_cli, r3_gate
```

## gate_b_expiry_acceptance.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/gate_b_expiry_acceptance.py, first 26 lines)
```python
"""Gate B acceptance: the expiry authority helper, reached through the real verifier.

The residual Central identified is specific: ``r2_authority`` existed and its own tests passed, but
the normal verifier still did ``if not corrected:`` -- any truthy value satisfied a causal-isolation
claim. A helper nothing in the consumed path calls is not a connected implementation.

Every case below therefore goes through ``r3_verify.verify_controls`` for the real
``A7-R2R1-G03``-family contract, and the verdict is the verifier's. Nothing here calls the helper
directly to *decide* an outcome; the helper is only ever reached via the record's own field.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
from pathlib import Path

from a7h import r2_authority, r3_verify

#: Contract that carries the expiry qualification and the corrected-authority hook.
CONTRACT_ID = "A7-R2R1-G03C"


```

## gate_c_record_acceptance.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/gate_c_record_acceptance.py, first 26 lines)
```python
"""Gate C acceptance: the genuine G04-CASES record and its required mutation matrix.

The record verified here is the one the real node actually emitted, copied unchanged from its run
directory. Nothing in this module reconstructs it: ``R03_EMITTED_CONTROLS``-style transcription is
exactly what Central ruled out, so the run directory is read directly.

Each mutation alters one field of that genuine record and is judged by the normal control verifier
under the consumed 165-control manifest. A mutation counts only when the refusal names the predicate
it changed -- otherwise an unrelated failure would be indistinguishable from the one under test.

The stage mutation is deliberately not a rejection-stage requirement: the emitting node is a bare
structural control with no expected rejection stage, so inventing one would test a contract that does
not exist. It mutates the stage attribution *away* from the declared (absent) stage instead.
"""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
from pathlib import Path

from a7h import r3_verify

CONTROL_ID = "A7-R3R1-G04-CASES"
```

## gate_e_boundary_acceptance.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/gate_e_boundary_acceptance.py, first 26 lines)
```python
"""Gate E acceptance: committed-object verification at the declared immutable boundary.

The inventory names a boundary commit and tree, and the expectations were taken there. Verification
must judge freshly fetched objects against that boundary. It previously resolved through ``HEAD``,
which is not the boundary: the branch moves, so the expectations were silently compared against
content they were never taken from.

Coverage is likewise derived independently of the supplied inventory. Taking required coverage *from*
the inventory would let an inventory that omits an artifact declare that artifact unnecessary.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
from pathlib import Path

from a7h import r4_manifest

#: The object that genuinely differs between the declared boundary and the current HEAD, used to
#: prove that the boundary -- not HEAD -- is what is read.
DIVERGENT = ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
             "FINALIZED_ARTIFACT_INVENTORY.json")
```

## supported_receiver.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/supported_receiver.py, first 30 lines)
```python
"""Finite selected synthetic TLS receiver, not an authoritative runner."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import stat
import sys

from a7h import harness_support as hs
from a7h.supported_profile import UnsupportedProfile
from a7h.synthetic import FIXTURE_PATH


def validate_receiver_argv(argv: list[bytes], config_path: Path) -> None:
    expected = [os.fsencode(sys.executable), b"-m", b"a7h.boundary",
                b"--config", os.fsencode(config_path), b""]
    if argv != expected:
        raise UnsupportedProfile("receiver executable argument vector mismatch")


def verify_supported_receiver(broker, boundary) -> dict[str, object]:
    """Check actual selected broker and receiver; stop both on any failure.

    This bounded revalidation runs at explicit lifecycle checkpoints. It does
    not prevent transient same-UID substitution or watch continuously.
    """
    try:
        broker.verify_supported_live()
```

## r4_acceptance_discriminators.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/r4_acceptance_discriminators.py, first 24 lines)
```python
"""A7 R4 targeted acceptance discriminators: ordered population binding and strict record / pin
validation (controls P-01..P-16 and S-01..S-15).

These controls exist because the independent review of the consolidated candidate found two
source defects that the I1-I20 issuance controls did not discriminate:

* the authorization predicate compared ``sorted(population)`` with ``sorted(permitted)``, so a
  reordered assignment or a reordered, *correctly signed* record was AUTHORIZED although the
  population digest binds the order;
* the record was parsed with ``json.loads`` (duplicate keys resolved silently), the key pin was
  compared with ``recorded is not None and recorded != observed`` (an absent pin field constrained
  nothing), and ``None`` passed several signer / fingerprint comparisons.

Every population control drives the **real** gate callsite (``r3_cli._authoritative_authorized``)
with a record signed by an isolated fixture key over exactly the mutated content, so a refusal is
attributable to the population binding and never to a signature that no longer matches. The
reordered assignment and the reordered record are tested independently.

Run:  python3 -m a7h.r4_acceptance_discriminators [output.json]
Exit: 0 only when every control records the outcome it names.
"""
from __future__ import annotations

import copy
```

## synthetic.py  (f0ec82ad:docs/M3/parallel/A7/harness/a7h/synthetic.py, first 22 lines)
```python
"""Synthetic server-owned state for the A7-CP01 isolated harness.

The state in ``fixtures/synthetic_registry.json`` is the *server-owned* side of
the experiments: principal -> node mapping, tenant scope, deployment, binding
revision, capabilities, boot and session identity. Nothing here is derived from
a wire message, a topic string or a client identifier.

This is NOT an authoritative registry. F02-B4 owns the real registry, replay
and receipt semantics; F02-C owns freshness and recovery; F03 owns the command
ledger. The lifecycle mutators below exist only so the isolated authorization
harness can represent stale sessions, superseded boots and revoked credentials
without inventing policy for those milestones.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

HARNESS_ROOT = Path(__file__).resolve().parent.parent
```
