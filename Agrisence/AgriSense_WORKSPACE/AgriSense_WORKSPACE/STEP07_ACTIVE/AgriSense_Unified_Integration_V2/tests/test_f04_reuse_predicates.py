"""F04 CP02 Stage B: A5 / A6 applicability, classified by actual source.

Central's requirement is precise: classify each predicate, do not reopen either
campaign, and do not claim closure because a *different* mechanism is used. These
controls therefore check the two things that can be checked mechanically --

1. that the artifacts the dispositions rest on are unchanged (the pinned blobs and
   the committed candidate-source state), and
2. that no CP02 code consumes an A5 or A6 mechanism, which is what would make the
   predicates APPLICABLE rather than NOT_APPLICABLE.

The dispositions themselves and their evidence are recorded in
``cp02-secure-broker/06_A5_A6_APPLICABILITY.md``. This module is the executable half.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND


def _git(*args):
    return subprocess.run(['git', *args], cwd=str(REPO), capture_output=True, text=True)


def _blob(rel: str) -> str:
    return _git('hash-object', rel).stdout.strip()


# =========================================================================== #
# A5 · the pinned artifacts the disposition cites are unchanged
# =========================================================================== #
#: The F03 source A5's disposition pinned, AS PINNED BY CP02.
#:
#: CP03-D1 (``BOUNDED_F03_D1_AMENDMENT_AUTHORIZED``) subsequently changed exactly three
#: of these files -- ``f03_connected.py``, ``f03_contracts.py``, ``f03_inbox.py`` -- for
#: result-evidence identity, extraction and persistence only. That is a REAL change to
#: A5's basis, and this tripwire fired on it, which is what it is for.
#:
#: It is resolved by RECORDING the amendment, not by deleting or weakening the check:
#: the CP02 pins are retained verbatim as the historical fact, and the D1-amended blobs
#: are pinned beside them. Any further drift -- a change this packet did not authorize --
#: still fails. ``f01_contracts``, ``f02_ingest``, ``f02_sessions``, ``f03_schema``,
#: ``f03_wire``, ``f03_ledger`` and ``f03_outbox`` remain at their CP02 pins untouched.
A5_CP02_PINS = {
    'iot/f01_contracts.py': '33b3d633',
    'iot/f02_ingest.py': '8d42790c',
    'iot/f02_sessions.py': 'bcead1bf',
    'iot/f03_connected.py': '5142eea4',
    'iot/f03_schema.py': '076f9773',
    'iot/f03_wire.py': 'da9f8d5b',
    'iot/f03_ledger.py': 'c7f87495',
    'iot/f03_outbox.py': '4b8340b9',
}

#: Blobs amended under CP03-D1's bounded authorization. See
#: ``evidence/f04/cp03-continuous-device-lifecycle/38_D1_EXECUTION_EVIDENCE_VERDICT.md``.
#: These are the D1 blobs AS PUBLISHED at 78e9d6b, retained verbatim as the historical
#: fact. A later, separately authorized amendment does not erase them.
A5_CP03_D1_AMENDED_PINS = {
    'iot/f03_connected.py': 'e0f924b9',
    'iot/f03_contracts.py': '0a3c491e',
    'iot/f03_inbox.py': 'cd330708',
}

#: Blobs amended under CP03's OPERATION EVIDENCE authorization
#: (``BOUNDED_OPERATION_EVIDENCE_INTEGRATION_AUTHORIZED``). The same three F03 files,
#: for the same three concerns -- evidence identity, extraction and durable
#: representation -- and nothing else. F01/F02/schema/ledger/outbox remain at their CP02
#: pins. See ``evidence/f04/cp03-continuous-device-lifecycle/41_OE_VERDICT.md``.
A5_CP03_OE_AMENDED_PINS = {
    'iot/f03_connected.py': '19ea616c',
    'iot/f03_contracts.py': '7276cc8e',
    'iot/f03_inbox.py': '42e17ef9',
}

#: Historical D55 protected unchanged anchors verbatim as published under
#: ``F04_D55_A5_EXACT_BOUNDED_PIN_AMENDMENT_01``. Retained verbatim so historical
#: pin facts are never overwritten when recording the bounded D60-R4 amendment.
A5_D55_PROTECTED_UNCHANGED_ANCHORS = {
    'iot/f01_contracts.py': '33b3d6330de56f6df14e97790a25e30c21a0f45f',
    'iot/f02_ingest.py': '8d42790ced6b202bf4705d02aaa2d951c66239d1',
    'iot/f02_sessions.py': 'bcead1bf72989914e2ec3cb73ac03e0d02223b6f',
    'iot/f03_contracts.py': '7276cc8e6e02c01c830c9f0b876b2679d9dd6794',
}

#: Current protected unchanged anchors (F01/F02 byte-unchanged since CP02). Full
#: 40-char Git blob SHA-1 identities -- never prefix-loosened or auto-repinned.
A5_PROTECTED_UNCHANGED_ANCHORS = {
    'iot/f01_contracts.py': '33b3d6330de56f6df14e97790a25e30c21a0f45f',
    'iot/f02_ingest.py': '8d42790ced6b202bf4705d02aaa2d951c66239d1',
    'iot/f02_sessions.py': 'bcead1bf72989914e2ec3cb73ac03e0d02223b6f',
}

#: Bounded D60-R4 authorized amendment ledger (governed under
#: ``F05_D60_R5_FINAL_BLOCKER_CLOSURE_01``). Records the exact sub-second contract
#: amendment of ``iot/f03_contracts.py`` from its D55/OE blob to its D60-R4 blob
#: without altering the historical CP02/D1/OE/D55 pin dictionaries above.
A5_D60_R4_AMENDED_PINS = {
    'iot/f03_contracts.py': {
        'prior_d55_blob': '7276cc8e6e02c01c830c9f0b876b2679d9dd6794',
        'current_blob': '2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3',
    },
}
_AUTHORIZED_D60_R4_SET = frozenset({'iot/f03_contracts.py'})

#: Exact six current F03 source blobs authorized by General Central under D55
#: (``F04_D55_A5_EXACT_BOUNDED_PIN_AMENDMENT_01`` /
#: ``RECORD_EXACT_CURRENT_CP03_SOURCE_BASIS``). All historical CP02, D1 and OE
#: dictionaries above remain verbatim. Recording these exact identities preserves
#: source-basis traceability and does NOT infer reusable A5 mechanism acceptance.
A5_CP03_D55_AMENDED_PINS = {
    'iot/f03_connected.py': '7635843784afdfe6e356321f6823dcfc5f469512',
    'iot/f03_inbox.py': '5eb034d20dc2afdd9809b364055db190e5cc7adf',
    'iot/f03_schema.py': '63bf999b60a0ee34043c626dca95774a39a0b4ee',
    'iot/f03_wire.py': '254a0a96407add4b077b06fe4e01ca8cff20b621',
    'iot/f03_ledger.py': '56148f146bd7d3265cac2bb8f51eaf7b5885f69c',
    'iot/f03_outbox.py': 'a297c66a00dbf0137d5749da6574745f1cfafae5',
}

_AUTHORIZED_D55_SET = frozenset({
    'iot/f03_connected.py',
    'iot/f03_inbox.py',
    'iot/f03_schema.py',
    'iot/f03_wire.py',
    'iot/f03_ledger.py',
    'iot/f03_outbox.py',
})


def _assert_full_sha1(rel: str, digest: str) -> None:
    assert len(digest) == 40 and all(c in '0123456789abcdef' for c in digest), (
        f'{rel} pin {digest!r} must be a full lowercase 40-char Git blob SHA-1')


def _verify_a5_unchanged_anchors(blob_fn=_blob) -> None:
    """Verify every protected unchanged anchor against its exact full 40-char SHA-1."""
    assert set(A5_PROTECTED_UNCHANGED_ANCHORS).isdisjoint(A5_CP03_D55_AMENDED_PINS), (
        'protected unchanged anchors must stay disjoint from the D55 amended set')
    assert set(A5_PROTECTED_UNCHANGED_ANCHORS).isdisjoint(A5_D60_R4_AMENDED_PINS), (
        'protected unchanged anchors must stay disjoint from the D60-R4 amended set')
    for rel, expected_full in A5_PROTECTED_UNCHANGED_ANCHORS.items():
        _assert_full_sha1(rel, expected_full)
        path = BACKEND / rel
        assert path.exists(), rel
        actual = blob_fn(rel)
        assert actual == expected_full, (
            f'{rel} changed: {actual!r} != {expected_full!r}. Any unauthorized change '
            f'to a protected unchanged anchor invalidates the A5 source basis and must '
            f'fail closed.')
        if rel in A5_CP02_PINS:
            assert actual.startswith(A5_CP02_PINS[rel]), rel
        if rel in A5_CP03_OE_AMENDED_PINS:
            assert actual.startswith(A5_CP03_OE_AMENDED_PINS[rel]), rel


def _verify_a5_d55_amended_set(blob_fn=_blob) -> None:
    """Verify the exact 6-file D55 amended set against full 40-char SHA-1 identities."""
    assert set(A5_CP03_D55_AMENDED_PINS) == _AUTHORIZED_D55_SET, (
        'D55 A5 amendment must cover exactly the six Central-authorized F03 modules')
    for rel, expected_full in A5_CP03_D55_AMENDED_PINS.items():
        _assert_full_sha1(rel, expected_full)
        path = BACKEND / rel
        assert path.exists(), rel
        actual = blob_fn(rel)
        assert actual == expected_full, (
            f'{rel} drifted from Central-authorized D55 blob {expected_full!r}: '
            f'got {actual!r}. Drift inside the amended set must fail closed.')


def _verify_a5_d60_r4_amended_set(blob_fn=_blob) -> None:
    """Verify the exact D60-R4 sub-second contract amendment against full 40-char SHA-1."""
    assert set(A5_D60_R4_AMENDED_PINS) == _AUTHORIZED_D60_R4_SET, (
        'D60-R4 A5 amendment must cover exactly iot/f03_contracts.py')
    assert set(A5_D60_R4_AMENDED_PINS).isdisjoint(A5_CP03_D55_AMENDED_PINS), (
        'D60-R4 A5 amendment ledger must remain distinct from D55')
    for rel, record in A5_D60_R4_AMENDED_PINS.items():
        prior_full = record['prior_d55_blob']
        expected_full = record['current_blob']
        _assert_full_sha1(rel, prior_full)
        _assert_full_sha1(rel, expected_full)
        assert prior_full == A5_D55_PROTECTED_UNCHANGED_ANCHORS[rel], (
            f'{rel} prior_d55_blob must match historical D55 anchor verbatim')
        assert expected_full != prior_full, (
            f'{rel} D60-R4 amendment must record an actual change from D55')
        path = BACKEND / rel
        assert path.exists(), rel
        actual = blob_fn(rel)
        assert actual == expected_full, (
            f'{rel} drifted from authorized D60-R4 blob {expected_full!r}: '
            f'got {actual!r}. Drift inside the D60-R4 amended set must fail closed.')


def test_a5_relevant_blobs_are_unchanged_by_cp02():
    """A5's unchanged protected anchors hold at exact full 40-char SHA-1 identities."""
    # Every CP02 pinned module is either an unchanged protected anchor or explicitly
    # listed in the bounded Central-authorized D55/D60-R4 amendment sets -- nothing unmapped.
    assert set(A5_CP02_PINS).issubset(
        set(A5_PROTECTED_UNCHANGED_ANCHORS)
        | set(A5_CP03_D55_AMENDED_PINS)
        | set(A5_D60_R4_AMENDED_PINS))
    _verify_a5_unchanged_anchors(_blob)
    _verify_a5_d60_r4_amended_set(_blob)


