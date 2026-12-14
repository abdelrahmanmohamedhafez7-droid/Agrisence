#!/usr/bin/env python3
"""Fail-closed durable evidence exporter for private P1 cold-recovery roots."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from cold_recovery import IDS, validate_c08_install_evidence, validate_c10_build_evidence  # noqa: E402
from progress_records import validate_progress_store  # noqa: E402
from receipt_history import validate_history  # noqa: E402
from recover_runtime import Blocked, DOC, ROOT, private  # noqa: E402

_HEX40 = re.compile(r'^[0-9a-f]{40}$')
_HEX64 = re.compile(r'^[0-9a-f]{64}$')
_STAGE_FILE = re.compile(r'^(C(?:0[1-9]|1[0-3]))(?:\.attempt)?\.json$')
_QUAL_DIR = re.compile(r'^qualification-[A-Za-z0-9._-]+$')

_DISALLOWED_EXTENSIONS = (
    '.db', '.sqlite', '.sqlite3', '.whl', '.tar', '.gz', '.tgz', '.bz2', '.xz',
    '.zip', '.so', '.a', '.o', '.pyc', '.pyo', '.pem', '.key', '.p12', '.pfx',
    '.crt', '.cer', '.der', '.bin', '.exe',
)
_BINARY_MAGICS = (
    b'\x7fELF',
    b'SQLite format 3\x00',
    b'PK\x03\x04',
    b'\x1f\x8b\x08',
    b'BZh',
    b'\xfd7zXZ\x00',
)
_SENSITIVE_PATTERNS = (
    ('authorization_header', re.compile(r'(?i)\bauthorization\s*:\s*(?:bearer|basic|token)\s+\S+')),
    ('bearer_token', re.compile(r'(?i)\bbearer\s+[A-Za-z0-9._\-=/+]{8,}')),
    ('token_url_userinfo', re.compile(r'(?i)\b[a-z][a-z0-9+.-]*://[^\s/@:]+:[^\s/@]+@')),
    ('token_url_query', re.compile(r'(?i)[?&](?:token|access_token|api_key|apikey|secret|auth)=[^\s&#"\']+')),
    ('github_classic_token', re.compile(r'\b' + 'gh' + r'[pousr]_[A-Za-z0-9_]{8,}\b')),
    ('github_fine_token', re.compile(r'\b' + 'github_' + 'pat_[A-Za-z0-9_]{8,}\b')),
    ('private_key_block', re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE ' + r'KEY-----')),
    ('auth_header_name', re.compile(r'(?i)\bx-auth-token\s*:')),
)

_OUTPUT_CLASS_COMPLETE_RETAINED = 'COMPLETE_RAW_OUTPUT_RETAINED'
_OUTPUT_CLASS_MEASURED_NOT_RETAINED = 'COMPLETE_RAW_OUTPUT_MEASURED_NOT_RETAINED'
_OUTPUT_CLASS_TRUNCATED = 'TRUNCATED_OUTPUT'
_OUTPUT_CLASS_DECODED = 'DECODED_OR_TRANSFORMED_OUTPUT'
_OUTPUT_CLASS_REDACTED = 'REDACTED_OUTPUT'


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(obj: dict) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2) + '\n').encode('utf-8')


def _fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _read_safe_regular(path: Path, root: Path, *, allow_empty: bool = False) -> bytes:
    if path.is_symlink():
        raise Blocked(f'refusing symlink in evidence root: {path.relative_to(root)}')
    resolved = path.resolve()
    if resolved != path or not resolved.is_relative_to(root):
        raise Blocked(f'path escape in evidence root: {path}')
    try:
        st = path.lstat()
    except FileNotFoundError as exc:
        raise Blocked(f'missing evidence file: {path.relative_to(root)}') from exc
    if not stat.S_ISREG(st.st_mode):
        raise Blocked(f'non-regular file in evidence root: {path.relative_to(root)}')
    if st.st_uid != os.getuid() or st.st_nlink != 1:
        raise Blocked(f'unsafe ownership or link count: {path.relative_to(root)}')
    if stat.S_IMODE(st.st_mode) & 0o177:
        raise Blocked(f'unsafe file mode ({oct(stat.S_IMODE(st.st_mode))}) in evidence root: {path.relative_to(root)}')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags)
    try:
        chunks = []
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        raw = b''.join(chunks)
    finally:
        os.close(fd)
    if not allow_empty and len(raw) == 0:
        raise Blocked(f'unexpected empty evidence file: {path.relative_to(root)}')
    return raw


def _screen_file_safety(rel: str, raw: bytes) -> str:
    lower = rel.lower()
    if any(lower.endswith(ext) for ext in _DISALLOWED_EXTENSIONS):
        raise Blocked(f'disallowed private/binary/key artifact in evidence root: {rel}')
    for magic in _BINARY_MAGICS:
        if raw.startswith(magic):
            raise Blocked(f'disallowed binary payload signature in evidence root: {rel}')
    if b'\x00' in raw:
        raise Blocked(f'unexpected NUL binary byte in text evidence file: {rel}')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise Blocked(f'non-UTF-8 content in evidence file: {rel}') from exc
    for label, pattern in _SENSITIVE_PATTERNS:
        if pattern.search(text):
            raise Blocked(f'sensitive material ({label}) detected in evidence file: {rel}')
    return text


def _screen_value_tree(value, context: str) -> None:
    if isinstance(value, str):
        for label, pattern in _SENSITIVE_PATTERNS:
            if pattern.search(value):
                raise Blocked(f'sensitive material ({label}) detected in {context}')
    elif isinstance(value, dict):
        for k, v in value.items():
            _screen_value_tree(str(k), context)
            _screen_value_tree(v, f'{context}.{k}')
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _screen_value_tree(item, f'{context}[{idx}]')


def classify_command_output_record(rec: dict, context: str) -> dict:
    """Validate and classify a command or pip install output record without mislabeling transformed data."""
    if not isinstance(rec, dict):
        raise Blocked(f'malformed command output record at {context}')

    if 'pip_output_bytes' in rec or 'pip_output_sha256' in rec:
        raw_bytes = rec.get('pip_output_bytes')
        raw_sha = rec.get('pip_output_sha256')
        cls_label = rec.get('pip_output_classification')
        truncated = bool(rec.get('pip_output_truncated', False))
        decoded = bool(rec.get('pip_output_decoded_with_replacement', False))
        redacted = bool(rec.get('pip_output_redacted', False))
        console_sub = rec.get('console_tail_substituted')
        if console_sub is True:
            raise Blocked(f'console tail substitution claimed as raw output at {context}')
        if raw_bytes is not None and (type(raw_bytes) is not int or raw_bytes < 0):
            raise Blocked(f'invalid pip_output_bytes at {context}')
        if raw_sha is not None and (not isinstance(raw_sha, str) or not _HEX64.fullmatch(raw_sha)):
            raise Blocked(f'invalid pip_output_sha256 at {context}')
        if cls_label == 'EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES' and (truncated or decoded or redacted):
            raise Blocked(f'transformed/truncated pip output mislabeled as complete raw at {context}')
        if redacted:
            out_class = _OUTPUT_CLASS_REDACTED
        elif decoded:
            out_class = _OUTPUT_CLASS_DECODED
        elif truncated:
            out_class = _OUTPUT_CLASS_TRUNCATED
        else:
            out_class = _OUTPUT_CLASS_MEASURED_NOT_RETAINED
        return {
            'context': context,
            'classification': out_class,
            'source_classification': cls_label,
            'raw_output_bytes': raw_bytes,
            'raw_output_sha256': raw_sha,
            'complete_raw_retained': False,
            'complete_raw_measured': raw_bytes is not None and raw_sha is not None,
            'truncated': truncated,
            'decoded_with_replacement': decoded,
            'redacted': redacted,
        }

    raw_bytes = rec.get('raw_output_bytes')
    raw_sha = rec.get('raw_output_sha256')
    cls_label = rec.get('classification')
    tail_truncated = bool(rec.get('tail_truncated', False) or rec.get('preview_truncated_8mib', False))
    decoded = bool(rec.get('decoded_with_replacement', False))
    redacted = bool(rec.get('redacted', False))
    tail = rec.get('tail')
    tail_bytes = rec.get('tail_bytes')
    if raw_bytes is not None and (type(raw_bytes) is not int or raw_bytes < 0):
        raise Blocked(f'invalid raw_output_bytes at {context}')
    if raw_sha is not None and (not isinstance(raw_sha, str) or not _HEX64.fullmatch(raw_sha)):
        raise Blocked(f'invalid raw_output_sha256 at {context}')
    if cls_label == 'EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES':
        if tail_truncated or decoded or redacted:
            raise Blocked(f'transformed/truncated output mislabeled as complete raw at {context}')
        if isinstance(tail, str) and raw_bytes is not None:
            encoded_tail = tail.encode('utf-8')
            if len(encoded_tail) != raw_bytes or (raw_sha is not None and _sha(encoded_tail) != raw_sha):
                raise Blocked(f'mislabeled complete raw output digest mismatch at {context}')
        out_class = _OUTPUT_CLASS_COMPLETE_RETAINED
        retained = True
    else:
        retained = False
        if redacted:
            out_class = _OUTPUT_CLASS_REDACTED
        elif decoded:
            out_class = _OUTPUT_CLASS_DECODED
        elif tail_truncated:
            out_class = _OUTPUT_CLASS_TRUNCATED
        elif raw_bytes is not None and raw_sha is not None:
            out_class = _OUTPUT_CLASS_MEASURED_NOT_RETAINED
        else:
            raise Blocked(f'unclassified command output record at {context}')
    return {
        'context': context,
        'classification': out_class,
        'source_classification': cls_label,
        'raw_output_bytes': raw_bytes,
        'raw_output_sha256': raw_sha,
        'tail_bytes': tail_bytes,
        'complete_raw_retained': retained,
        'complete_raw_measured': raw_bytes is not None and raw_sha is not None,
        'truncated': tail_truncated,
        'decoded_with_replacement': decoded,
        'redacted': redacted,
    }


def _mkdir_exclusive(path: Path) -> None:
    if path.is_symlink():
        raise Blocked(f'export path is a symlink: {path}')
    os.mkdir(path, 0o700)
    _fsync_dir(path.parent)


def _mkdir_private(path: Path) -> None:
    if path.is_symlink():
        raise Blocked(f'export path is a symlink: {path}')
    if not path.exists():
        os.mkdir(path, 0o700)
        _fsync_dir(path.parent)


def _write_new_bytes(path: Path, raw: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        written = stream.write(raw)
        if written != len(raw):
            raise OSError(f'short write exporting {path.name}')
        stream.flush()
        os.fsync(stream.fileno())


def _expected_contract() -> str:
    lock_bytes = (DOC / 'RECOVERY_INPUT_LOCK.json').read_bytes()
    req_bytes = (DOC / 'RECOVERY_WHEELS.requirements.txt').read_bytes()
    return hashlib.sha256(lock_bytes + req_bytes).hexdigest()


def _source_repo_commit_tree(repo: Path) -> tuple[str | None, str | None]:
    try:
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
        tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=repo, text=True).strip()
        return head, tree
    except Exception:
        return None, None


def _collect_validated_source(evidence_root: Path, expected_entry: str | None,
                              repo: Path) -> dict:
    if not evidence_root.is_absolute() or evidence_root.resolve() != evidence_root:
        raise Blocked('evidence root must be a real absolute path')
    private(evidence_root, repo)

    target_raw = _read_safe_regular(evidence_root / 'target.json', evidence_root)
    target_text = _screen_file_safety('target.json', target_raw)
    try:
        target = json.loads(target_text)
    except json.JSONDecodeError as exc:
        raise Blocked('target.json is invalid JSON') from exc
    if (not isinstance(target, dict)
            or set(target) != {'runtime', 'broker', 'entry', 'contract'}
            or not isinstance(target.get('runtime'), str) or not target['runtime'].startswith('/')
            or not isinstance(target.get('broker'), str) or not target['broker'].startswith('/')
            or not isinstance(target.get('entry'), str) or not _HEX40.fullmatch(target['entry'])
            or not isinstance(target.get('contract'), str) or not _HEX64.fullmatch(target['contract'])):
        raise Blocked('target.json schema is invalid')

    expected_contract = _expected_contract()
    if target['contract'] != expected_contract:
        raise Blocked('target.json contract digest disagrees with locked repository inputs')
    if expected_entry is not None and target['entry'] != expected_entry:
        raise Blocked(f"target.json entry {target['entry']} disagrees with expected entry {expected_entry}")

    # Validate existing history and progressive stores fail-closed first
    history_records = validate_history(evidence_root, target_raw, repo)
    progress_by_stage = validate_progress_store(evidence_root, target_raw, repo)

    stage_receipts: dict[str, dict] = {}
    attempt_receipts: dict[str, dict] = {}
    raw_files: dict[str, bytes] = {'target.json': target_raw}
    qual_files: list[str] = []
    output_classifications: list[dict] = []

    for child in sorted(evidence_root.iterdir()):
        rel = child.name
        if rel == 'target.json':
            continue
        if rel == 'lock':
            if child.is_symlink() or not child.is_file():
                raise Blocked('unsafe lock file in evidence root')
            _read_safe_regular(child, evidence_root, allow_empty=True)
            continue
        if rel in ('history', 'progress'):
            for item in sorted(child.rglob('*')):
                item_rel = str(item.relative_to(evidence_root))
                if item.is_symlink():
                    raise Blocked(f'symlink in evidence store: {item_rel}')
                if item.is_dir():
                    private(item, repo)
                    continue
                raw = _read_safe_regular(item, evidence_root)
                _screen_file_safety(item_rel, raw)
                raw_files[item_rel] = raw
            continue
        if _QUAL_DIR.fullmatch(rel):
            if child.is_symlink() or not child.is_dir():
                raise Blocked(f'unsafe qualification directory: {rel}')
            private(child, repo)
            for qitem in sorted(child.rglob('*')):
                qrel = str(qitem.relative_to(evidence_root))
                if qitem.is_symlink():
                    raise Blocked(f'symlink in qualification dir: {qrel}')
                if qitem.is_dir():
                    private(qitem, repo)
                    continue
                qraw = _read_safe_regular(qitem, evidence_root)
                _screen_file_safety(qrel, qraw)
                raw_files[qrel] = qraw
                qual_files.append(qrel)
            continue
        m = _STAGE_FILE.fullmatch(rel)
        if not m:
            raise Blocked(f'unexpected file or directory in evidence root: {rel}')
        stage = m.group(1)
        raw = _read_safe_regular(child, evidence_root)
        text = _screen_file_safety(rel, raw)
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as exc:
            raise Blocked(f'malformed stage receipt JSON: {rel}') from exc
        _screen_value_tree(doc, rel)
        if (not isinstance(doc, dict)
                or doc.get('stage') != stage
                or doc.get('contract') != target['contract']
                or doc.get('status') not in ('RUNNING', 'PASS', 'FAIL')):
            raise Blocked(f'stage receipt binding mismatch in {rel}')
        for idx, cmd_rec in enumerate(doc.get('commands') or []):
            output_classifications.append(
                classify_command_output_record(cmd_rec, f'{rel}:commands[{idx}]'))
        raw_files[rel] = raw
        if rel.endswith('.attempt.json'):
            attempt_receipts[stage] = doc
        else:
            stage_receipts[stage] = doc

    if not stage_receipts and not attempt_receipts:
        raise Blocked('missing required evidence: no stage or attempt receipts found')

    # Screen all progress payloads and command outputs
    for stage, attempts in progress_by_stage.items():
        for att in attempts:
            for rec in att['records']:
                _screen_value_tree(rec['payload'], f"progress/{stage}/{att['attempt_id']}/{rec['seq']}")
                icr = rec['payload'].get('install_command_result')
                if isinstance(icr, dict):
                    output_classifications.append(
                        classify_command_output_record(
                            icr, f"progress/{stage}/{att['attempt_id']}/{rec['seq']}.install_command_result"))

    # Require matching attempt receipts for PASS stage receipts and progressive validation for C08/C10
    for stage, sdoc in stage_receipts.items():
        if sdoc['status'] == 'PASS':
            adoc = attempt_receipts.get(stage)
            if not adoc or adoc.get('status') != 'PASS':
                raise Blocked(f'{stage}: PASS stage receipt lacks matching PASS attempt receipt')

    c08_summary = None
    if 'C08' in stage_receipts and stage_receipts['C08']['status'] == 'PASS':
        ev = stage_receipts['C08'].get('data', {}).get('install_evidence')
        if not isinstance(ev, dict) or not ev.get('original_attempt_id'):
            raise Blocked('C08: PASS receipt lacks original install_evidence binding')
        from cold_recovery import locked_scientific_candidates
        lock_doc = json.loads((DOC / 'RECOVERY_INPUT_LOCK.json').read_bytes())
        cands = locked_scientific_candidates(lock_doc, DOC / 'RECOVERY_WHEELS.requirements.txt')
        c08_summary = validate_c08_install_evidence(
            evidence_root, ev['original_attempt_id'], cands,
            ev.get('venv_identity'), target_raw, repo, expected_evidence=ev)

    c10_summary = None
    if 'C10' in stage_receipts and stage_receipts['C10']['status'] == 'PASS':
        ev = stage_receipts['C10'].get('data', {}).get('build_evidence')
        if not isinstance(ev, dict) or not ev.get('original_attempt_id'):
            raise Blocked('C10: PASS receipt lacks original build_evidence binding')
        lock_doc = json.loads((DOC / 'RECOVERY_INPUT_LOCK.json').read_bytes())
        c10_summary = validate_c10_build_evidence(
            evidence_root, ev['original_attempt_id'], lock_doc['broker'],
            ev.get('live_identity'), target_raw, repo, expected_evidence=ev)

    return {
        'target_raw': target_raw,
        'target': target,
        'raw_files': raw_files,
        'stage_receipts': stage_receipts,
        'attempt_receipts': attempt_receipts,
        'history_records': history_records,
        'progress_by_stage': progress_by_stage,
        'qual_files': qual_files,
        'output_classifications': output_classifications,
        'c08_summary': c08_summary,
        'c10_summary': c10_summary,
    }


def _verify_exported_bytes(dest_dir: Path, expected_exports: dict[str, bytes],
                           manifest_doc: dict) -> dict:
    verified_files = []
    actual_rel_paths = set()
    for path in sorted(dest_dir.rglob('*')):
        if path.is_symlink():
            raise Blocked(f'unexpected symlink in export directory: {path}')
        if path.is_dir():
            st = path.lstat()
            if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700:
                raise Blocked(f'unsafe exported directory mode: {path}')
            continue
        rel = str(path.relative_to(dest_dir))
        if rel in ('export-manifest.json', 'export-verification.json'):
            continue
        actual_rel_paths.add(rel)
        raw = _read_safe_regular(path, dest_dir)
        if rel not in expected_exports:
            raise Blocked(f'unexpected extra file in export directory: {rel}')
        if raw != expected_exports[rel]:
            raise Blocked(f'exported byte mismatch on independent readback: {rel}')
        verified_files.append({
            'path': rel,
            'bytes': len(raw),
            'sha256': _sha(raw),
        })
    if actual_rel_paths != set(expected_exports):
        raise Blocked('exported file set disagrees with expected file set')
    manifest_entries = {e['path']: e for e in manifest_doc['files']}
    if set(manifest_entries) != actual_rel_paths:
        raise Blocked('export-manifest.json coverage mismatch')
    for row in verified_files:
        me = manifest_entries[row['path']]
        if me['bytes'] != row['bytes'] or me['sha256'] != row['sha256']:
            raise Blocked(f"export-manifest.json digest mismatch for {row['path']}")
    return {
        'status': 'PASS',
        'verified_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'verified_file_count': len(verified_files),
        'exact_byte_identity_verified': True,
        'manifest_coverage_exact': True,
    }


def export_cold_evidence(evidence_root: Path, dest_dir: Path, *,
                         expected_entry: str | None = None,
                         repo: Path | None = None,
                         run_id: str | None = None,
                         batch_id: str | None = None,
                         allow_synthetic: bool = False) -> dict:
    repo = repo or next(p for p in ROOT.parents if (p / '.git').exists())
    if not dest_dir.is_absolute():
        raise Blocked('export destination must be an absolute path')
    if dest_dir.is_symlink() or dest_dir.exists():
        raise Blocked(f'export destination already exists or is unsafe; refusing to overwrite: {dest_dir}')
    if not dest_dir.parent.is_dir():
        raise Blocked(f'export destination parent directory does not exist: {dest_dir.parent}')

    collected = _collect_validated_source(evidence_root, expected_entry, repo)
    target = collected['target']
    target_raw = collected['target_raw']
    stage_receipts = collected['stage_receipts']
    attempt_receipts = collected['attempt_receipts']
    raw_files = collected['raw_files']

    passed_stages = [s for s in IDS if stage_receipts.get(s, {}).get('status') == 'PASS']
    failed_attempts = [s for s in IDS if attempt_receipts.get(s, {}).get('status') == 'FAIL']
    running_attempts = [s for s in IDS if attempt_receipts.get(s, {}).get('status') == 'RUNNING']

    first_failure = None
    for s in IDS:
        adoc = attempt_receipts.get(s)
        if adoc and adoc.get('status') == 'FAIL':
            first_failure = {
                'stage': s,
                'attempt_id': adoc.get('attempt_id'),
                'first_failure': adoc.get('first_failure'),
            }
            break

    c13_doc = stage_receipts.get('C13')
    c13_qualified = bool(
        c13_doc
        and c13_doc.get('status') == 'PASS'
        and c13_doc.get('data', {}).get('disposition') == 'COLD_RUNTIME_QUALIFIED'
        and len(passed_stages) == len(IDS)
        and not failed_attempts
        and not running_attempts
    )

    if failed_attempts or running_attempts:
        campaign_disposition = 'FAILED_STAGE_CHECKPOINT' if failed_attempts else 'INTERRUPTED_STAGE_CHECKPOINT'
        full_qualified = False
    elif c13_qualified and not allow_synthetic:
        campaign_disposition = 'FULL_COLD_RUNTIME_QUALIFIED'
        full_qualified = True
    elif c13_qualified and allow_synthetic:
        campaign_disposition = 'SYNTHETIC_FULL_PIPELINE_SIMULATION'
        full_qualified = False
    else:
        campaign_disposition = 'PARTIAL_CHECKPOINT'
        full_qualified = False

    commit_head, tree_sha = _source_repo_commit_tree(repo)
    effective_run_id = run_id or f"r7-export-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{os.urandom(4).hex()}"

    # Qualification summary (C09-C13)
    qualification = {}
    if 'C09' in stage_receipts:
        qualification['C09'] = {
            'status': stage_receipts['C09']['status'],
            'data': stage_receipts['C09'].get('data'),
        }
    if 'C11' in stage_receipts:
        c11d = dict(stage_receipts['C11'].get('data', {}))
        qualification['C11'] = {'status': stage_receipts['C11']['status'], 'data': c11d}
    if 'C12' in stage_receipts:
        qualification['C12'] = {
            'status': stage_receipts['C12']['status'],
            'data': stage_receipts['C12'].get('data'),
        }
    if 'C13' in stage_receipts:
        qualification['C13'] = {
            'status': stage_receipts['C13']['status'],
            'data': stage_receipts['C13'].get('data'),
        }

    # Build export byte map (dest_rel -> bytes, plus source_rel mapping)
    export_bytes: dict[str, bytes] = {}
    source_mapping: dict[str, str] = {}

    export_bytes['target.json'] = target_raw
    source_mapping['target.json'] = 'target.json'

    for rel, raw in sorted(raw_files.items()):
        if rel == 'target.json':
            continue
        if _STAGE_FILE.fullmatch(rel):
            dest_rel = f'stages/{rel}'
        elif rel.startswith('history/') or rel.startswith('progress/'):
            dest_rel = rel
        elif rel.startswith('qualification-'):
            dest_rel = f'qualification/{rel}'
        else:
            raise Blocked(f'unmapped source evidence file: {rel}')
        export_bytes[dest_rel] = raw
        source_mapping[dest_rel] = rel

    summary = {
        'schema': 'p1-cold-durable-export-v1',
        'exported_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'run_id': effective_run_id,
        'batch_id': batch_id,
        'evidence_origin': 'SYNTHETIC_FIXTURE' if allow_synthetic else 'ACTUAL_RUNTIME_EVIDENCE',
        'campaign_disposition': campaign_disposition,
        'full_qualification_claimed': full_qualified,
        'campaign_identity': {
            'immutable_execution_commit': target['entry'],
            'exporter_repo_head': commit_head,
            'exporter_repo_tree': tree_sha,
            'input_contract_sha256': target['contract'],
            'target_bytes': len(target_raw),
            'target_sha256': _sha(target_raw),
            'target_mapping': target,
        },
        'stage_summary': {
            'present_stage_receipts': sorted(stage_receipts),
            'present_attempt_journals': sorted(attempt_receipts),
            'passed_stages': passed_stages,
            'failed_stages': failed_attempts,
            'running_stages': running_attempts,
            'first_failure': first_failure,
        },
        'history_summary': {
            'validated_archive_count': len(collected['history_records']),
            'records': collected['history_records'],
        },
        'progressive_summary': {
            'stages': {
                s: [
                    {
                        'attempt_id': a['attempt_id'],
                        'record_count': len(a['records']),
                        'last_operation': a['records'][-1]['operation'] if a['records'] else None,
                        'last_status': a['records'][-1]['status'] if a['records'] else None,
                    }
                    for a in attempts
                ]
                for s, attempts in collected['progress_by_stage'].items()
            },
            'c08_verified_install': collected['c08_summary'],
            'c10_verified_build': collected['c10_summary'],
        },
        'qualification_evidence': qualification,
        'command_output_classifications': collected['output_classifications'],
    }
    _screen_value_tree(summary, 'campaign-summary.json')
    export_bytes['campaign-summary.json'] = _canonical_json_bytes(summary)
    source_mapping['campaign-summary.json'] = '<generated:campaign-summary.json>'

    # Exclusive atomic directory creation and file writing
    _mkdir_exclusive(dest_dir)
    created_dirs = {dest_dir}
    for dest_rel, raw in sorted(export_bytes.items()):
        out_path = dest_dir / dest_rel
        # Ensure all parent directories are created owner-private 0700
        parents_to_create = []
        curr = out_path.parent
        while curr != dest_dir:
            parents_to_create.append(curr)
            curr = curr.parent
        for d in reversed(parents_to_create):
            _mkdir_private(d)
            created_dirs.add(d)
        _write_new_bytes(out_path, raw)

    manifest_files = [
        {
            'path': dest_rel,
            'bytes': len(raw),
            'sha256': _sha(raw),
            'source_relative_path': source_mapping[dest_rel],
        }
        for dest_rel, raw in sorted(export_bytes.items())
    ]
    manifest_doc = {
        'schema': 'p1-cold-export-manifest-v1',
        'run_id': effective_run_id,
        'evidence_origin': summary['evidence_origin'],
        'campaign_disposition': campaign_disposition,
        'full_qualification_claimed': full_qualified,
        'file_count': len(manifest_files),
        'files': manifest_files,
    }
    _write_new_bytes(dest_dir / 'export-manifest.json', _canonical_json_bytes(manifest_doc))
    for d in sorted(created_dirs, key=lambda p: len(p.parts), reverse=True):
        _fsync_dir(d)

    verification = _verify_exported_bytes(dest_dir, export_bytes, manifest_doc)
    _write_new_bytes(dest_dir / 'export-verification.json', _canonical_json_bytes(verification))
    _fsync_dir(dest_dir)

    return {
        'status': 'EXPORTED',
        'dest_dir': str(dest_dir),
        'run_id': effective_run_id,
        'evidence_origin': summary['evidence_origin'],
        'campaign_disposition': campaign_disposition,
        'full_qualification_claimed': full_qualified,
        'exported_file_count': len(manifest_files),
        'manifest_sha256': _sha(_canonical_json_bytes(manifest_doc)),
        'verification': verification,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Export validated cold-recovery evidence safely.')
    ap.add_argument('--evidence', type=Path, required=True)
    ap.add_argument('--dest', type=Path, required=True)
    ap.add_argument('--entry', default=None)
    ap.add_argument('--run-id', default=None)
    ap.add_argument('--batch-id', default=None)
    ap.add_argument('--allow-synthetic', action='store_true')
    args = ap.parse_args(argv)
    try:
        res = export_cold_evidence(
            args.evidence,
            args.dest,
            expected_entry=args.entry,
            run_id=args.run_id,
            batch_id=args.batch_id,
            allow_synthetic=args.allow_synthetic,
        )
    except Blocked as exc:
        print(json.dumps({'status': 'BLOCKED', 'error': str(exc)}, indent=2))
        return 20
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
