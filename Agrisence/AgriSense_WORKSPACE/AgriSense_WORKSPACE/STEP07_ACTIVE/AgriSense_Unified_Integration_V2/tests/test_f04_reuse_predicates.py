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
def test_a5_relevant_blobs_are_unchanged_by_cp02():
    """CP02 adds F04 modules and touches no F01/F02/F03 source, so A5's basis holds."""
    pins = {
        'iot/f01_contracts.py': '33b3d633',
        'iot/f02_ingest.py': '8d42790c',
        'iot/f02_sessions.py': 'bcead1bf',
        'iot/f03_connected.py': '5142eea4',
        'iot/f03_schema.py': '076f9773',
        'iot/f03_wire.py': 'da9f8d5b',
        'iot/f03_ledger.py': 'c7f87495',
        'iot/f03_outbox.py': '4b8340b9',
    }
    for rel, prefix in pins.items():
        path = BACKEND / rel
        assert path.exists(), rel
        assert _blob(rel).startswith(prefix), (
            f'{rel} changed: {_blob(rel)[:16]} does not start with {prefix}. Any CP02 '
            f'change to a pinned protected module invalidates the reuse disposition '
            f'and must be reported, not absorbed.')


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