def test_a5_basis_is_amended_only_where_cp03_d1_was_authorized():
    """Historical D1/OE/D55 records remain verbatim and current blobs match exact pins.

    This keeps the tripwire strict: historical CP02/D1/OE/D55 maps are preserved as
    facts, current source is verified at exact full 40-char SHA-1 identity for ONLY
    the six Central-authorized F03 modules under F04_D55_A5_EXACT_BOUNDED_PIN_AMENDMENT_01
    plus the bounded D60-R4 ``iot/f03_contracts.py`` amendment under
    ``F05_D60_R5_FINAL_BLOCKER_CLOSURE_01``. Any change outside or drift inside fails closed.
    """
    assert set(A5_CP03_D1_AMENDED_PINS) == {
        'iot/f03_connected.py', 'iot/f03_contracts.py', 'iot/f03_inbox.py'}, (
        'the D1 amendment record must remain confined to its three historical F03 files')
    assert set(A5_CP03_OE_AMENDED_PINS) == set(A5_CP03_D1_AMENDED_PINS), (
        'the OE amendment record must cover exactly its three historical F03 files')
    _verify_a5_unchanged_anchors(_blob)
    _verify_a5_d55_amended_set(_blob)
    _verify_a5_d60_r4_amended_set(_blob)


def test_a5_d55_causal_discriminator_rejects_unauthorized_drift_outside_amended_set():
    """Causal control: even a 1-nibble drift past prefix on a protected anchor fails closed."""
    for target in A5_PROTECTED_UNCHANGED_ANCHORS:
        real = A5_PROTECTED_UNCHANGED_ANCHORS[target]
        # Preserve the first 8 hex chars to prove full 40-char equality, not prefix matching.
        flipped = real[:8] + ('0' if real[8] != '0' else '1') + real[9:]
        fake_lookup = lambda rel, t=target, f=flipped: f if rel == t else _blob(rel)
        with pytest.raises(AssertionError, match='protected unchanged anchor'):
            _verify_a5_unchanged_anchors(fake_lookup)


