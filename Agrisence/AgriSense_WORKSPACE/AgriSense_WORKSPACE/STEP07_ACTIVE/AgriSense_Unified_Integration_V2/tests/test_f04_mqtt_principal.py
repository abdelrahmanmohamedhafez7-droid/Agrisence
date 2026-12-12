"""F04 CP02 Stage D: principal handoff from the broker's own record.

Two layers are covered:

* the JOURNAL parser, which turns the broker's verbose log into connection and
  publish facts. This is exercised against REAL log text captured from the running
  Mosquitto in ``test_f04_mqtt_adapter.py`` -- the samples here are the same format.
* the ATTRIBUTION join, which decides which authenticated username a message came
  from. This is where a defect would become an identity defect, so every refusal is
  asserted and the "never manufactures a positive decision" property is explicit.
"""
from __future__ import annotations

import pytest

from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping, install
from iot.f04_principal import BROKER_ENVIRONMENT, derive_f02_principal
from iot.f04_mqtt_principal import BrokerJournal, JournalEvidenceSource
from iot.f04_transport import TransportRefused

ENV = BROKER_ENVIRONMENT

# Real lines produced by Mosquitto 2.0.23 with use_identity_as_username.
REAL_LOG = """\
1797035961: mosquitto version 2.0.23 starting
1797035961: Config loaded from /tmp/b/mosquitto.conf.
1797035961: mosquitto version 2.0.23 running
1797035966: New connection from 127.0.0.1:58207 on port 18884.
1797035966: New client connected from 127.0.0.1:58207 as dev-1 (p5, c1, k30, u'device-one').
1797035966: No will message specified.
1797035966: Sending CONNACK to dev-1 (0, 0)
1797035968: Received PUBLISH from dev-1 (d0, q1, r0, m1, 'agrisense/up/n', ... (17 bytes))
1797035968: Sending PUBACK to dev-1 (m1, rc16)
1797035969: Received DISCONNECT from dev-1
1797035969: Client dev-1 disconnected.
"""

ANON_LOG = """\
1797035990: New connection from 127.0.0.1:58300 on port 18884.
1797035990: New client connected from 127.0.0.1:58300 as anon-1 (p5, c0, k30, u(null)).
1797035990: Sending CONNACK to anon-1 (0, 0)
"""


class Msg:
    def __init__(self, topic, payload):
        self.topic = topic
        self.payload = payload


@pytest.fixture
def journal(tmp_path):
    path = tmp_path / 'broker.log'
    path.write_text(REAL_LOG)
    return BrokerJournal(path=str(path))


# =========================================================================== #
# Journal parsing
# =========================================================================== #
def test_journal_extracts_the_certificate_derived_username(journal):
    """The username IS the verified certificate subject under use_identity_as_username."""
    journal.refresh()
    assert journal.username_for('dev-1') == 'device-one'


def test_journal_attributes_a_publish_to_its_connection(journal):
    journal.refresh()
    publish = journal.last_publish(topic='agrisense/up/n', size=17)
    assert publish is not None
    assert publish.client_id == 'dev-1'
    assert publish.qos == 1
    assert journal.username_for(publish.client_id, at_seq=publish.seq) == 'device-one'


def test_journal_reports_no_username_for_an_unauthenticated_connection(tmp_path):
    """u(null) means the broker did not authenticate anybody. It is not a username."""
    path = tmp_path / 'anon.log'
    path.write_text(ANON_LOG)
    journal = BrokerJournal(path=str(path))
    journal.refresh()
    assert journal.username_for('anon-1') is None


def test_journal_is_idempotent_and_incremental(journal):
    """Re-reading does not duplicate facts; new lines are picked up."""
    journal.refresh()
    first = journal.last_publish()
    journal.refresh()
    assert journal.last_publish() == first
    with open(journal.path, 'a') as handle:
        handle.write("1797035975: Received PUBLISH from dev-1 "
                     "(d0, q1, r0, m2, 'agrisense/up/n', ... (99 bytes))\n")
    journal.refresh()
    newer = journal.last_publish()
    assert newer.size == 99 and newer.seq > first.seq


