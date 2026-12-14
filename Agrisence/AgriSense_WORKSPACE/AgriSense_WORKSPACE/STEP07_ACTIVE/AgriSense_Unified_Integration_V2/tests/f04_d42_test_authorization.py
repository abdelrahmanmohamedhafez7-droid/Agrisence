"""TEST-ONLY signed review authorization experiment; grants NO recovery authority.

Ed25519 keys are supplied by isolated tests and never written by this module.
The replay database is test-only and is NOT atomic with an F03 ownership record.
A successful verification means only that a disposable test packet was signed
by the supplied TEST public key and its token was consumed in this test store.
"""
import base64
import hashlib
import json
import os
import sqlite3
import subprocess


class TestAuthorizationRefused(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def _memfd(content):
    fd = os.memfd_create('f04-ephemeral-test-auth', flags=os.MFD_CLOEXEC)
    os.write(fd, content)
    os.lseek(fd, 0, os.SEEK_SET)
    return fd


def _openssl(*, key, message, signature=None):
    key_fd, data_fd = _memfd(key), _memfd(message)
    fds = [key_fd, data_fd]
    try:
        cmd = ['openssl', 'pkeyutl', '-rawin', '-inkey', f'/proc/self/fd/{key_fd}',
               '-in', f'/proc/self/fd/{data_fd}']
        if signature is None:
            cmd += ['-sign']
        else:
            sig_fd = _memfd(signature); fds.append(sig_fd)
            cmd += ['-verify', '-pubin', '-sigfile', f'/proc/self/fd/{sig_fd}']
        result = subprocess.run(cmd, pass_fds=tuple(fds), capture_output=True, timeout=10)
        if result.returncode: raise TestAuthorizationRefused('test signature refused')
        return result.stdout
    finally:
        for fd in fds: os.close(fd)


def create_test_token(*, private_key, public_key, packet_bytes, nonce, issued, expires):
    if not isinstance(nonce, str) or len(nonce) != 32 or any(c not in '0123456789abcdef' for c in nonce):
        raise TestAuthorizationRefused('invalid nonce')
    if type(issued) is not int or type(expires) is not int or expires <= issued:
        raise TestAuthorizationRefused('invalid interval')
    payload = {'domain': 'F04_DISPOSABLE_TEST_REVIEW_ONLY_V1', 'packet_sha256': hashlib.sha256(packet_bytes).hexdigest(),
               'test_reviewer_key_sha256': hashlib.sha256(public_key).hexdigest(),
               'nonce': nonce, 'issued': issued, 'expires': expires}
    sig = _openssl(key=private_key, message=canonical(payload))
    return {'payload': payload, 'signature_base64': base64.b64encode(sig).decode('ascii')}


def verify_and_consume_test_token(*, token, public_key, packet_bytes, replay_db, now):
    """Verify exact packet/key/interval and consume once; never reopen F03."""
    if type(token) is not dict or set(token) != {'payload', 'signature_base64'}:
        raise TestAuthorizationRefused('invalid token shape')
    payload = token['payload']
    names = {'domain','packet_sha256','test_reviewer_key_sha256','nonce','issued','expires'}
    if type(payload) is not dict or set(payload) != names:
        raise TestAuthorizationRefused('invalid payload shape')
    if payload['domain'] != 'F04_DISPOSABLE_TEST_REVIEW_ONLY_V1':
        raise TestAuthorizationRefused('wrong token domain')
    if payload['packet_sha256'] != hashlib.sha256(packet_bytes).hexdigest():
        raise TestAuthorizationRefused('packet mismatch')
    if payload['test_reviewer_key_sha256'] != hashlib.sha256(public_key).hexdigest():
        raise TestAuthorizationRefused('test key mismatch')
    nonce = payload['nonce']
    if not isinstance(nonce, str) or len(nonce) != 32 or any(c not in '0123456789abcdef' for c in nonce):
        raise TestAuthorizationRefused('invalid nonce')
    if any(type(payload[k]) is not int for k in ('issued','expires')) or type(now) is not int or not payload['issued'] <= now < payload['expires']:
        raise TestAuthorizationRefused('test token expired or not yet valid')
    try:
        sig = base64.b64decode(token['signature_base64'], validate=True)
    except Exception as exc:
        raise TestAuthorizationRefused('invalid test signature encoding') from exc
    _openssl(key=public_key, message=canonical(payload), signature=sig)
    # This atomicity covers only the isolated replay database. It is NOT a
    # transaction with the separate F03 DB, WAL, owner DB, or ownership record.
    conn = sqlite3.connect(replay_db, timeout=5, isolation_level=None)
    try:
        conn.execute('CREATE TABLE IF NOT EXISTS consumed_test_tokens (reviewer TEXT NOT NULL, nonce TEXT NOT NULL, packet TEXT NOT NULL, PRIMARY KEY (reviewer, nonce))')
        conn.execute('BEGIN IMMEDIATE')
        try:
            conn.execute('INSERT INTO consumed_test_tokens VALUES (?,?,?)',
                         (payload['test_reviewer_key_sha256'], nonce, payload['packet_sha256']))
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as exc:
            conn.execute('ROLLBACK')
            raise TestAuthorizationRefused('test token already consumed') from exc
    finally:
        conn.close()
    return {'test_verification_only': True, 'recovery_authority': False}