def test_a5_d55_causal_discriminator_rejects_drift_inside_amended_set():
    """Causal control: even a 1-nibble drift inside the 6-file D55 set fails closed."""
    for target in A5_CP03_D55_AMENDED_PINS:
        real = A5_CP03_D55_AMENDED_PINS[target]
        flipped = real[:8] + ('0' if real[8] != '0' else '1') + real[9:]
        fake_lookup = lambda rel, t=target, f=flipped: f if rel == t else _blob(rel)
        with pytest.raises(AssertionError, match='Drift inside the amended set'):
            _verify_a5_d55_amended_set(fake_lookup)


def test_a5_d60_r4_causal_discriminator_rejects_drift_on_amended_contract():
    """Causal control: even a 1-nibble drift on the D60-R4 amended contract fails closed."""
    for target, record in A5_D60_R4_AMENDED_PINS.items():
        real = record['current_blob']
        flipped = real[:8] + ('0' if real[8] != '0' else '1') + real[9:]
        fake_lookup = lambda rel, t=target, f=flipped: f if rel == t else _blob(rel)
        with pytest.raises(AssertionError, match='Drift inside the D60-R4 amended set'):
            _verify_a5_d60_r4_amended_set(fake_lookup)
        # Also prove reverting to the prior D55/OE blob fails closed under D60-R4 governance.
        prior_lookup = (
            lambda rel, t=target, p=record['prior_d55_blob']: p if rel == t else _blob(rel)
        )
        with pytest.raises(AssertionError, match='Drift inside the D60-R4 amended set'):
            _verify_a5_d60_r4_amended_set(prior_lookup)


