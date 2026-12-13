"""Fail-closed private progressive evidence records for cold recovery stages."""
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
_SCHEMA = 'p1-cold-progress-record-v1'
_ATTEMPT_SCHEMA = 'p1-cold-progress-attempt-v1'
_ATTEMPT_ID = re.compile(r'^C(?:0[1-9]|1[0-3])-[0-9]{10,24}-[0-9a-f]{16}$')
_SEQ_DIR = re.compile(r'^([0-9]{4})-([a-z0-9_]+)$')
_OP = re.compile(r'^[a-z0-9_]{1,64}$')
_HEX40 = re.compile(r'^[0-9a-f]{40}$')
_HEX64 = re.compile(r'^[0-9a-f]{64}$')


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json(obj: dict) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2) + '\n').encode('utf-8')


def _target(raw: bytes) -> dict:
    try:
        target = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Blocked('progress target mapping is not valid JSON') from exc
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
        raise Blocked('progress target mapping is incomplete or malformed')
    return target


def _safe_regular(path: Path) -> os.stat_result:
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise Blocked(f'progress record member is missing: {path.name}') from exc
    if (not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600):
        raise Blocked(f'progress record member has unsafe type/owner/link/mode: {path.name}')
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
            raise OSError('short write while persisting progress record')
        stream.flush()
        os.fsync(stream.fileno())


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _private_dir(path: Path, repo: Path, *, create: bool = False) -> None:
    if path.is_symlink():
        raise Blocked(f'progress directory is a symlink: {path.name}')
    if not path.exists():
        if not create:
            raise Blocked(f'progress directory is missing: {path.name}')
        path.mkdir(mode=0o700)
        _fsync_dir(path.parent)
    private(path, repo)


