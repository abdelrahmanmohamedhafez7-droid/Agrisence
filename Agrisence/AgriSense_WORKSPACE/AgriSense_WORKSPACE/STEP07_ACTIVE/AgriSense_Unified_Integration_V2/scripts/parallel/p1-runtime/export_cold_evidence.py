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

from cold_recovery import BASE, IDS, validate_c08_install_evidence, validate_c10_build_evidence  # noqa: E402
from model_smoke import NODES as MODEL_SMOKE_NODES  # noqa: E402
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


def _commit_tree_for_sha(repo: Path, sha_str: str) -> str | None:
    try:
        obj_type = subprocess.check_output(['git', 'cat-file', '-t', sha_str], cwd=repo, text=True).strip()
        if obj_type != 'commit':
            return None
        tree = subprocess.check_output(['git', 'rev-parse', f'{sha_str}^{{tree}}'], cwd=repo, text=True).strip()
        return tree if _HEX40.fullmatch(tree) else None
    except Exception:
        return None


def _verify_pinned_execution_checkout(exec_repo: Path, entry_sha: str, pub_repo: Path) -> dict:
    if not exec_repo.is_absolute() or exec_repo.resolve() != exec_repo or not exec_repo.is_dir():
        raise Blocked(f'pinned execution checkout is missing or unsafe: {exec_repo}')
    obj = subprocess.run(['git', '-C', str(exec_repo), 'cat-file', '-t', entry_sha],
                         capture_output=True, text=True)
    if obj.returncode != 0 or obj.stdout.strip() != 'commit':
        raise Blocked(f'target entry {entry_sha} is not a Git commit object in {exec_repo}')
    head_res = subprocess.run(['git', '-C', str(exec_repo), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True)
    if head_res.returncode != 0 or head_res.stdout.strip() != entry_sha:
        raise Blocked(f'execution checkout HEAD disagrees with expected immutable entry {entry_sha}')
    entry_tree_res = subprocess.run(['git', '-C', str(exec_repo), 'rev-parse', f'{entry_sha}^{{tree}}'],
                                    capture_output=True, text=True)
    head_tree_res = subprocess.run(['git', '-C', str(exec_repo), 'rev-parse', 'HEAD^{tree}'],
                                   capture_output=True, text=True)
    if (entry_tree_res.returncode != 0 or head_tree_res.returncode != 0
            or not _HEX40.fullmatch(entry_tree_res.stdout.strip())
            or entry_tree_res.stdout.strip() != head_tree_res.stdout.strip()):
        raise Blocked(f'execution checkout tree mismatch for {entry_sha}')
    exec_tree = entry_tree_res.stdout.strip()
    status_res = subprocess.run(['git', '-C', str(exec_repo), 'status', '--porcelain', '--untracked-files=all'],
                                capture_output=True, text=True)
    if status_res.returncode != 0 or status_res.stdout.strip():
        raise Blocked(f'execution checkout is not clean: {exec_repo}')
    anc_res = subprocess.run(['git', '-C', str(exec_repo), 'merge-base', '--is-ancestor', BASE, entry_sha],
                             capture_output=True, text=True)
    if anc_res.returncode != 0:
        raise Blocked(f'execution checkout entry {entry_sha} does not descend from C01 base {BASE}')

    # If publication workspace also holds entry_sha, its tree must agree.
    pub_entry_tree = _commit_tree_for_sha(pub_repo, entry_sha)
    if pub_entry_tree is not None and pub_entry_tree != exec_tree:
        raise Blocked(f'publication repo tree for {entry_sha} disagrees with execution checkout tree')

    return {
        'immutable_execution_commit': entry_sha,
        'immutable_execution_tree': exec_tree,
        'execution_checkout_verified': True,
    }


def _validate_prior_pass_history(stage: str, sdoc: dict, sdoc_raw: bytes,
                                 history_records: list[dict],
                                 evidence_root: Path) -> dict:
    stage_sha = _sha(sdoc_raw)
    stage_matches = [
        r for r in history_records
        if r.get('stage') == stage and r.get('role') == 'stage'
        and r.get('receipt_status') == 'PASS'
        and r.get('receipt_sha256') == stage_sha
    ]
    if not stage_matches:
        raise Blocked(f'{stage}: prior PASS stage receipt lacks exact archived history record')

    attempt_matches = []
    for r in history_records:
        if r.get('stage') != stage or r.get('role') != 'attempt' or r.get('receipt_status') != 'PASS':
            continue
        ver_dir = evidence_root / 'history' / stage / f"attempt.{r['created_ns']:020d}-{r['receipt_sha256']}"
        raw_attempt = _read_safe_regular(ver_dir / 'receipt.raw', evidence_root)
        try:
            archived_att = json.loads(raw_attempt.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise Blocked(f'{stage}: archived PASS attempt receipt is malformed') from exc
        if (isinstance(archived_att, dict)
                and archived_att.get('attempt_id') == sdoc.get('attempt_id')
                and archived_att.get('stage') == stage
                and archived_att.get('contract') == sdoc.get('contract')
                and archived_att.get('status') == 'PASS'
                and archived_att.get('data') == sdoc.get('data')):
            attempt_matches.append(r)

    if not attempt_matches:
        raise Blocked(f'{stage}: prior PASS stage receipt lacks matching archived PASS attempt history')
    return {
        'archived_stage_sha256': stage_matches[-1]['receipt_sha256'],
        'archived_stage_created_ns': stage_matches[-1]['created_ns'],
        'archived_attempt_sha256': attempt_matches[-1]['receipt_sha256'],
        'archived_attempt_created_ns': attempt_matches[-1]['created_ns'],
        'prior_attempt_id': sdoc.get('attempt_id'),
    }


def _validate_actual_qualification_artifacts(stage_receipts: dict[str, dict],
                                             raw_files: dict[str, bytes],
                                             target: dict) -> None:
    if 'C09' in stage_receipts and stage_receipts['C09']['status'] == 'PASS':
        c09_data = stage_receipts['C09'].get('data')
        if not isinstance(c09_data, dict):
            raise Blocked('C09: missing data payload')
        qual_rel = c09_data.get('qualification')
        if not isinstance(qual_rel, str) or not _QUAL_DIR.fullmatch(qual_rel):
            raise Blocked('C09: PASS receipt lacks valid qualification directory reference')
        result_rel = f'{qual_rel}/result.json'
        if result_rel not in raw_files:
            raise Blocked(f'C09: missing retained qualification result artifact {result_rel}')
        try:
            qdoc = json.loads(raw_files[result_rel].decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise Blocked(f'C09: malformed qualification {result_rel}') from exc
        canon = json.loads((DOC / 'CANONICAL_IDENTITY.json').read_bytes())
        measured_bins = qdoc.get('measured_native_binaries')
        if (not isinstance(qdoc, dict)
                or qdoc.get('qualified') is not True
                or qdoc.get('mode') != 'new-runtime'
                or qdoc.get('freeze_entries') != 123
                or qdoc.get('freeze_byte_comparison') is not True
                or qdoc.get('final_freeze_preserved') is not True
                or qdoc.get('pth_ok') is not True
                or qdoc.get('critical_linkage') is not True
                or qdoc.get('native_identity') is not True
                or qdoc.get('freeze_sha256') != canon['package_freeze_sha256']
                or qdoc.get('build_tools_sha256') != canon['build_tools_freeze_sha256']
                or not isinstance(measured_bins, dict) or not measured_bins
                or measured_bins != c09_data.get('native_binaries')):
            raise Blocked('C09: retained qualification result.json failed integrity/consistency checks')
        for freeze_rel in (f'{qual_rel}/actual-freeze.txt', f'{qual_rel}/final-freeze.txt'):
            if freeze_rel not in raw_files or _sha(raw_files[freeze_rel]) != canon['package_freeze_sha256']:
                raise Blocked(f'C09: missing or mismatched freeze artifact {freeze_rel}')

    if 'C11' in stage_receipts and stage_receipts['C11']['status'] == 'PASS':
        c11_data = stage_receipts['C11'].get('data')
        if not isinstance(c11_data, dict):
            raise Blocked('C11: missing data payload')
        fp11 = c11_data.get('fingerprint')
        flog = c11_data.get('forwarding_log')
        mqtt = c11_data.get('mqtt')
        startup = c11_data.get('startup')
        if (not isinstance(fp11, str) or not _HEX64.fullmatch(fp11)
                or not isinstance(flog, str) or '5 passed' not in flog or 'skipped' in flog
                or not isinstance(mqtt, dict) or mqtt.get('disposition') != 'PASS'
                or not isinstance(startup, dict) or startup.get('disposition') != 'PASS'):
            raise Blocked('C11: missing required forwarding, MQTT, startup, or fingerprint evidence')

    if 'C12' in stage_receipts and stage_receipts['C12']['status'] == 'PASS':
        c12_data = stage_receipts['C12'].get('data')
        if not isinstance(c12_data, dict):
            raise Blocked('C12: missing data payload')
        fp12 = c12_data.get('fingerprint')
        if not isinstance(fp12, str) or not _HEX64.fullmatch(fp12):
            raise Blocked('C12: missing or invalid runtime fingerprint')
        if 'C11' in stage_receipts and fp12 != stage_receipts['C11']['data']['fingerprint']:
            raise Blocked('C12: runtime fingerprint disagrees with C11')
        cases = c12_data.get('model_cases')
        if not isinstance(cases, list) or len(cases) != 10:
            raise Blocked('C12: PASS receipt must retain all 10 model/control case results')
        for idx, (row, expected_node) in enumerate(zip(cases, MODEL_SMOKE_NODES), start=1):
            if (not isinstance(row, dict)
                    or row.get('node') != expected_node
                    or row.get('exit') != 0
                    or not isinstance(row.get('resolved'), str) or not row['resolved'].startswith('/')):
                raise Blocked(f'C12: model case {idx} ({expected_node}) failed result contract')
            if idx <= 4 and (not isinstance(row.get('outputs'), list) or len(row['outputs']) == 0):
                raise Blocked(f'C12: real model case {idx} ({expected_node}) lacks model outputs')

    if 'C13' in stage_receipts and stage_receipts['C13']['status'] == 'PASS':
        c13_data = stage_receipts['C13'].get('data')
        if not isinstance(c13_data, dict):
            raise Blocked('C13: missing data payload')
        fp13 = c13_data.get('fingerprint')
        if (c13_data.get('disposition') != 'COLD_RUNTIME_QUALIFIED'
                or c13_data.get('subject') != target['entry']
                or not isinstance(fp13, str) or not _HEX64.fullmatch(fp13)):
            raise Blocked('C13: missing required final qualification disposition, subject, or fingerprint')
        for dep in ('C08', 'C09', 'C10', 'C11', 'C12'):
            if dep not in stage_receipts or stage_receipts[dep].get('status') != 'PASS':
                raise Blocked(f'C13: missing prerequisite PASS stage receipt for {dep}')
        if fp13 != stage_receipts['C11']['data']['fingerprint'] or fp13 != stage_receipts['C12']['data']['fingerprint']:
            raise Blocked('C13: final fingerprint disagrees with C11/C12')


def _collect_validated_source(evidence_root: Path, expected_entry: str | None,
                              repo: Path, *, allow_synthetic: bool = False) -> dict:
    if not evidence_root.is_absolute() or evidence_root.resolve() != evidence_root:
        raise Blocked('evidence root must be a real absolute path')
    private(evidence_root, repo)

    if not allow_synthetic:
        if not isinstance(expected_entry, str) or not _HEX40.fullmatch(expected_entry):
            raise Blocked('actual export requires explicit 40-hex expected execution commit SHA')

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
        if not isinstance(doc.get('attempt_id'), str) or not doc['attempt_id']:
            raise Blocked(f'stage receipt missing valid attempt_id in {rel}')
        if doc.get('attempt_started') is not True:
            raise Blocked(f'stage receipt missing attempt_started=true in {rel}')
        for idx, cmd_rec in enumerate(doc.get('commands') or []):
            output_classifications.append(
                classify_command_output_record(cmd_rec, f'{rel}:commands[{idx}]'))
        raw_files[rel] = raw
        if rel.endswith('.attempt.json'):
            attempt_receipts[stage] = doc
        else:
            if doc['status'] != 'PASS':
                raise Blocked(f'stage receipt {rel} has non-PASS status {doc["status"]}')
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

    # Validate stage receipt vs attempt journal relationships (Cases A, B, C, D)
    current_validated_pass_stages: list[str] = []
    revalidation_failed_stages: dict[str, dict] = {}
    revalidation_running_stages: dict[str, dict] = {}

    for stage, adoc in attempt_receipts.items():
        if adoc['status'] == 'PASS' and stage not in stage_receipts:
            raise Blocked(f'{stage}: PASS attempt journal lacks matching PASS stage receipt')

    for stage in IDS:
        sdoc = stage_receipts.get(stage)
        if not sdoc:
            continue
        adoc = attempt_receipts.get(stage)
        if not adoc:
            raise Blocked(f'{stage}: PASS stage receipt lacks attempt journal')
        if adoc['status'] == 'PASS':
            # Case A: current matching PASS receipt & PASS attempt journal
            if adoc.get('attempt_id') != sdoc.get('attempt_id') or adoc != sdoc:
                raise Blocked(f'{stage}: contradictory PASS stage receipt and PASS attempt journal')
            current_validated_pass_stages.append(stage)
        elif adoc['status'] in ('FAIL', 'RUNNING'):
            # Cases B & C: subsequent FAIL or RUNNING revalidation preserving prior PASS stage receipt
            if adoc.get('attempt_id') == sdoc.get('attempt_id'):
                raise Blocked(f'{stage}: subsequent {adoc["status"]} attempt reuses prior PASS attempt_id')
            hist_info = _validate_prior_pass_history(
                stage, sdoc, raw_files[f'{stage}.json'], history_records, evidence_root)
            detail = {
                'prior_pass_attempt_id': sdoc['attempt_id'],
                'current_attempt_id': adoc['attempt_id'],
                'current_attempt_status': adoc['status'],
                'prior_history': hist_info,
            }
            if adoc['status'] == 'FAIL':
                detail['first_failure'] = adoc.get('first_failure')
                revalidation_failed_stages[stage] = detail
            else:
                revalidation_running_stages[stage] = detail
        else:
            raise Blocked(f'{stage}: unsupported attempt status {adoc["status"]}')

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

    if not allow_synthetic:
        _validate_actual_qualification_artifacts(stage_receipts, raw_files, target)

    return {
        'target_raw': target_raw,
        'target': target,
        'raw_files': raw_files,
        'stage_receipts': stage_receipts,
        'attempt_receipts': attempt_receipts,
        'current_validated_pass_stages': current_validated_pass_stages,
        'revalidation_failed_stages': revalidation_failed_stages,
        'revalidation_running_stages': revalidation_running_stages,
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


def export_unvalidated_diagnostic(evidence_root: Path, diag_dest: Path, *,
                                  rejection_reason: str,
                                  expected_entry: str | None = None,
                                  exec_repo: Path | None = None,
                                  pub_repo: Path | None = None,
                                  run_id: str | None = None,
                                  batch_id: str | None = None) -> dict:
    """Preserve only safety-screened failure evidence into an explicit UNVALIDATED_FAILURE_DIAGNOSTIC packet."""
    pub_checkout = pub_repo or next(p for p in ROOT.parents if (p / '.git').exists())
    if not diag_dest.is_absolute():
        raise Blocked('diagnostic destination must be an absolute path')
    if diag_dest.is_symlink() or diag_dest.exists():
        raise Blocked(f'diagnostic destination already exists or is unsafe: {diag_dest}')
    if not diag_dest.parent.is_dir():
        raise Blocked(f'diagnostic destination parent directory does not exist: {diag_dest.parent}')
    if not evidence_root.is_absolute() or evidence_root.is_symlink() or not evidence_root.is_dir():
        raise Blocked(f'evidence root missing or unsafe for diagnostic capture: {evidence_root}')

    safe_bytes: dict[str, bytes] = {}
    unsafe_entries: list[dict] = []

    def _scan_dir(cur: Path) -> None:
        for child in sorted(cur.iterdir()):
            rel = str(child.relative_to(evidence_root))
            if rel == 'lock':
                continue
            if child.is_symlink():
                unsafe_entries.append({'path': rel, 'reason': 'symlink_refused'})
                continue
            resolved = child.resolve()
            if not resolved.is_relative_to(evidence_root.resolve()):
                unsafe_entries.append({'path': rel, 'reason': 'path_escape_refused'})
                continue
            if child.is_dir():
                st = child.lstat()
                if st.st_uid != os.getuid() or (stat.S_IMODE(st.st_mode) & 0o077):
                    unsafe_entries.append({'path': rel, 'reason': 'unsafe_dir_permissions_or_owner'})
                    continue
                _scan_dir(child)
                continue
            try:
                raw = _read_safe_regular(child, evidence_root.resolve(), allow_empty=False)
                _screen_file_safety(rel, raw)
                safe_bytes[f'safe_files/{rel}'] = raw
            except Blocked as exc:
                # Never include raw content or secret tokens in the rejection reason
                unsafe_entries.append({'path': rel, 'reason': str(exc)})

    _scan_dir(evidence_root)

    effective_run_id = run_id or f"r7-diag-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{os.urandom(4).hex()}"
    pub_head, pub_tree = _source_repo_commit_tree(pub_checkout)
    exec_head, exec_tree = _source_repo_commit_tree(exec_repo) if exec_repo else (None, None)
    diag_summary = {
        'schema': 'p1-cold-unvalidated-diagnostic-v1',
        'exported_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'classification': 'UNVALIDATED_FAILURE_DIAGNOSTIC',
        'validated_qualification_export': False,
        'full_qualification_claimed': False,
        'run_id': effective_run_id,
        'batch_id': batch_id,
        'expected_entry': expected_entry,
        'exec_repo_head': exec_head,
        'exec_repo_tree': exec_tree,
        'publication_repo_head': pub_head,
        'publication_repo_tree': pub_tree,
        'validation_rejection_reason': rejection_reason,
        'safe_files_preserved': sorted(safe_bytes),
        'unsafe_or_unreadable_entries': unsafe_entries,
    }
    _screen_value_tree(diag_summary, 'diagnostic-summary.json')
    export_bytes = dict(safe_bytes)
    export_bytes['diagnostic-summary.json'] = _canonical_json_bytes(diag_summary)

    _mkdir_exclusive(diag_dest)
    created_dirs = {diag_dest}
    for dest_rel, raw in sorted(export_bytes.items()):
        out_path = diag_dest / dest_rel
        parents_to_create = []
        curr = out_path.parent
        while curr != diag_dest:
            parents_to_create.append(curr)
            curr = curr.parent
        for d in reversed(parents_to_create):
            _mkdir_private(d)
            created_dirs.add(d)
        _write_new_bytes(out_path, raw)

    manifest_files = [
        {'path': dest_rel, 'bytes': len(raw), 'sha256': _sha(raw)}
        for dest_rel, raw in sorted(export_bytes.items())
    ]
    manifest_doc = {
        'schema': 'p1-cold-diagnostic-manifest-v1',
        'classification': 'UNVALIDATED_FAILURE_DIAGNOSTIC',
        'validated_qualification_export': False,
        'full_qualification_claimed': False,
        'run_id': effective_run_id,
        'file_count': len(manifest_files),
        'files': manifest_files,
    }
    _write_new_bytes(diag_dest / 'export-manifest.json', _canonical_json_bytes(manifest_doc))
    for d in sorted(created_dirs, key=lambda p: len(p.parts), reverse=True):
        _fsync_dir(d)
    verification = _verify_exported_bytes(diag_dest, export_bytes, manifest_doc)
    _write_new_bytes(diag_dest / 'export-verification.json', _canonical_json_bytes(verification))
    _fsync_dir(diag_dest)

    return {
        'status': 'UNVALIDATED_FAILURE_DIAGNOSTIC',
        'validated_qualification_export': False,
        'full_qualification_claimed': False,
        'diag_dir': str(diag_dest),
        'safe_file_count': len(safe_bytes),
        'unsafe_entry_count': len(unsafe_entries),
        'manifest_sha256': _sha(_canonical_json_bytes(manifest_doc)),
    }


def export_cold_evidence(evidence_root: Path, dest_dir: Path, *,
                         expected_entry: str | None = None,
                         repo: Path | None = None,
                         exec_repo: Path | None = None,
                         pub_repo: Path | None = None,
                         run_id: str | None = None,
                         batch_id: str | None = None,
                         allow_synthetic: bool = False) -> dict:
    pub_checkout = pub_repo or next(p for p in ROOT.parents if (p / '.git').exists())
    exec_checkout = exec_repo or repo or pub_checkout
    if not dest_dir.is_absolute():
        raise Blocked('export destination must be an absolute path')
    if dest_dir.is_symlink() or dest_dir.exists():
        raise Blocked(f'export destination already exists or is unsafe; refusing to overwrite: {dest_dir}')
    if not dest_dir.parent.is_dir():
        raise Blocked(f'export destination parent directory does not exist: {dest_dir.parent}')

    collected = _collect_validated_source(
        evidence_root, expected_entry, exec_checkout, allow_synthetic=allow_synthetic)
    if pub_checkout != exec_checkout:
        private(evidence_root, pub_checkout)
    target = collected['target']
    target_raw = collected['target_raw']
    stage_receipts = collected['stage_receipts']
    attempt_receipts = collected['attempt_receipts']
    raw_files = collected['raw_files']

    if not allow_synthetic:
        exec_pin = _verify_pinned_execution_checkout(exec_checkout, target['entry'], pub_checkout)
    else:
        resolved_tree = _commit_tree_for_sha(exec_checkout, target['entry'])
        exec_pin = {
            'immutable_execution_commit': target['entry'],
            'immutable_execution_tree': resolved_tree,
            'execution_checkout_verified': resolved_tree is not None,
        }

    current_pass_stages = collected['current_validated_pass_stages']
    reval_failed = collected['revalidation_failed_stages']
    reval_running = collected['revalidation_running_stages']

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
        and len(current_pass_stages) == len(IDS)
        and not failed_attempts
        and not running_attempts
        and not reval_failed
        and not reval_running
    )

    if failed_attempts or reval_failed:
        campaign_disposition = 'FAILED_STAGE_CHECKPOINT'
        full_qualified = False
    elif running_attempts or reval_running:
        campaign_disposition = 'INTERRUPTED_STAGE_CHECKPOINT'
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

    pub_head, pub_tree = _source_repo_commit_tree(pub_checkout)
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
            'immutable_execution_commit': exec_pin['immutable_execution_commit'],
            'immutable_execution_tree': exec_pin['immutable_execution_tree'],
            'execution_checkout_verified': exec_pin['execution_checkout_verified'],
            'publication_repo_head': pub_head,
            'publication_repo_tree': pub_tree,
            'exporter_repo_head': pub_head,
            'exporter_repo_tree': pub_tree,
            'input_contract_sha256': target['contract'],
            'target_bytes': len(target_raw),
            'target_sha256': _sha(target_raw),
            'target_mapping': target,
        },
        'stage_summary': {
            'present_stage_receipts': sorted(stage_receipts),
            'present_attempt_journals': sorted(attempt_receipts),
            'passed_stages': current_pass_stages,
            'prior_pass_stages_with_later_failed_attempt': reval_failed,
            'prior_pass_stages_with_later_running_attempt': reval_running,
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
        'immutable_execution_commit': exec_pin['immutable_execution_commit'],
        'immutable_execution_tree': exec_pin['immutable_execution_tree'],
        'publication_repo_head': pub_head,
        'publication_repo_tree': pub_tree,
        'exported_file_count': len(manifest_files),
        'manifest_sha256': _sha(_canonical_json_bytes(manifest_doc)),
        'verification': verification,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Export validated cold-recovery evidence safely.')
    ap.add_argument('--evidence', type=Path, required=True)
    ap.add_argument('--dest', type=Path, required=True)
    ap.add_argument('--entry', default=None)
    ap.add_argument('--exec-repo', type=Path, default=None)
    ap.add_argument('--pub-repo', type=Path, default=None)
    ap.add_argument('--diagnostic-dest', type=Path, default=None)
    ap.add_argument('--run-id', default=None)
    ap.add_argument('--batch-id', default=None)
    ap.add_argument('--allow-synthetic', action='store_true')
    args = ap.parse_args(argv)
    try:
        if not args.allow_synthetic and args.exec_repo is None:
            raise Blocked('actual export requires explicit --exec-repo pinned execution checkout')
        res = export_cold_evidence(
            args.evidence,
            args.dest,
            expected_entry=args.entry,
            exec_repo=args.exec_repo,
            pub_repo=args.pub_repo,
            run_id=args.run_id,
            batch_id=args.batch_id,
            allow_synthetic=args.allow_synthetic,
        )
    except Blocked as exc:
        out = {'status': 'BLOCKED', 'error': str(exc)}
        if args.diagnostic_dest is not None:
            try:
                out['diagnostic_packet'] = export_unvalidated_diagnostic(
                    args.evidence,
                    args.diagnostic_dest,
                    rejection_reason=str(exc),
                    expected_entry=args.entry,
                    exec_repo=args.exec_repo,
                    pub_repo=args.pub_repo,
                    run_id=args.run_id,
                    batch_id=args.batch_id,
                )
            except Blocked as diag_exc:
                out['diagnostic_error'] = str(diag_exc)
        print(json.dumps(out, indent=2))
        return 20
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