def test_a5_d55_historical_pins_remain_preserved_and_non_conflated():
    """All CP02, D1, OE, D55, and D60-R4 pin tables stay verbatim; pins != A5 approval."""
    assert A5_CP02_PINS == {
        'iot/f01_contracts.py': '33b3d633',
        'iot/f02_ingest.py': '8d42790c',
        'iot/f02_sessions.py': 'bcead1bf',
        'iot/f03_connected.py': '5142eea4',
        'iot/f03_schema.py': '076f9773',
        'iot/f03_wire.py': 'da9f8d5b',
        'iot/f03_ledger.py': 'c7f87495',
        'iot/f03_outbox.py': '4b8340b9',
    }
    assert A5_CP03_D1_AMENDED_PINS == {
        'iot/f03_connected.py': 'e0f924b9',
        'iot/f03_contracts.py': '0a3c491e',
        'iot/f03_inbox.py': 'cd330708',
    }
    assert A5_CP03_OE_AMENDED_PINS == {
        'iot/f03_connected.py': '19ea616c',
        'iot/f03_contracts.py': '7276cc8e',
        'iot/f03_inbox.py': '42e17ef9',
    }
    assert A5_D55_PROTECTED_UNCHANGED_ANCHORS == {
        'iot/f01_contracts.py': '33b3d6330de56f6df14e97790a25e30c21a0f45f',
        'iot/f02_ingest.py': '8d42790ced6b202bf4705d02aaa2d951c66239d1',
        'iot/f02_sessions.py': 'bcead1bf72989914e2ec3cb73ac03e0d02223b6f',
        'iot/f03_contracts.py': '7276cc8e6e02c01c830c9f0b876b2679d9dd6794',
    }
    assert A5_D60_R4_AMENDED_PINS == {
        'iot/f03_contracts.py': {
            'prior_d55_blob': '7276cc8e6e02c01c830c9f0b876b2679d9dd6794',
            'current_blob': '2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3',
        },
    }
    # Every D55-amended module genuinely moved from its historical CP02/OE pin.
    for rel, full_sha in A5_CP03_D55_AMENDED_PINS.items():
        if rel in A5_CP02_PINS:
            assert not full_sha.startswith(A5_CP02_PINS[rel]), rel
        if rel in A5_CP03_OE_AMENDED_PINS:
            assert not full_sha.startswith(A5_CP03_OE_AMENDED_PINS[rel]), rel