def test_journal_records_a_client_id_takeover_as_a_new_connection(journal):
    """A re-used client id by a different subject must not inherit the old identity."""
    journal.refresh()
    assert journal.username_for('dev-1') == 'device-one'
    with open(journal.path, 'a') as handle:
        handle.write("1797035999: New connection from 127.0.0.1:59999 on port 18884.\n"
                     "1797035999: New client connected from 127.0.0.1:59999 as dev-1 "
                     "(p5, c1, k30, u'device-two').\n")
    journal.refresh()
    # The latest connection under that client id is the new subject.
    assert journal.username_for('dev-1') == 'device-two'


# =========================================================================== #
# Attribution join
# =========================================================================== #
def test_attribution_uses_the_brokers_record(journal):
    source = JournalEvidenceSource(journal=journal, broker_instance='mosquitto-2.0.23')
    evidence, connection_id = source.publisher_decision(
        Msg('agrisense/up/n', b'x' * 17))
    assert evidence.broker_authenticated is True
    assert evidence.tls_peer_subject == 'device-one'
    assert evidence.mutual_tls is True
    assert connection_id.startswith('conn:dev-1:')


def test_an_unmatchable_message_is_not_attributed(journal):
    """No matching publish in the broker's record means NO positive decision."""
    source = JournalEvidenceSource(journal=journal, broker_instance='mosquitto-2.0.23')
    evidence, connection_id = source.publisher_decision(
        Msg('agrisense/up/n', b'wrong-size'))
    assert evidence.broker_authenticated is None
    assert connection_id == ''
    assert source.refusals[-1]['reason'] == 'no_matching_publish_in_broker_log'


def test_an_unauthenticated_publisher_is_not_attributed(tmp_path):
    """A publish from a connection the broker never authenticated gets no decision."""
    path = tmp_path / 'anon2.log'
    path.write_text(ANON_LOG + "1797035991: Received PUBLISH from anon-1 "
                    "(d0, q1, r0, m1, 'agrisense/up/n', ... (3 bytes))\n")
    journal = BrokerJournal(path=str(path))
    source = JournalEvidenceSource(journal=journal, broker_instance='mosquitto-2.0.23')
    evidence, connection_id = source.publisher_decision(
        Msg('agrisense/up/n', b'abc'))
    assert evidence.broker_authenticated is None
    assert connection_id == ''
    assert source.refusals[-1]['reason'] == 'publisher_connection_not_authenticated'


def test_attributed_evidence_derives_a_verified_principal(journal):
    """The whole handoff: broker record -> evidence -> verifier -> F02 principal."""
    source = JournalEvidenceSource(journal=journal, broker_instance='mosquitto-2.0.23')
    evidence, connection_id = source.publisher_decision(
        Msg('agrisense/up/n', b'x' * 17))
    from datetime import datetime, timezone

    class Clock:
        def __call__(self):
            return datetime(2026, 12, 6, 0, 0, 0, tzinfo=timezone.utc)

    verifier = BrokerVerifier(enrollments=[
        EnrollmentMapping(tls_subject='device-one', principal_ref='principal',
                          credential_version=1, environment=ENV,
                          node_id='n', device_id='d1')], clock=Clock())
    install(verifier)
    challenge = verifier.issue_challenge(connection_id=connection_id)
    identity = verifier.verify(evidence, nonce=challenge['nonce'],
                              presented_connection_id=connection_id)
    derived = derive_f02_principal(identity.context, environment=ENV)
    assert derived.principal.principal_ref == 'principal'
    assert derived.principal.credential_version == 1
    assert derived.principal.environment == ENV


def test_the_attribution_rule_is_recorded(journal):
    """Evidence states HOW it attributed, so a reader need not infer it."""
    source = JournalEvidenceSource(journal=journal, broker_instance='mosquitto-2.0.23')
    evidence = source.as_evidence()
    assert 'topic+size' in evidence['attribution_rule']
    assert evidence['broker_instance'] == 'mosquitto-2.0.23'


def test_an_evidence_source_requires_a_broker_identity(journal):
    """Evidence that does not say which broker produced it cannot be attributed."""
    with pytest.raises(TransportRefused):
        JournalEvidenceSource(journal=journal, broker_instance='')