def _validate_seq_dir(seq_dir: Path, stage: str, attempt_id: str,
                      expected_seq: int, operation: str,
                      target_raw: bytes, target: dict, repo: Path) -> dict:
    if seq_dir.is_symlink() or not seq_dir.is_dir():
        raise Blocked('progress sequence entry is not a real directory')
    private(seq_dir, repo)
    actual_names = {p.name for p in seq_dir.iterdir()}
    expected_names = {'payload.json', 'record.json', 'target.json'}
    if actual_names != expected_names:
        raise Blocked(f'{stage}: incomplete or unexpected progress record members in {seq_dir.name}')

    payload_raw = _read_regular(seq_dir / 'payload.json')
    record_raw = _read_regular(seq_dir / 'record.json')
    archived_target = _read_regular(seq_dir / 'target.json')
    try:
        payload = json.loads(payload_raw)
        record = json.loads(record_raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Blocked(f'{stage}: malformed progress record JSON in {seq_dir.name}') from exc

    if (not isinstance(payload, dict)
            or not isinstance(record, dict)
            or archived_target != target_raw
            or record.get('schema') != _SCHEMA
            or record.get('stage') != stage
            or record.get('attempt_id') != attempt_id
            or record.get('seq') != expected_seq
            or record.get('operation') != operation
            or record.get('status') not in ('PASS', 'FAIL')
            or record.get('source_execution_subject') != target['entry']
            or record.get('source_contract') != target['contract']
            or record.get('target_bytes') != len(archived_target)
            or record.get('target_sha256') != _sha(archived_target)
            or record.get('target_mapping') != target
            or record.get('payload_bytes') != len(payload_raw)
            or record.get('payload_sha256') != _sha(payload_raw)):
        raise Blocked(f'{stage}: progress record integrity or target-binding mismatch in {seq_dir.name}')
    return {
        'seq': expected_seq,
        'operation': operation,
        'status': record['status'],
        'record_bytes': len(record_raw),
        'record_sha256': _sha(record_raw),
        'payload_bytes': len(payload_raw),
        'payload_sha256': _sha(payload_raw),
        'record': record,
        'payload': payload,
    }


def validate_attempt_dir(attempt_dir: Path, stage: str, target_raw: bytes,
                         target: dict, repo: Path) -> dict:
    """Validate one attempt directory and return ordered verified records."""
    if attempt_dir.is_symlink() or not attempt_dir.is_dir():
        raise Blocked('progress attempt entry is not a real directory')
    private(attempt_dir, repo)
    attempt_id = attempt_dir.name
    if not _ATTEMPT_ID.fullmatch(attempt_id) or not attempt_id.startswith(stage + '-'):
        raise Blocked(f'{stage}: invalid progress attempt identity: {attempt_id}')

    meta_raw = _read_regular(attempt_dir / 'attempt.json')
    archived_target = _read_regular(attempt_dir / 'target.json')
    try:
        meta = json.loads(meta_raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Blocked(f'{stage}: malformed attempt metadata in {attempt_id}') from exc
    if (not isinstance(meta, dict)
            or archived_target != target_raw
            or meta.get('schema') != _ATTEMPT_SCHEMA
            or meta.get('stage') != stage
            or meta.get('attempt_id') != attempt_id
            or meta.get('source_execution_subject') != target['entry']
            or meta.get('source_contract') != target['contract']
            or meta.get('target_bytes') != len(archived_target)
            or meta.get('target_sha256') != _sha(archived_target)
            or meta.get('target_mapping') != target):
        raise Blocked(f'{stage}: attempt metadata target-binding mismatch in {attempt_id}')

    seq_entries = []
    for entry in sorted(attempt_dir.iterdir()):
        if entry.name in ('attempt.json', 'target.json'):
            continue
        match = _SEQ_DIR.fullmatch(entry.name)
        if not match:
            raise Blocked(f'{stage}: unexpected progress entry {entry.name} in {attempt_id}')
        seq = int(match.group(1))
        op = match.group(2)
        seq_entries.append((seq, op, entry))

    seq_entries.sort(key=lambda item: item[0])
    records = []
    for expected_seq, (seq, op, entry) in enumerate(seq_entries, start=1):
        if seq != expected_seq:
            raise Blocked(f'{stage}: non-contiguous or duplicate progress sequence {seq} (expected {expected_seq}) in {attempt_id}')
        records.append(_validate_seq_dir(
            entry, stage, attempt_id, expected_seq, op, target_raw, target, repo))
    return {
        'stage': stage,
        'attempt_id': attempt_id,
        'attempt_meta': meta,
        'attempt_dir': str(attempt_dir),
        'records': records,
    }


def validate_progress_store(evidence: Path, target_raw: bytes, repo: Path) -> dict[str, list[dict]]:
    """Fail-closed validation of all existing progress records under evidence/progress."""
    private(evidence, repo)
    target = _target(target_raw)
    target_path = evidence / 'target.json'
    if target_path.is_symlink() or not target_path.is_file():
        raise Blocked('progress target.json is missing or unsafe')
    if _read_regular(target_path) != target_raw:
        raise Blocked('progress target mapping changed during validation')
    root = evidence / 'progress'
    if root.is_symlink():
        raise Blocked('progress root is a symlink')
    if not root.exists():
        return {}
    _private_dir(root, repo)
    by_stage: dict[str, list[dict]] = {}
    for stage_dir in sorted(root.iterdir()):
        stage = stage_dir.name
        if stage not in STAGES or stage_dir.is_symlink() or not stage_dir.is_dir():
            raise Blocked(f'unexpected progress stage entry: {stage}')
        private(stage_dir, repo)
        attempts = []
        for attempt_dir in sorted(stage_dir.iterdir()):
            attempts.append(validate_attempt_dir(
                attempt_dir, stage, target_raw, target, repo))
        by_stage[stage] = attempts
    return by_stage


def new_attempt_id(stage: str) -> str:
    if stage not in STAGES:
        raise Blocked(f'invalid stage for progress attempt: {stage}')
    return f'{stage}-{time.time_ns():020d}-{os.urandom(8).hex()}'


class ProgressWriter:
    """Append-only, fsynced per-attempt progress record writer."""

    def __init__(self, evidence: Path, stage: str, attempt_id: str,
                 target_raw: bytes, repo: Path) -> None:
        if stage not in STAGES:
            raise Blocked(f'unknown progress stage: {stage}')
        if not isinstance(attempt_id, str) or not _ATTEMPT_ID.fullmatch(attempt_id) or not attempt_id.startswith(stage + '-'):
            raise Blocked(f'invalid progress attempt_id: {attempt_id!r}')
        self.evidence = evidence
        self.stage = stage
        self.attempt_id = attempt_id
        self.target_raw = target_raw
        self.target = _target(target_raw)
        self.repo = repo
        validate_progress_store(evidence, target_raw, repo)

        root = evidence / 'progress'
        _private_dir(root, repo, create=True)
        stage_dir = root / stage
        _private_dir(stage_dir, repo, create=True)
        self.attempt_dir = stage_dir / attempt_id
        try:
            self.attempt_dir.mkdir(mode=0o700)
        except FileExistsError as exc:
            raise Blocked(f'{stage}: progress attempt collision for {attempt_id}') from exc
        _fsync_dir(stage_dir)

        meta = {
            'schema': _ATTEMPT_SCHEMA,
            'stage': stage,
            'attempt_id': attempt_id,
            'created_ns': time.time_ns(),
            'source_execution_subject': self.target['entry'],
            'source_contract': self.target['contract'],
            'target_bytes': len(target_raw),
            'target_sha256': _sha(target_raw),
            'target_mapping': self.target,
        }
        _write_new(self.attempt_dir / 'attempt.json', _canonical_json(meta))
        _write_new(self.attempt_dir / 'target.json', target_raw)
        _fsync_dir(self.attempt_dir)
        _fsync_dir(stage_dir)
        self._seq = 0
        self.records: list[dict] = []

    def append(self, operation: str, status: str, payload: dict) -> dict:
        if not isinstance(operation, str) or not _OP.fullmatch(operation):
            raise Blocked(f'invalid progress operation name: {operation!r}')
        if status not in ('PASS', 'FAIL'):
            raise Blocked(f'invalid progress status: {status!r}')
        if not isinstance(payload, dict):
            raise Blocked('progress payload must be a mapping')
        # Verify attempt metadata and latest record remain intact before appending.
        if _read_regular(self.attempt_dir / 'target.json') != self.target_raw:
            raise Blocked(f'{self.stage}: target binding changed in {self.attempt_id}')
        expected_entries = 2 + self._seq
        actual_entries = sum(1 for _ in self.attempt_dir.iterdir())
        if actual_entries != expected_entries:
            raise Blocked(f'{self.stage}: unexpected progress entry count drift in {self.attempt_id}')
        if self._seq > 0:
            prev = self.records[-1]
            prev_dir = self.attempt_dir / f"{self._seq:04d}-{prev['operation']}"
            _validate_seq_dir(
                prev_dir, self.stage, self.attempt_id, self._seq, prev['operation'],
                self.target_raw, self.target, self.repo)

        next_seq = self._seq + 1
        seq_dir = self.attempt_dir / f'{next_seq:04d}-{operation}'
        try:
            seq_dir.mkdir(mode=0o700)
        except FileExistsError as exc:
            raise Blocked(f'{self.stage}: duplicate progress sequence directory {seq_dir.name}') from exc
        _fsync_dir(self.attempt_dir)

        payload_raw = _canonical_json(payload)
        record = {
            'schema': _SCHEMA,
            'stage': self.stage,
            'attempt_id': self.attempt_id,
            'seq': next_seq,
            'operation': operation,
            'status': status,
            'created_ns': time.time_ns(),
            'source_execution_subject': self.target['entry'],
            'source_contract': self.target['contract'],
            'target_bytes': len(self.target_raw),
            'target_sha256': _sha(self.target_raw),
            'target_mapping': self.target,
            'payload_bytes': len(payload_raw),
            'payload_sha256': _sha(payload_raw),
        }
        record_raw = _canonical_json(record)
        _write_new(seq_dir / 'payload.json', payload_raw)
        _write_new(seq_dir / 'record.json', record_raw)
        _write_new(seq_dir / 'target.json', self.target_raw)
        _fsync_dir(seq_dir)
        _fsync_dir(self.attempt_dir)

        entry = _validate_seq_dir(
            seq_dir, self.stage, self.attempt_id, next_seq, operation,
            self.target_raw, self.target, self.repo)
        self._seq = next_seq
        self.records.append(entry)
        return entry