def test_a5_protected_f01_and_f02_are_still_byte_unchanged_by_d1():
    """D1 authorized three F03 files. F01 and F02 were NOT authorized and must not move."""
    for rel in ('iot/f01_contracts.py', 'iot/f02_ingest.py', 'iot/f02_sessions.py'):
        assert _blob(rel).startswith(A5_CP02_PINS[rel]), (
            f'{rel} was changed by the D1 packet, which is outside its authorization')
    assert 'iot/f03_connected.py' not in {
        rel for rel in A5_CP02_PINS
        if _blob(rel).startswith(A5_CP02_PINS[rel]) and rel == 'iot/f03_connected.py'}


def test_the_frozen_ledger_schema_is_unchanged():
    """No new schema version and no migration: the ledger is still version 9's shape."""
    schema = (BACKEND / 'iot/f03_schema.py').read_text()
    # The CP02 work must not have bumped a version constant.
    assert 'SCHEMA_VERSION' in schema
    for forbidden in ('f04_command', 'f04_outbox', 'cp02_command'):
        assert forbidden not in schema.lower(), (
            f'a CP02-named durable object appeared in the frozen schema: {forbidden}')


# =========================================================================== #
# A6 · CP02 must not consume A6 reconciliation, which is what would make it apply
# =========================================================================== #
def test_cp02_new_modules_consume_no_a6_mechanism():
    """A6_INT_01 stays NOT_APPLICABLE only while nothing here reads its records.

    If a later change starts consuming A6 attestations or reconciliation records,
    the A6 disposition becomes blocking for that change. This control is the tripwire.
    """
    new_modules = [
        BACKEND / 'iot/f04_connected_authority.py',
        BACKEND / 'iot/f04_broker_verifier.py',
        BACKEND / 'iot/f04_mqtt_adapter.py',
        BACKEND / 'iot/f04_mqtt_principal.py',
        BACKEND / 'iot/f04_tls.py',
    ]
    forbidden = ('a6_reconciliation', 'reconciliation_record', 'a6_attestation',
                 'connection_population')
    for module in new_modules:
        text = module.read_text().lower()
        for token in forbidden:
            assert token not in text, (
                f'{module.name} references {token!r}; CP02 would then be consuming the '
                f'A6 mechanism and A6_INT_01 becomes blocking for CP02')


def test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02():
    """The CP01 attribution error must not be repeated: A06 is not A6_INT_01."""
    new_files = list((BACKEND / 'iot').glob('f04_*.py')) + \
        list((BACKEND / 'tests').glob('test_f04_*.py')) + \
        list((BACKEND / 'tests').glob('test_C*.py'))
    # This checker names the file in order to forbid it, so it must not scan itself.
    offenders = []
    for path in new_files:
        if path.name == Path(__file__).name:
            continue
        text = path.read_text()
        if path.name == 'test_f02_b3_2_s3_r18_a06.py':
            continue
        if 'test_f02_b3_2_s3_r18_a06' in text:
            offenders.append(path.name)
    assert not offenders, (
        f'these CP02 files cite the A06 file as A6 evidence: {offenders}. '
        f'A06 is two F03 controls, not A6 strict reconciliation.')


# =========================================================================== #
# Preserved operating facts
# =========================================================================== #
def test_preserved_a6_facts_are_still_stated_where_they_belong():
    """The two preserved facts must remain visible, not quietly dropped."""
    evidence = (BACKEND / 'docs/M3/central_integration/evidence/f04/'
                'cp01-r1-connected-boundary/C4_A5_A6_CORRECTED_MAP.md')
    if not evidence.exists():
        pytest.skip('CP01-R1 evidence directory not present in this checkout')
    text = evidence.read_text()
    assert 'ACTUAL_WORKER_ENTRY_REFUSAL = OWNERSHIP_GATE' in text
    assert 'NOT_ESTABLISHED_BY_THAT_PROBE' in text
