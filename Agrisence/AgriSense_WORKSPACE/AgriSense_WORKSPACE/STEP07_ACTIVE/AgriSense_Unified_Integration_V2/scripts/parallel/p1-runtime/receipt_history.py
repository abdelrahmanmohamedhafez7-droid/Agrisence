"""Fail-closed exact-byte history for cold-recovery stage records."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

from recover_runtime import Blocked, private

STAGES = tuple(f'C{i:02}' for i in range(1, 14))
ROLES = ('stage', 'attempt')
_SCHEMA = 'p1-cold-receipt-history-v1'
_HEX40 = re.compile(r'^[0-9a-f]{40}$')
_HEX64 = re.compile(r'^[0-9a-f]{64}$')
_VERSION = re.compile(r'^(stage|attempt)\.([0-9]{20})-([0-9a-f]{64})$')


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _target(raw: bytes) -> dict:
    try:
        target = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Blocked('receipt history target mapping is not valid JSON') from exc
    if (not isinstance(target, dict)
            or set(target) != {'runtime', 'broker', 'entry', 'contract'}
            or not isinstance(target.get('runtime'), str)
            or not target['runtime'].startswith('/')
            or not isinstance(target.get('broker'), str)
            or not target['broker'].startswith('/')
            or not isinstance(target.get('entry'), str)
            or not _HEX40.fullmatch(target['entry'])
            or not isinstance(target.get('contract'), str)
            or not _HEX64.fullmatch(target['contract'])):
        raise Blocked('receipt history target mapping is incomplete or malformed')
    return target


def _receipt(raw: bytes, stage: str, target: dict) -> dict:
    try:
        receipt = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Blocked(f'{stage}: refusing to archive a malformed receipt') from exc
    if (not isinstance(receipt, dict)
            or receipt.get('stage') != stage
            or receipt.get('contract') != target['contract']
            or receipt.get('status') not in ('RUNNING', 'PASS', 'FAIL')):
        raise Blocked(f'{stage}: receipt/source binding does not match target.json')
    return receipt


def _safe_regular(path: Path) -> os.stat_result:
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise Blocked(f'receipt history member is missing: {path.name}') from exc
    if (not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1):
        raise Blocked(f'receipt history member has unsafe type/owner/link count: {path.name}')
    return info


def _read_regular(path: Path) -> bytes:
    _safe_regular(path)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags)
    try:
        chunks = []
        while True:
            data = os.read(fd, 1024 * 1024)
            if not data:
                break
            chunks.append(data)
        return b''.join(chunks)
    finally:
        os.close(fd)


def _write_new(path: Path, raw: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        written = stream.write(raw)
        if written != len(raw):
            raise OSError('short write while publishing receipt history')
        stream.flush()
        os.fsync(stream.fileno())


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _private_directory(path: Path, repo: Path, *, create: bool = False) -> None:
    if path.is_symlink():
        raise Blocked(f'receipt history directory is a symlink: {path.name}')
    if not path.exists():
        if not create:
            raise Blocked(f'receipt history directory is missing: {path.name}')
        path.mkdir(mode=0o700)
        _fsync_dir(path.parent)
    private(path, repo)


def _validate_archive(version: Path, stage: str, target_raw: bytes,
                      target: dict, repo: Path) -> dict:
    if version.is_symlink() or not version.is_dir():
        raise Blocked('receipt history version is not a real directory')
    private(version, repo)
    match = _VERSION.fullmatch(version.name)
    if not match:
        raise Blocked('receipt history version name is invalid')
    role, created_text, name_sha = match.groups()
    actual_names = {p.name for p in version.iterdir()}
    expected_names = {'receipt.raw', 'target.json', 'record.json'}
    if actual_names != expected_names:
        raise Blocked('incomplete receipt history publication or unexpected members')

    receipt_raw = _read_regular(version / 'receipt.raw')
    archived_target = _read_regular(version / 'target.json')
    record_raw = _read_regular(version / 'record.json')
    try:
        record = json.loads(record_raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Blocked('receipt history record metadata is malformed') from exc
    if (archived_target != target_raw
            or _sha(archived_target) != record.get('target_sha256')
            or len(archived_target) != record.get('target_bytes')
            or record.get('target_mapping') != target
            or record.get('schema') != _SCHEMA
            or record.get('stage') != stage
            or record.get('role') != role
            or record.get('source_execution_subject') != target['entry']
            or record.get('source_relative_path') != f"{stage}{'.attempt' if role == 'attempt' else ''}.json"
            or record.get('source_contract') != target['contract']
            or record.get('created_ns') != int(created_text)
            or record.get('receipt_sha256') != _sha(receipt_raw)
            or record.get('receipt_bytes') != len(receipt_raw)
            or name_sha != _sha(receipt_raw)):
        raise Blocked('receipt history byte-integrity or target-binding validation failed')
    receipt = _receipt(receipt_raw, stage, target)
    if record.get('receipt_status') != receipt['status']:
        raise Blocked('receipt history status does not match its exact receipt bytes')
    return record


def validate_history(evidence: Path, target_raw: bytes, repo: Path) -> list[dict]:
    """Validate all previously published archives; incomplete writes block reuse."""
    private(evidence, repo)
    target = _target(target_raw)
    target_path = evidence / 'target.json'
    if target_path.is_symlink() or not target_path.is_file():
        raise Blocked('receipt history target.json is missing or unsafe')
    if _read_regular(target_path) != target_raw:
        raise Blocked('receipt history target mapping changed during validation')
    history = evidence / 'history'
    if history.is_symlink():
        raise Blocked('receipt history root is a symlink')
    if not history.exists():
        return []
    _private_directory(history, repo)
    result = []
    for stage_dir in sorted(history.iterdir()):
        stage = stage_dir.name
        if stage not in STAGES or stage_dir.is_symlink() or not stage_dir.is_dir():
            raise Blocked('unexpected receipt history entry')
        private(stage_dir, repo)
        for version in sorted(stage_dir.iterdir()):
            if version.name.startswith('.pending-'):
                raise Blocked(f'{stage}: interrupted receipt history publication; manual review required')
            record = _validate_archive(version, stage, target_raw, target, repo)
            result.append(record)
    return result


def _archive_one(evidence: Path, stage: str, role: str, source_rel: str,
                 receipt_raw: bytes, target_raw: bytes, target: dict,
                 repo: Path) -> dict:
    receipt = _receipt(receipt_raw, stage, target)
    history = evidence / 'history'
    _private_directory(history, repo, create=True)
    stage_dir = history / stage
    _private_directory(stage_dir, repo, create=True)

    created_ns = time.time_ns()
    receipt_sha = _sha(receipt_raw)
    final = stage_dir / f'{role}.{created_ns:020d}-{receipt_sha}'
    try:
        # mkdir is exclusive: an existing version can never be replaced.
        # An interrupted publication leaves an incomplete version directory,
        # which validate_history rejects before any stage receipt is replaced.
        final.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise Blocked('receipt history version collision; refusing to overwrite') from exc
    _fsync_dir(stage_dir)

    record = {
        'schema': _SCHEMA,
        'created_ns': created_ns,
        'stage': stage,
        'role': role,
        'source_relative_path': source_rel,
        'source_execution_subject': target['entry'],
        'source_contract': target['contract'],
        'receipt_status': receipt['status'],
        'receipt_bytes': len(receipt_raw),
        'receipt_sha256': receipt_sha,
        'target_bytes': len(target_raw),
        'target_sha256': _sha(target_raw),
        'target_mapping': target,
    }
    record_raw = (json.dumps(record, sort_keys=True, indent=2) + '\n').encode()
    _write_new(final / 'receipt.raw', receipt_raw)
    _write_new(final / 'target.json', target_raw)
    _write_new(final / 'record.json', record_raw)
    _fsync_dir(final)
    _fsync_dir(stage_dir)
    return _validate_archive(final, stage, target_raw, target, repo)


def preserve_stage_records(evidence: Path, stage: str,
                           target_raw: bytes, repo: Path) -> list[dict]:
    """Archive exact current stage/attempt bytes before their next replacement."""
    if stage not in STAGES:
        raise Blocked('unknown stage requested for receipt preservation')
    target = _target(target_raw)
    validate_history(evidence, target_raw, repo)
    archived = []
    for role, suffix in (('stage', '.json'), ('attempt', '.attempt.json')):
        relative = stage + suffix
        path = evidence / relative
        if path.is_symlink():
            raise Blocked(f'{relative}: refusing to archive a symlink')
        if not path.exists():
            continue
        raw = _read_regular(path)
        archived.append(_archive_one(evidence, stage, role, relative,
                                     raw, target_raw, target, repo))
    return archived
