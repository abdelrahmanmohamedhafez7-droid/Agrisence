"""Ephemeral TEST Ed25519 authorization/replay controls; no recovery grant."""
import copy
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from f04_d42_test_authorization import (TestAuthorizationRefused as Refused,
    canonical, create_test_token, verify_and_consume_test_token)


def fresh_test_keypair():
    private = subprocess.run(['openssl', 'genpkey', '-algorithm', 'ED25519'],
                             capture_output=True, check=True, timeout=10).stdout
    public = subprocess.run(['openssl', 'pkey', '-pubout'], input=private,
                            capture_output=True, check=True, timeout=10).stdout
    return private, public


def create_packet_and_key():
    packet = canonical({'format': 'f04-disposable-review-test/1',
        'assignment': {'identity': '123:456', 'environment': 'disposable-test'},
        'resume_authority': False, 'unresolved': ['owner_provenance', 'accounting']})
    private, public = fresh_test_keypair()
    token = create_test_token(private_key=private, public_key=public, packet_bytes=packet,
                              nonce=os.urandom(16).hex(), issued=100, expires=200)
    return packet, public, token


def test_valid_test_signature_one_use_across_restart(tmp_path):
    packet, public, token = create_packet_and_key(); db = tmp_path / 'test-replay.sqlite'
    kwargs = dict(token=token, public_key=public, packet_bytes=packet, replay_db=db, now=150)
    assert verify_and_consume_test_token(**kwargs) == {'test_verification_only': True, 'recovery_authority': False}
    with pytest.raises(Refused, match='already consumed'):
        verify_and_consume_test_token(**kwargs)


@pytest.mark.parametrize('mutation', ['wrong_key','wrong_packet','forged','expired','future','malformed','missing'])
def test_invalid_review_permission_is_refused_without_consuming_token(tmp_path, mutation):
    packet, public, token = create_packet_and_key(); db = tmp_path / 'test-replay.sqlite'
    kwargs = dict(token=copy.deepcopy(token), public_key=public, packet_bytes=packet, replay_db=db, now=150)
    if mutation == 'wrong_key': kwargs['public_key'] = fresh_test_keypair()[1]
    if mutation == 'wrong_packet': kwargs['packet_bytes'] = packet + b' '
    if mutation == 'forged': kwargs['token']['payload']['expires'] = 999
    if mutation == 'expired': kwargs['now'] = 200
    if mutation == 'future': kwargs['now'] = 99
    if mutation == 'malformed': kwargs['token']['signature_base64'] = 'not-valid!'
    if mutation == 'missing': kwargs['token'] = {}
    with pytest.raises(Refused): verify_and_consume_test_token(**kwargs)
    assert verify_and_consume_test_token(token=token, public_key=public, packet_bytes=packet,
                                         replay_db=db, now=150)['recovery_authority'] is False


def test_concurrent_test_token_consumption_has_one_winner(tmp_path):
    packet, public, token = create_packet_and_key(); db = tmp_path / 'test-replay.sqlite'
    barrier = Barrier(2)
    def run():
        barrier.wait()
        try:
            verify_and_consume_test_token(token=token, public_key=public, packet_bytes=packet,
                                          replay_db=db, now=150)
            return 'consumed'
        except Refused:
            return 'refused'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run(), range(2)))
    assert sorted(results) == ['consumed', 'refused']
