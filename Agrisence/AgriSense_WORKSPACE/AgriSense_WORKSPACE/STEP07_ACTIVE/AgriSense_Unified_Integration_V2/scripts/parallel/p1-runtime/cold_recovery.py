"""Complete cold stage driver behind recover_runtime.py --cold.

A receipt authorizes only recovery of work started by this driver; completion
always requires live probes and, for expensive campaigns, matching input digests.
"""
from contextlib import ExitStack
import codecs
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from intake import acquire
from progress_records import ProgressWriter, new_attempt_id, validate_progress_store
from receipt_history import preserve_stage_records, validate_history
from recover_runtime import (Blocked, DOC, ROOT, assert_freeze, file_at, private,
                             require_storage, sha, verified, verify_archives)
from verified_wheels import WheelError, assert_raw_freeze, install_named_wheels

BASE = '0f04da11ac2de0dd74ea87dc9fcfd8ea07b7361f'
GIB = 1024**3
S = ROOT/'scripts/parallel/p1-runtime'
H = ROOT/'scripts/f02_b3_2_runtime'
IDS = tuple(f'C{i:02}' for i in range(1,14))
DISK = dict(zip(IDS, (0,15*GIB,760*1024**2,256*1024**2,900*1024**2,
                     1400*1024**2,256*1024**2,11*GIB,512*1024**2,
                     512*1024**2,256*1024**2,512*1024**2,64*1024**2)))
TIME = dict(zip(IDS, (30,30,1400,900,3600,4800,900,14400,360,1500,360,1200,180)))
SPECS = {
    'C04':('build-tools',),
    'C05':('deps','src/zlib','src/openssl','src/sqlite','src/bzip','src/xz','src/ffi','cp03-native.exit'),
    'C06':('src/cpython','python312','venv','cp03-configure.log'),
    'C07':('src/glvnd','src/xorgproto','xorg-build','glvnd-build','cp03-gl.exit'),
}
SCIENTIFIC_WHEEL_MIN_FREE = 768*1024**2


def locked_scientific_candidates(lock, requirements_path):
    """Derive the ordered C08 candidates and cross-check the immutable audit file."""
    provenance_lines=[]
    candidates=[]
    for package in lock['packages']:
        if package['pin']=='pip==25.0.1':
            continue
        info=package['provenance']
        digest=info['archive_info']['hashes']['sha256']
        provenance_lines.append(
            f"{package['pin'].split('==')[0]} @ {info['url']}#sha256={digest}")
        record=dict(pin=package['pin'],url=info['url'],filename=info['filename'],sha256=digest)
        recorded_bytes=package.get('bytes',info.get('bytes'))
        if recorded_bytes is not None:
            record.update(bytes=recorded_bytes,
                          expected_bytes_source='RECOVERY_INPUT_LOCK.json#packages')
        candidates.append(record)
    lines=[line for line in Path(requirements_path).read_text().splitlines()
           if line and not line.startswith('#')]
    if len(lines)!=122 or lines!=provenance_lines or len(candidates)!=122:
        raise Blocked('scientific requirements differ from locked wheel population')
    return candidates


def install_scientific_sequential(cold, candidates, root, *, min_free_bytes=SCIENTIFIC_WHEEL_MIN_FREE, progress=None):
    """Install one verified candidate at a time, never as a bulk C08 operation."""
    if cold.p is None:
        raise Blocked('C08 private scientific interpreter has not been selected')
    installations=[]
    for wheel_index, candidate in enumerate(candidates, start=1):
        require_storage(root,min_free_bytes)
        if progress is None:
            installations.append(cold.pip(cold.p,[candidate],root=root,
                                          min_free_bytes=min_free_bytes))
            continue
        last_archive = None

        def observe(event, data, *, _idx=wheel_index, _cand=candidate):
            nonlocal last_archive
            if event == 'wheel_archive':
                payload = {
                    'wheel_index': _idx,
                    'pin': _cand['pin'],
                    'filename': _cand['filename'],
                    'source_url': _cand['url'],
                    'expected_sha256': _cand['sha256'],
                    'expected_bytes': _cand.get('bytes'),
                    'expected_bytes_source': _cand.get('expected_bytes_source'),
                    'status': data['status'],
                }
                if data['status'] == 'PASS':
                    rec = data['receipt']
                    payload.update({
                        'actual_sha256': rec['actual_sha256'],
                        'actual_bytes': rec['actual_bytes'],
                        'declared_bytes': rec['expected_bytes'],
                        'size_source': rec['size_source'],
                        'archive_status': rec['archive_status'],
                        'final_url': rec.get('final_url'),
                        'redirect_chain': rec.get('redirect_chain', []),
                        'download_attempts': rec.get('download_attempts', 1),
                        'metadata_name': rec['metadata_name'],
                        'metadata_version': rec['metadata_version'],
                        'dist_info': rec['dist_info'],
                        'wheel_tags': rec['wheel_tags'],
                        'compatible_tags': rec['compatible_tags'],
                        'archive_unpacked_bytes': rec['archive_unpacked_bytes'],
                    })
                    if 'tag_mismatch_exception' in rec:
                        payload['tag_mismatch_exception'] = rec['tag_mismatch_exception']
                        payload['filename_compatible_tags'] = rec.get('filename_compatible_tags')
                        payload['wheel_metadata_compatible_tags'] = rec.get('wheel_metadata_compatible_tags')
                else:
                    payload['error'] = data.get('error')
                last_archive = progress.append('c08_wheel_archive', data['status'], payload)
            elif event == 'wheel_install':
                if last_archive is None:
                    raise Blocked(f'C08 wheel {_idx}: missing archive receipt binding before install')
                payload = {
                    'wheel_index': _idx,
                    'pin': _cand['pin'],
                    'filename': _cand['filename'],
                    'archive_seq': last_archive['seq'],
                    'archive_record_sha256': last_archive['record_sha256'],
                    'archive_payload_sha256': last_archive['payload_sha256'],
                    'archive_sha256': last_archive['payload'].get('actual_sha256'),
                    'archive_bytes': last_archive['payload'].get('actual_bytes'),
                    'status': data['status'],
                }
                if data['status'] == 'PASS':
                    ir = data['install_result']
                    payload['install_command_result'] = {
                        'pip_policy': ir['pip_policy'],
                        'requirement_lines': ir['requirement_lines'],
                        'requirements_sha256': ir['requirements_sha256'],
                        'install_arguments': ir['install_arguments'],
                        'pip_output_bytes': ir['pip_output_bytes'],
                        'pip_output_sha256': ir['pip_output_sha256'],
                        'pip_output_classification': ir.get('pip_output_classification'),
                        'pip_output_truncated': ir.get('pip_output_truncated'),
                        'pip_output_decoded_with_replacement': ir.get('pip_output_decoded_with_replacement'),
                        'pip_output_redacted': ir.get('pip_output_redacted'),
                        'pip_exit_code': ir.get('pip_exit_code'),
                        'pre_install_space_check': ir['pre_install_space_check'],
                        'wheelhouse_removed_after_install': ir['wheelhouse_removed_after_install'],
                        'console_tail_substituted': False,
                        'auth_material_persisted': False,
                    }
                    payload['install_verification'] = {
                        'installed_pins': ir['installed_pins'],
                        'target_interpreter': ir['target_interpreter'],
                        'install_source': ir['install_source'],
                    }
                else:
                    payload['install_command_result'] = {
                        'requirement_lines': data.get('requirement_lines'),
                        'requirements_sha256': data.get('requirements_sha256'),
                        'install_arguments': data.get('install_arguments'),
                        'pre_install_space_check': data.get('pre_install_space_check'),
                        'pip_output_bytes': data.get('pip_output_bytes'),
                        'pip_output_sha256': data.get('pip_output_sha256'),
                        'pip_output_classification': data.get('pip_output_classification'),
                        'pip_output_truncated': data.get('pip_output_truncated'),
                        'pip_output_decoded_with_replacement': data.get('pip_output_decoded_with_replacement'),
                        'pip_output_redacted': data.get('pip_output_redacted'),
                        'pip_exit_code': data.get('pip_exit_code'),
                        'console_tail_substituted': False,
                        'auth_material_persisted': False,
                    }
                    payload['error'] = data.get('error')
                progress.append('c08_wheel_install', data['status'], payload)

        installations.append(cold.pip(cold.p,[candidate],root=root,
                                      min_free_bytes=min_free_bytes,
                                      observer=observe))
    return installations


_REDACT_PATTERNS = (
    (re.compile(r'(?i)(authorization\s*:\s*bearer\s+)[^\s\'"]+'), r'\1[REDACTED]'),
    (re.compile(r'(?i)(bearer\s+)[A-Za-z0-9._\-=/+]{8,}'), r'\1[REDACTED]'),
    (re.compile(r'\b' + 'gh' + r'[pousr]_[A-Za-z0-9_]{8,}\b'), '[REDACTED]'),
    (re.compile(r'\b' + 'github_' + 'pat_' + r'[A-Za-z0-9_]{8,}\b'), '[REDACTED]'),
    (re.compile(r'(?s)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----'), '[REDACTED_PRIVATE_KEY]'),
)


def _redact_preview(text):
    redacted_text = text
    for pattern, repl in _REDACT_PATTERNS:
        redacted_text = pattern.sub(repl, redacted_text)
    return redacted_text, (redacted_text != text)


def measure_env_content_identity(env_root, *, allowed_symlink_roots):
    """Measure deterministic file/symlink content identity of an isolated environment."""
    env_root = Path(env_root)
    if env_root.is_symlink() or env_root.resolve() != env_root or not env_root.is_dir():
        raise Blocked(f'environment root is missing or unsafe: {env_root}')
    allowed = tuple(Path(r) for r in allowed_symlink_roots)
    entries = {}
    file_count = 0
    symlink_count = 0
    total_bytes = 0
    for p in sorted(env_root.rglob('*')):
        rel = str(p.relative_to(env_root))
        if p.is_symlink():
            target = p.resolve()
            if not any(target.is_relative_to(root) for root in allowed):
                raise Blocked(f'environment symlink escapes permitted roots: {rel}')
            raw_link = os.readlink(p)
            if p.is_file():
                entries[rel] = ['link', raw_link, target.stat().st_size, sha(target)]
            elif p.is_dir():
                entries[rel] = ['linkdir', raw_link]
            else:
                raise Blocked(f'environment symlink points to non-file/dir target: {rel}')
            symlink_count += 1
        elif p.is_file():
            st = p.lstat()
            if st.st_nlink != 1:
                raise Blocked(f'unexpected hardlink count in environment: {rel}')
            entries[rel] = ['file', st.st_size, sha(p)]
            file_count += 1
            total_bytes += st.st_size
        elif not p.is_dir():
            raise Blocked(f'unsupported special file in environment: {rel}')
    manifest_bytes = json.dumps(entries, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return {
        'content_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'file_count': file_count,
        'symlink_count': symlink_count,
        'total_bytes': total_bytes,
        'exclusions': [],
    }


def _is_sha256(val):
    return isinstance(val, str) and len(val) == 64 and all(ch in '0123456789abcdef' for ch in val)


def validate_c08_install_evidence(evidence_dir, attempt_id, expected_candidates,
                                  live_identity, target_raw, repo, *,
                                  expected_evidence=None):
    """Validate complete single-attempt C08 wheel archive/install evidence."""
    by_stage = validate_progress_store(evidence_dir, target_raw, repo)
    attempts = [a for a in by_stage.get('C08', []) if a['attempt_id'] == attempt_id]
    if len(attempts) != 1:
        raise Blocked(f'C08: missing or ambiguous progressive installation attempt {attempt_id}')
    attempt = attempts[0]
    records = attempt['records']
    expected_count = len(expected_candidates)
    if len(records) != 2 * expected_count + 1:
        raise Blocked(f'C08: incomplete or unexpected progressive record count ({len(records)} != {2 * expected_count + 1})')

    for idx, candidate in enumerate(expected_candidates, start=1):
        arch = records[2 * (idx - 1)]
        inst = records[2 * (idx - 1) + 1]
        if arch['operation'] != 'c08_wheel_archive' or arch['status'] != 'PASS':
            raise Blocked(f'C08: wheel {idx} missing verified archive record')
        if inst['operation'] != 'c08_wheel_install' or inst['status'] != 'PASS':
            raise Blocked(f'C08: wheel {idx} missing verified installation record')
        ap = arch['payload']
        ip = inst['payload']
        if (ap.get('wheel_index') != idx
                or ap.get('pin') != candidate['pin']
                or ap.get('filename') != candidate['filename']
                or ap.get('source_url') != candidate['url']
                or ap.get('expected_sha256') != candidate['sha256']
                or ap.get('actual_sha256') != candidate['sha256']
                or ap.get('archive_status') != 'HASH_AND_SIZE_VERIFIED'
                or type(ap.get('actual_bytes')) is not int
                or ap['actual_bytes'] <= 0
                or (candidate.get('bytes') is not None and ap['actual_bytes'] != candidate['bytes'])
                or not ap.get('compatible_tags')
                or not ap.get('metadata_name')
                or not ap.get('metadata_version')):
            raise Blocked(f'C08: wheel {idx} archive evidence does not match locked candidate')
        installed_pins = ip.get('install_verification', {}).get('installed_pins', [])
        icr = ip.get('install_command_result', {})
        if (ip.get('wheel_index') != idx
                or ip.get('pin') != candidate['pin']
                or ip.get('filename') != candidate['filename']
                or ip.get('archive_seq') != arch['seq']
                or ip.get('archive_record_sha256') != arch['record_sha256']
                or ip.get('archive_payload_sha256') != arch['payload_sha256']
                or ip.get('archive_sha256') != candidate['sha256']
                or ip.get('archive_bytes') != ap['actual_bytes']
                or type(icr.get('pip_output_bytes')) is not int or icr['pip_output_bytes'] < 0
                or not _is_sha256(icr.get('pip_output_sha256'))
                or not icr.get('pip_output_classification')
                or icr.get('console_tail_substituted') is not False
                or icr.get('auth_material_persisted') is not False
                or len(installed_pins) != 1
                or installed_pins[0].get('pin') != candidate['pin']
                or installed_pins[0].get('direct_url_json_present') is not False):
            raise Blocked(f'C08: wheel {idx} installation evidence does not bind archive/pin')

    final_rec = records[-1]
    if final_rec['operation'] != 'c08_environment_identity' or final_rec['status'] != 'PASS':
        raise Blocked('C08: missing verified final environment identity progress record')
    venv_content = live_identity.get('venv_content') if isinstance(live_identity, dict) else None
    if (not _is_sha256(live_identity.get('python_sha256'))
            or type(live_identity.get('python_bytes')) is not int or live_identity['python_bytes'] <= 0
            or not isinstance(venv_content, dict)
            or not _is_sha256(venv_content.get('content_sha256'))
            or type(venv_content.get('file_count')) is not int or venv_content['file_count'] <= 0
            or type(venv_content.get('total_bytes')) is not int or venv_content['total_bytes'] <= 0
            or venv_content.get('exclusions') != []):
        raise Blocked('C08: live environment content identity is incomplete')
    if final_rec['payload'].get('venv_identity') != live_identity:
        raise Blocked('C08: live scientific environment identity disagrees with recorded installation evidence')

    rel_dir = str(Path(attempt['attempt_dir']).relative_to(evidence_dir))
    verified_summary = {
        'original_attempt_id': attempt_id,
        'progress_dir': rel_dir,
        'wheel_count': expected_count,
        'record_count': len(records),
        'venv_identity': live_identity,
        'last_record_sha256': final_rec['record_sha256'],
    }
    if expected_evidence is not None:
        for key in ('original_attempt_id', 'progress_dir', 'wheel_count',
                    'record_count', 'venv_identity', 'last_record_sha256'):
            if expected_evidence.get(key) != verified_summary[key]:
                raise Blocked(f'C08: prior PASS receipt {key} disagrees with verified installation evidence')
    return verified_summary


def validate_c10_build_evidence(evidence_dir, attempt_id, broker_lock,
                                live_identity, target_raw, repo, *,
                                expected_evidence=None):
    """Validate complete single-attempt C10 Mosquitto/plugin/Paho build evidence."""
    if not isinstance(live_identity, dict) or not isinstance(live_identity.get('binaries'), dict):
        raise Blocked('C10: live build identity metadata missing')
    live_binaries = live_identity['binaries']
    live_sizes = live_identity.get('binary_sizes', {})
    client_content = live_identity.get('client_content')
    if (not isinstance(live_sizes, dict)
            or type(live_identity.get('mosquitto_archive_bytes')) is not int
            or live_identity['mosquitto_archive_bytes'] <= 0
            or live_identity.get('mosquitto_archive_sha256') != broker_lock['archive_sha256']
            or not _is_sha256(live_identity.get('client_python_sha256'))
            or type(live_identity.get('client_python_bytes')) is not int
            or live_identity['client_python_bytes'] <= 0
            or not isinstance(client_content, dict)
            or not _is_sha256(client_content.get('content_sha256'))
            or type(client_content.get('file_count')) is not int or client_content['file_count'] < 0
            or client_content.get('exclusions') != []):
        raise Blocked('C10: live broker/client identity is incomplete')

    by_stage = validate_progress_store(evidence_dir, target_raw, repo)
    attempts = [a for a in by_stage.get('C10', []) if a['attempt_id'] == attempt_id]
    if len(attempts) != 1:
        raise Blocked(f'C10: missing or ambiguous progressive build attempt {attempt_id}')
    attempt = attempts[0]
    records = attempt['records']
    expected_ops = (
        'c10_mosquitto_archive',
        'c10_mosquitto_extract',
        'c10_mosquitto_build_lib',
        'c10_mosquitto_build_src',
        'c10_plugin_source_check',
        'c10_plugin_build',
        'c10_client_venv',
        'c10_paho_wheel_archive',
        'c10_paho_wheel_install',
        'c10_final_validation',
    )
    if len(records) != len(expected_ops):
        raise Blocked(f'C10: incomplete or unexpected progressive record count ({len(records)} != {len(expected_ops)})')
    for rec, expected_op in zip(records, expected_ops):
        if rec['operation'] != expected_op or rec['status'] != 'PASS':
            raise Blocked(f'C10: expected PASS record for {expected_op}, got {rec["operation"]}:{rec["status"]}')

    r_arch, r_ext, r_lib, r_src, r_psrc, r_plug, r_venv, r_parch, r_pinst, r_final = records
    pa = r_arch['payload']
    if (pa.get('tag') != 'v2.0.23'
            or pa.get('annotated_tag') != broker_lock['annotated_tag']
            or pa.get('peeled_commit') != broker_lock['commit']
            or pa.get('archive_sha256') != broker_lock['archive_sha256']
            or pa.get('archive_bytes') != live_identity['mosquitto_archive_bytes']):
        raise Blocked('C10: Mosquitto archive progressive record does not match broker lock/size')

    pe = r_ext['payload']
    if (pe.get('extracted_dir') != 'mosquitto-2.0.23'
            or pe.get('archive_sha256') != broker_lock['archive_sha256']
            or pe.get('archive_bytes') != live_identity['mosquitto_archive_bytes']):
        raise Blocked('C10: Mosquitto extraction record mismatch')

    pl = r_lib['payload']
    lib_rel = 'mosquitto-2.0.23/lib/libmosquitto.so.1'
    if (pl.get('output_rel') != lib_rel
            or pl.get('output_sha256') != live_binaries.get(lib_rel)
            or pl.get('output_bytes') != live_sizes.get(lib_rel)
            or type(pl.get('output_bytes')) is not int or pl['output_bytes'] <= 0):
        raise Blocked('C10: libmosquitto build record disagrees with live binary')

    ps = r_src['payload']
    src_rel = 'mosquitto-2.0.23/src/mosquitto'
    if (ps.get('output_rel') != src_rel
            or ps.get('output_sha256') != live_binaries.get(src_rel)
            or ps.get('output_bytes') != live_sizes.get(src_rel)
            or type(ps.get('output_bytes')) is not int or ps['output_bytes'] <= 0):
        raise Blocked('C10: mosquitto broker build record disagrees with live binary')

    pps = r_psrc['payload']
    plug_src = ROOT / 'scripts/f04_broker/f04_identity_forward.c'
    if (pps.get('plugin_source_blob') != broker_lock['plugin_source_blob']
            or type(pps.get('source_bytes')) is not int or pps['source_bytes'] <= 0
            or not _is_sha256(pps.get('source_sha256'))):
        raise Blocked('C10: immutable plugin source identity mismatch')
    if plug_src.exists():
        if pps.get('source_bytes') != plug_src.stat().st_size or pps.get('source_sha256') != sha(plug_src):
            raise Blocked('C10: plugin source bytes or SHA-256 disagrees with repository source')

    pp = r_plug['payload']
    plug_rel = 'f04_identity_forward.so'
    if (pp.get('output_rel') != plug_rel
            or pp.get('plugin_source_blob') != broker_lock['plugin_source_blob']
            or pp.get('output_sha256') != live_binaries.get(plug_rel)
            or pp.get('output_bytes') != live_sizes.get(plug_rel)
            or type(pp.get('output_bytes')) is not int or pp['output_bytes'] <= 0):
        raise Blocked('C10: plugin build record disagrees with live plugin binary')

    pv = r_venv['payload']
    if (pv.get('client_venv') != 'client'
            or pv.get('client_python') != 'client/bin/python'
            or pv.get('resolved_python_sha256') != live_identity['client_python_sha256']
            or pv.get('resolved_python_bytes') != live_identity['client_python_bytes']):
        raise Blocked('C10: separate client venv record mismatch')

    expected_paho = locked_paho_candidate(broker_lock)
    ppa = r_parch['payload']
    if (ppa.get('pin') != expected_paho['pin']
            or ppa.get('filename') != expected_paho['filename']
            or ppa.get('source_url') != expected_paho['url']
            or ppa.get('expected_sha256') != expected_paho['sha256']
            or ppa.get('actual_sha256') != expected_paho['sha256']
            or ppa.get('expected_bytes') != expected_paho['bytes']
            or ppa.get('actual_bytes') != expected_paho['bytes']
            or ppa.get('expected_bytes_source') != expected_paho['expected_bytes_source']
            or ppa.get('size_source') != expected_paho['expected_bytes_source']
            or ppa.get('archive_status') != 'HASH_AND_SIZE_VERIFIED'
            or not ppa.get('compatible_tags')
            or not ppa.get('metadata_name')
            or not ppa.get('metadata_version')):
        raise Blocked('C10: Paho wheel archive record disagrees with locked provenance/size')

    ppi = r_pinst['payload']
    icr = ppi.get('install_command_result', {})
    installed_pins = ppi.get('install_verification', {}).get('installed_pins', [])
    if (ppi.get('pin') != expected_paho['pin']
            or ppi.get('filename') != expected_paho['filename']
            or ppi.get('archive_seq') != r_parch['seq']
            or ppi.get('archive_record_sha256') != r_parch['record_sha256']
            or ppi.get('archive_payload_sha256') != r_parch['payload_sha256']
            or ppi.get('archive_sha256') != expected_paho['sha256']
            or ppi.get('archive_bytes') != expected_paho['bytes']
            or type(icr.get('pip_output_bytes')) is not int or icr['pip_output_bytes'] < 0
            or not _is_sha256(icr.get('pip_output_sha256'))
            or not icr.get('pip_output_classification')
            or icr.get('console_tail_substituted') is not False
            or icr.get('auth_material_persisted') is not False
            or len(installed_pins) != 1
            or installed_pins[0].get('pin') != expected_paho['pin']
            or installed_pins[0].get('direct_url_json_present') is not False):
        raise Blocked('C10: Paho wheel installation record does not bind archive/pin')

    pf = r_final['payload']
    if (pf.get('binaries') != live_binaries
            or pf.get('live_identity') != live_identity
            or pf.get('mosquitto_archive_sha256') != broker_lock['archive_sha256']
            or pf.get('mosquitto_archive_bytes') != live_identity['mosquitto_archive_bytes']
            or pf.get('paho_pin') != expected_paho['pin']
            or pf.get('scientific_venv_excludes_paho') is not True):
        raise Blocked('C10: final validation progress record disagrees with live broker/Paho state')

    rel_dir = str(Path(attempt['attempt_dir']).relative_to(evidence_dir))
    verified_summary = {
        'original_attempt_id': attempt_id,
        'progress_dir': rel_dir,
        'record_count': len(records),
        'binaries': live_binaries,
        'live_identity': live_identity,
        'last_record_sha256': r_final['record_sha256'],
    }
    if expected_evidence is not None:
        for key in ('original_attempt_id', 'progress_dir', 'record_count',
                    'binaries', 'live_identity', 'last_record_sha256'):
            if expected_evidence.get(key) != verified_summary[key]:
                raise Blocked(f'C10: prior PASS receipt {key} disagrees with verified build evidence')
    return verified_summary


def locked_paho_candidate(broker_lock):
    """Bind the separate C10 Paho wheel to its lock and historical recorded size."""
    paho=broker_lock['paho']
    download=paho['download_info']
    digest=download['archive_info']['hashes']['sha256']
    legacy_hash=download['archive_info'].get('hash')
    if legacy_hash != f'sha256={digest}':
        raise Blocked('Paho lock hash fields disagree')
    provenance=DOC/'evidence/CP06-R1/broker-input-check.txt'
    records=provenance.read_text().splitlines()
    checksum_rows=[line.split() for line in records if line.strip()]
    matching_paths=[row[1] for row in checksum_rows
                    if len(row)==2 and row[0]==digest
                    and row[1].startswith('/tmp/p1-paho-provenance.')]
    if len(matching_paths)!=1:
        raise Blocked('historical Paho size receipt does not bind one exact SHA-256 candidate')
    historical_path=matching_paths[0]
    size_rows=[row for row in checksum_rows
               if len(row)==2 and row[1]==historical_path and row[0].isdigit()]
    if len(size_rows)!=1:
        raise Blocked('historical Paho size receipt is missing or ambiguous')
    size=int(size_rows[0][0])
    if size<=0:
        raise Blocked('historical Paho size receipt is invalid')
    filename=download['url'].rsplit('/',1)[-1]
    if paho['name']!='paho-mqtt' or paho['version']!='2.1.0' or filename!='paho_mqtt-2.1.0-py3-none-any.whl':
        raise Blocked('C10 Paho candidate differs from the accepted broker lock')
    return dict(pin=f"{paho['name']}=={paho['version']}",url=download['url'],
                filename=filename,sha256=digest,bytes=size,
                expected_bytes_source='CP06-R1/evidence/broker-input-check.txt')


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, record):
    fd, tmp = tempfile.mkstemp(prefix='.receipt-', dir=path.parent)
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(record,stream,indent=2); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
        os.replace(tmp,path)
        fsync_dir(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def executable(prefix):
    p=prefix/'venv/bin/python'
    expected=prefix/'python312/bin/python3.12'
    if (prefix/'venv/bin').resolve()!=prefix/'venv/bin' or p.resolve()!=expected or not expected.is_file() or expected.resolve()!=expected:
        raise Blocked('new runtime interpreter does not resolve into this target')
    return p


def predecessor(stage, complete):
    if tuple(complete)!=IDS[:IDS.index(stage)]:
        raise Blocked(f'out-of-order or missing prerequisite for {stage}')


def protect(paths):
    forbidden=(Path('/home/user/p1-runtime/candidate-p102'),Path('/home/user/p1-broker-cp05'))
    for index,p in enumerate(paths):
        for q in (*forbidden,*paths[:index]):
            if p==q or p in q.parents or q in p.parents:
                raise Blocked('target overlaps working installation or another private root')


class Cold:
    def __init__(self,a,repo):
        self.a=a; self.r=a.prefix; self.q=a.broker; self.e=a.evidence; self.repo=repo
        if not all((self.q,self.e,a.entry)):
            raise Blocked('--cold requires --broker, --evidence and --entry')
        roots=(self.r,self.q,self.e)
        if any(not p.is_absolute() or p.resolve()!=p for p in roots):
            raise Blocked('cold roots must be real absolute paths')
        protect(roots)
        for p in roots:
            private(p,repo)
        if (self.e/'lock').is_symlink() or ((self.e/'lock').exists() and not (self.e/'lock').is_file()):
            raise Blocked('unsafe evidence lock')
        self.lock=json.loads((DOC/'RECOVERY_INPUT_LOCK.json').read_bytes())
        self.p=None; self.stage='C01'; self.complete=[]; self.logs=None; self._target_bytes=None
        self._last_output_meta=None
        self.stop_after=getattr(a,'stop_after',None)
        if self.stop_after is not None:
            if getattr(a,'operation',None) not in ('recover','resume'):
                raise Blocked('--stop-after supports only cold recover/resume')
            if not isinstance(self.stop_after,str) or self.stop_after not in IDS:
                raise Blocked(f'invalid --stop-after stage identifier: {self.stop_after!r}; expected one of C01..C13')
        self.contract=hashlib.sha256((DOC/'RECOVERY_INPUT_LOCK.json').read_bytes()+(DOC/'RECOVERY_WHEELS.requirements.txt').read_bytes()).hexdigest()

    def _exec_subprocess(self,*argv,cwd=ROOT,stdin=None,limit=None,env=None):
        left=self.deadline-time.monotonic()
        if left<=0:
            raise Blocked(f'{self.stage} deadline exceeded')
        argv=list(map(str,argv)); start=time.monotonic(); code=None
        meta=None; text=''; raw_bytes=None
        with tempfile.TemporaryFile() as output:
            child=subprocess.Popen(argv,cwd=cwd,env=env or self.env,stdin=stdin,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                code=child.wait(timeout=min(left,limit or left))
            except BaseException:
                if child.poll() is None:
                    os.killpg(child.pid,signal.SIGKILL)
                    child.wait(timeout=10)
                raise
            finally:
                size=output.seek(0,os.SEEK_END)
                output.seek(0)
                hasher=hashlib.sha256()
                decoder=codecs.getincrementaldecoder('utf-8')('strict')
                decoded_with_replacement=False
                while True:
                    chunk=output.read(1024*1024)
                    if not chunk:
                        break
                    hasher.update(chunk)
                    if not decoded_with_replacement:
                        try:
                            decoder.decode(chunk,False)
                        except UnicodeDecodeError:
                            decoded_with_replacement=True
                if not decoded_with_replacement:
                    try:
                        decoder.decode(b'',True)
                    except UnicodeDecodeError:
                        decoded_with_replacement=True
                raw_sha256=hasher.hexdigest()
                preview_truncated_8mib=size>8*1024**2
                if size<=8*1024**2:
                    output.seek(0)
                    raw_bytes=output.read()
                    text=raw_bytes.decode('utf-8',errors='replace')
                else:
                    output.seek(size-8*1024**2)
                    text=output.read().decode('utf-8',errors='replace')
                raw_tail=text[-5000:]
                safe_tail,tail_redacted=_redact_preview(raw_tail)
                safe_argv=[]
                argv_redacted=False
                for a in argv:
                    sa,ar=_redact_preview(a)
                    safe_argv.append(sa)
                    argv_redacted=argv_redacted or ar
                redacted=tail_redacted or argv_redacted
                tail_truncated=preview_truncated_8mib or (len(raw_tail.encode('utf-8'))<size)
                if tail_truncated or decoded_with_replacement or redacted:
                    classification='TRUNCATED_OR_TRANSFORMED_PREVIEW_NOT_RAW_COMPLETE'
                else:
                    classification='EXACT_COMPLETE_TEXT_MATCHING_RAW_BYTES'
                meta={
                    'argv':safe_argv,
                    'exit':code,
                    'seconds':round(time.monotonic()-start,3),
                    'raw_output_bytes':size,
                    'raw_output_sha256':raw_sha256,
                    'tail':safe_tail,
                    'tail_bytes':len(safe_tail.encode('utf-8')),
                    'tail_truncated':tail_truncated,
                    'preview_truncated_8mib':preview_truncated_8mib,
                    'decoded_with_replacement':decoded_with_replacement,
                    'redacted':redacted,
                    'classification':classification,
                }
                self._last_output_meta=meta
                if self.logs is not None:
                    self.logs.append(meta)
        if code:
            err_tail,_=_redact_preview(text[-600:])
            err=Blocked(f'{self.stage}: {Path(argv[0]).name} exit {code}: {err_tail}')
            err.output_meta=meta
            raise err
        return raw_bytes,text,meta

    def call(self,*argv,cwd=ROOT,stdin=None,limit=None,env=None):
        _,text,_=self._exec_subprocess(*argv,cwd=cwd,stdin=stdin,limit=limit,env=env)
        return text

    def rscript(self,path,*args):
        return self.call('bash',path,*args)

    def write_marker(self,base,name):
        path=base/name
        if path.exists() or path.is_symlink():
            if file_at(base,name).read_bytes()!=b'0\n':
                raise Blocked(f'invalid stage marker: {name}')
        else:
            with path.open('x') as out:
                out.write('0\n')

    def quarantine(self,stage,root,entries,prior):
        present=[root/f for f in entries if (root/f).exists() or (root/f).is_symlink()]
        if not present:
            return []
        if not prior or prior.get('attempt_started') is not True or prior.get('contract')!=self.contract:
            raise Blocked(f'{stage}: existing unclaimed outputs; refusing to overwrite: {present}')
        if any(p.is_symlink() or p.resolve()!=p for p in present):
            raise Blocked('symlink in interrupted outputs')
        holder=Path(tempfile.mkdtemp(prefix=f'.quarantine-{stage}-',dir=root))
        for index,p in enumerate(present):
            p.rename(holder/f'{index}-{p.name}')
        return [str(holder)]

    def stage_receipt(self,stage):
        p=self.e/f'{stage}.json'
        if p.exists() or p.is_symlink():
            return json.loads(file_at(self.e,p.name).read_bytes())
        return None

    def _read_target_bytes(self):
        if self._target_bytes is not None:
            return self._target_bytes
        return file_at(self.e, 'target.json').read_bytes()

    def pip(self,p,candidates,*,root,reinstall=False,min_free_bytes=0,observer=None):
        """Install exact named pins through the shared verified private wheelhouse."""
        def run_target(argv,timeout):
            if 'call' in self.__dict__:
                out=self.call(*argv,limit=timeout)
                if isinstance(out,dict) and 'raw_output_sha256' in out:
                    return out
                if isinstance(out,bytes):
                    return out
                return out.encode('utf-8')
            raw_bytes,text,meta=self._exec_subprocess(*argv,limit=timeout)
            if len(argv)>=4 and argv[1:4]==['-IB','-m','pip'] and 'install' in argv:
                return meta
            return raw_bytes if raw_bytes is not None else text.encode('utf-8')
        try:
            return install_named_wheels(p,candidates,root,run_target,
                                        min_free_bytes=min_free_bytes,reinstall=reinstall,
                                        observer=observer)
        except WheelError as exc:
            err=Blocked(f'verified named-wheel installation failed: {exc}')
            err.output_meta=getattr(exc,'output_meta',self._last_output_meta)
            raise err from exc

    def python_live(self, *, base_only=False):
        if base_only:
            p=file_at(self.r,'python312/bin/python3.12')
        else:
            p=self.p=executable(self.r)
        code='''import ctypes,sqlite3,ssl,sys,zlib
assert (sys.version.split()[0], sqlite3.sqlite_version, ssl.OPENSSL_VERSION.split()[1],zlib.ZLIB_VERSION,zlib.ZLIB_RUNTIME_VERSION)==('3.12.12','3.50.4','3.0.20','1.3.1','1.3.1')
assert sqlite3.connect(':memory:').execute('select sqlite_source_id()').fetchone()[0]==sys.argv[2]
assert sys.prefix==sys.argv[1]+'/'+sys.argv[3] and sys.base_prefix==sys.argv[1]+'/python312'
f=ctypes.CDLL(None).strlen; f.argtypes=[ctypes.c_char_p]; f.restype=ctypes.c_size_t; assert f(b'cold')==4
print(sys.executable,sys.prefix,sys.base_prefix)
'''
        self.call(p,'-IB','-c',code,self.r,self.lock['canonical']['sqlite_source_id'],'python312' if base_only else 'venv')

    def packages_live(self):
        self.p=executable(self.r)
        freeze_bytes=self.call(self.p,'-IB','-m','pip','freeze','--all').encode()
        assert_freeze(freeze_bytes,self.lock)
        rel='venv/lib/python3.12/site-packages/distutils-precedence.pth'
        pth=verified(self.r,rel,self.lock['canonical']['pth_sha256'])
        if set(pth.parent.glob('*.pth'))!={pth}:
            raise Blocked('unexpected PTH files')
        self.call(self.p,'-IB','-m','pip','check')
        resolved_py=self.p.resolve()
        venv_content=measure_env_content_identity(
            self.r/'venv',
            allowed_symlink_roots=(self.r/'venv',self.r/'python312'),
        )
        return {
            'resolved_python': str(resolved_py),
            'python_sha256': sha(resolved_py),
            'python_bytes': resolved_py.stat().st_size,
            'venv_prefix': str(self.r / 'venv'),
            'freeze_sha256': hashlib.sha256(freeze_bytes).hexdigest(),
            'pth_sha256': sha(pth),
            'external_wheel_count': 122,
            'venv_content': venv_content,
        }

    def build_tools_live(self):
        p=self.r/'build-tools/bin/python'
        if not p.is_file() or (p.parent.parent).resolve()!=self.r/'build-tools':
            raise Blocked('missing private build-tools interpreter')
        freeze=self.call(p,'-IB','-m','pip','freeze','--all').encode('utf-8')
        try:
            assert_raw_freeze(freeze,self.lock['build_tools_freeze'].encode('utf-8'),
                              self.lock['canonical']['build_tools_freeze_sha256'])
        except WheelError as exc:
            raise Blocked(f'build-tools raw freeze mismatch: {exc}') from exc
        self.call(p,'-IB','-m','pip','check')
        self.call(p,'-IB','-c','import sys; assert sys.version_info[:2]==(3,11) and sys.prefix==sys.argv[1]',self.r/'build-tools')
        expected={'meson':'1.9.2','ninja':'1.13.0','pkgconf':'3.0.7','pkg-config':'3.0.7'}
        for name,prefix in expected.items():
            output=self.call(self.r/f'build-tools/bin/{name}','--version').strip()
            if not output or not output.splitlines()[-1].startswith(prefix):
                raise Blocked(f'build-tools executable version mismatch: {name} ({output})')

    def fingerprints(self):
        payload={}
        dirs=(self.r/'venv/lib/python3.12/site-packages',self.r/'python312',self.r/'deps',self.q/'client/lib/python3.12/site-packages')
        for root in dirs:
            if root.resolve()!=root or not root.is_dir():
                raise Blocked('missing or escaped fingerprint root')
            for p in sorted(root.rglob('*')):
                if p.is_symlink():
                    target=p.resolve()
                    system=Path('/usr/lib/x86_64-linux-gnu')
                    if not any(target.is_relative_to(root) for root in (self.r,self.q,system)):
                        raise Blocked(f'fingerprint link escapes permitted roots: {p}')
                    payload[str(p)]=['link',os.readlink(p),sha(p.resolve()) if p.is_file() else None]
                elif p.is_file():
                    payload[str(p)]=['file',sha(p)]
        for p in self.broker_paths():
            payload[str(p)]=['file',sha(p)]
        return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()

    def broker_paths(self):
        b=self.q/'mosquitto-2.0.23'
        return (b/'src/mosquitto',b/'lib/libmosquitto.so.1',self.q/'f04_identity_forward.so')

    def broker_live(self):
        b,lib,plug=self.broker_paths()
        for p in (b,lib,plug):
            file_at(self.q,p.relative_to(self.q))
        if 'mosquitto version 2.0.23' not in self.call(b,'-h'):
            raise Blocked('Mosquitto version mismatch')
        for f,need in ((b,f'libssl.so.3 => {self.r}/deps/lib64/'),(lib,f'libssl.so.3 => {self.r}/deps/lib64/'),(plug,f'libmosquitto.so.1 => {lib}')):
            if need not in self.call('ldd',f):
                raise Blocked(f'broker linkage mismatch: {f}')
        p=self.q/'client/bin/python'
        if p.resolve()!=(self.r/'python312/bin/python3.12'):
            raise Blocked('wrong private Paho interpreter')
        self.call(p,'-IB','-c','import sys,importlib.metadata as m; assert sys.prefix==sys.argv[1]; assert m.version("paho-mqtt")=="2.1.0"',self.q/'client')
        self.call(self.p,'-IB','-c','import importlib.util as u; assert u.find_spec("paho") is None')
        return {str(p.relative_to(self.q)):sha(p) for p in self.broker_paths()}

    def c10_live_identity(self):
        binaries=self.broker_live()
        binary_sizes={str(p.relative_to(self.q)):file_at(self.q,p.relative_to(self.q)).stat().st_size for p in self.broker_paths()}
        arch_path=verified(self.q,'mosquitto-2.0.23.tar.gz',self.lock['broker']['archive_sha256'])
        client_py=self.q/'client/bin/python'
        resolved_client_py=client_py.resolve()
        client_content=measure_env_content_identity(
            self.q/'client',
            allowed_symlink_roots=(self.q/'client',self.r/'python312'),
        )
        return {
            'binaries': binaries,
            'binary_sizes': binary_sizes,
            'mosquitto_archive_sha256': sha(arch_path),
            'mosquitto_archive_bytes': arch_path.stat().st_size,
            'client_python_sha256': sha(resolved_client_py),
            'client_python_bytes': resolved_client_py.stat().st_size,
            'client_content': client_content,
            'paho_pin': 'paho-mqtt==2.1.0',
            'scientific_venv_excludes_paho': True,
        }

    def build_broker(self,prior,*,progress=None):
        b=self.lock['broker']; archive=self.q/'mosquitto-2.0.23.tar.gz'

        def emit(op,status,payload):
            if progress is not None:
                return progress.append(op,status,payload)
            return None

        def measure(rel):
            p=file_at(self.q,rel)
            return p.stat().st_size,sha(p)

        # 1. Mosquitto archive acquisition / verified reuse
        try:
            if not archive.exists() and not archive.is_symlink():
                with tempfile.TemporaryDirectory(prefix='mosquitto-',dir=self.scratch) as t:
                    t=Path(t); upstream=t/'upstream'; tag='v2.0.23'
                    self.call('git','clone','--quiet','--depth','1','--branch',tag,'https://github.com/eclipse-mosquitto/mosquitto.git',upstream)
                    obs_tag=self.call('git','-C',upstream,'rev-parse',f'refs/tags/{tag}').strip()
                    obs_commit=self.call('git','-C',upstream,'rev-parse',f'{tag}^{{commit}}').strip()
                    if obs_tag!=b['annotated_tag'] or obs_commit!=b['commit']:
                        raise Blocked('authenticated Mosquitto tag or peeled commit mismatch')
                    self.call('git','-C',upstream,'archive','--format=tar.gz','--prefix=mosquitto-2.0.23/',f'--output={t/archive.name}',b['commit'])
                    candidate=verified(t,archive.name,b['archive_sha256'])
                    with tempfile.TemporaryDirectory(prefix='.archive-',dir=self.q) as pending:
                        copy=Path(pending)/archive.name; shutil.copyfile(candidate,copy)
                        verified(Path(pending),archive.name,b['archive_sha256']); os.replace(copy,archive)
                arch_mode='ACQUIRED'
            else:
                obs_tag=b['annotated_tag']; obs_commit=b['commit']
                arch_mode='REUSED'
            arch_path=verified(self.q,archive.name,b['archive_sha256'])
            arch_bytes=arch_path.stat().st_size if arch_path.exists() else None
            arch_sha=sha(arch_path) if arch_path.exists() else b['archive_sha256']
        except BaseException as exc:
            emit('c10_mosquitto_archive','FAIL',{
                'archive_rel':archive.name,
                'expected_sha256':b['archive_sha256'],
                'error':f'{type(exc).__name__}: {exc}',
            })
            raise
        emit('c10_mosquitto_archive','PASS',{
            'mode':arch_mode,
            'tag':'v2.0.23',
            'annotated_tag':obs_tag,
            'peeled_commit':obs_commit,
            'archive_rel':archive.name,
            'archive_sha256':arch_sha,
            'archive_bytes':arch_bytes,
        })

        # 2. Quarantine and source extraction
        try:
            quarantined=self.quarantine('C10',self.q,('mosquitto-2.0.23','client','f04_identity_forward.so'),prior)
            self.call('tar','-xf',archive,'-C',self.q)
            src=self.q/'mosquitto-2.0.23'
            if progress is not None and not src.is_dir():
                raise Blocked('C10: extracted Mosquitto directory missing')
        except BaseException as exc:
            emit('c10_mosquitto_extract','FAIL',{
                'archive_rel':archive.name,
                'archive_sha256':arch_sha,
                'extracted_dir':'mosquitto-2.0.23',
                'error':f'{type(exc).__name__}: {exc}',
            })
            raise
        emit('c10_mosquitto_extract','PASS',{
            'archive_rel':archive.name,
            'archive_sha256':arch_sha,
            'archive_bytes':arch_bytes,
            'extracted_dir':'mosquitto-2.0.23',
            'quarantined':quarantined,
        })

        d=self.r/'deps'
        flags=('WITH_DOCS=no','WITH_WEBSOCKETS=no','WITH_CJSON=no','WITH_SRV=no','WITH_TLS=yes',f'CPPFLAGS=-I{d}/include',f'LDFLAGS=-L{d}/lib64 -Wl,-rpath,{d}/lib64')

        # 3. Mosquitto library build (libmosquitto.so.1)
        try:
            self.call('make','-j2','-C',src/'lib',*flags)
            if progress is not None:
                lib_bytes,lib_sha=measure('mosquitto-2.0.23/lib/libmosquitto.so.1')
            else:
                lib_bytes,lib_sha=None,None
        except BaseException as exc:
            emit('c10_mosquitto_build_lib','FAIL',{
                'part':'lib',
                'output_rel':'mosquitto-2.0.23/lib/libmosquitto.so.1',
                'error':f'{type(exc).__name__}: {exc}',
            })
            raise
        emit('c10_mosquitto_build_lib','PASS',{
            'part':'lib',
            'output_rel':'mosquitto-2.0.23/lib/libmosquitto.so.1',
            'output_bytes':lib_bytes,
            'output_sha256':lib_sha,
        })

        # 4. Mosquitto broker build (mosquitto)
        try:
            self.call('make','-j2','-C',src/'src',*flags)
            if progress is not None:
                bin_bytes,bin_sha=measure('mosquitto-2.0.23/src/mosquitto')
            else:
                bin_bytes,bin_sha=None,None
        except BaseException as exc:
            emit('c10_mosquitto_build_src','FAIL',{
                'part':'src',
                'output_rel':'mosquitto-2.0.23/src/mosquitto',
                'error':f'{type(exc).__name__}: {exc}',
            })
            raise
        emit('c10_mosquitto_build_src','PASS',{
            'part':'src',
            'output_rel':'mosquitto-2.0.23/src/mosquitto',
            'output_bytes':bin_bytes,
            'output_sha256':bin_sha,
        })

        # 5. Immutable forwarding plugin source identity check
        plugin=ROOT/'scripts/f04_broker/f04_identity_forward.c'
        try:
            obs_blob=self.call('git','hash-object',plugin).strip()
            if obs_blob!=b['plugin_source_blob']:
                raise Blocked('immutable forwarding plugin source mismatch')
            plug_src_bytes=plugin.stat().st_size if plugin.exists() else None
            plug_src_sha=sha(plugin) if plugin.exists() else None
        except BaseException as exc:
            emit('c10_plugin_source_check','FAIL',{
                'plugin_source':'scripts/f04_broker/f04_identity_forward.c',
                'expected_blob':b['plugin_source_blob'],
                'error':f'{type(exc).__name__}: {exc}',
            })
            raise
        emit('c10_plugin_source_check','PASS',{
            'plugin_source':'scripts/f04_broker/f04_identity_forward.c',
            'plugin_source_blob':obs_blob,
            'source_bytes':plug_src_bytes,
            'source_sha256':plug_src_sha,
        })

        # 6. Forwarding plugin build (f04_identity_forward.so)
        try:
            self.rscript(ROOT/'scripts/f04_broker/build_f04_plugin.sh',src,self.q/'f04_identity_forward.so')
            if progress is not None:
                plug_bytes,plug_sha=measure('f04_identity_forward.so')
            else:
                plug_bytes,plug_sha=None,None
        except BaseException as exc:
            emit('c10_plugin_build','FAIL',{
                'output_rel':'f04_identity_forward.so',
                'plugin_source_blob':obs_blob,
                'error':f'{type(exc).__name__}: {exc}',
            })
            raise
        emit('c10_plugin_build','PASS',{
            'output_rel':'f04_identity_forward.so',
            'plugin_source_blob':obs_blob,
            'output_bytes':plug_bytes,
            'output_sha256':plug_sha,
        })

        # 7. Separate private Paho client venv
        try:
            self.call(self.p,'-IB','-m','venv',self.q/'client')
            resolved_cpy=None
            if progress is not None:
                cpy=self.q/'client/bin/python'
                if cpy.resolve()!=(self.r/'python312/bin/python3.12'):
                    raise Blocked('wrong private Paho interpreter')
                resolved_cpy=cpy.resolve()
        except BaseException as exc:
            emit('c10_client_venv','FAIL',{
                'client_venv':'client',
                'client_python':'client/bin/python',
                'error':f'{type(exc).__name__}: {exc}',
            })
            raise
        emit('c10_client_venv','PASS',{
            'client_venv':'client',
            'client_python':'client/bin/python',
            'resolved_python':str(resolved_cpy) if resolved_cpy else None,
            'resolved_python_sha256':sha(resolved_cpy) if resolved_cpy and resolved_cpy.exists() else None,
            'resolved_python_bytes':resolved_cpy.stat().st_size if resolved_cpy and resolved_cpy.exists() else None,
        })

        # 8 & 9. Paho 2.1.0 verified-wheel acquisition and installation into separate client venv
        candidate=locked_paho_candidate(b)
        if progress is None:
            return self.pip(self.q/'client/bin/python',[candidate],root=self.q,
                            min_free_bytes=DISK['C10'])

        paho_archive_rec=None

        def observe_paho(event,data):
            nonlocal paho_archive_rec
            if event=='wheel_archive':
                payload={
                    'pin':candidate['pin'],
                    'filename':candidate['filename'],
                    'source_url':candidate['url'],
                    'expected_sha256':candidate['sha256'],
                    'expected_bytes':candidate.get('bytes'),
                    'expected_bytes_source':candidate.get('expected_bytes_source'),
                    'status':data['status'],
                }
                if data['status']=='PASS':
                    rec=data['receipt']
                    payload.update({
                        'actual_sha256':rec['actual_sha256'],
                        'actual_bytes':rec['actual_bytes'],
                        'declared_bytes':rec['expected_bytes'],
                        'size_source':rec['size_source'],
                        'archive_status':rec['archive_status'],
                        'final_url':rec.get('final_url'),
                        'redirect_chain':rec.get('redirect_chain',[]),
                        'download_attempts':rec.get('download_attempts',1),
                        'metadata_name':rec['metadata_name'],
                        'metadata_version':rec['metadata_version'],
                        'dist_info':rec['dist_info'],
                        'wheel_tags':rec['wheel_tags'],
                        'compatible_tags':rec['compatible_tags'],
                        'archive_unpacked_bytes':rec['archive_unpacked_bytes'],
                    })
                else:
                    payload['error']=data.get('error')
                paho_archive_rec=progress.append('c10_paho_wheel_archive',data['status'],payload)
            elif event=='wheel_install':
                if paho_archive_rec is None:
                    raise Blocked('C10 Paho: missing archive receipt binding before install')
                payload={
                    'pin':candidate['pin'],
                    'filename':candidate['filename'],
                    'archive_seq':paho_archive_rec['seq'],
                    'archive_record_sha256':paho_archive_rec['record_sha256'],
                    'archive_payload_sha256':paho_archive_rec['payload_sha256'],
                    'archive_sha256':paho_archive_rec['payload'].get('actual_sha256'),
                    'archive_bytes':paho_archive_rec['payload'].get('actual_bytes'),
                    'status':data['status'],
                }
                if data['status']=='PASS':
                    ir=data['install_result']
                    payload['install_command_result']={
                        'pip_policy':ir['pip_policy'],
                        'requirement_lines':ir['requirement_lines'],
                        'requirements_sha256':ir['requirements_sha256'],
                        'install_arguments':ir['install_arguments'],
                        'pip_output_bytes':ir['pip_output_bytes'],
                        'pip_output_sha256':ir['pip_output_sha256'],
                        'pip_output_classification':ir.get('pip_output_classification'),
                        'pip_output_truncated':ir.get('pip_output_truncated'),
                        'pip_output_decoded_with_replacement':ir.get('pip_output_decoded_with_replacement'),
                        'pip_output_redacted':ir.get('pip_output_redacted'),
                        'pip_exit_code':ir.get('pip_exit_code'),
                        'pre_install_space_check':ir['pre_install_space_check'],
                        'wheelhouse_removed_after_install':ir['wheelhouse_removed_after_install'],
                        'console_tail_substituted':False,
                        'auth_material_persisted':False,
                    }
                    payload['install_verification']={
                        'installed_pins':ir['installed_pins'],
                        'target_interpreter':ir['target_interpreter'],
                        'install_source':ir['install_source'],
                    }
                else:
                    payload['install_command_result']={
                        'requirement_lines':data.get('requirement_lines'),
                        'requirements_sha256':data.get('requirements_sha256'),
                        'install_arguments':data.get('install_arguments'),
                        'pre_install_space_check':data.get('pre_install_space_check'),
                        'pip_output_bytes':data.get('pip_output_bytes'),
                        'pip_output_sha256':data.get('pip_output_sha256'),
                        'pip_output_classification':data.get('pip_output_classification'),
                        'pip_output_truncated':data.get('pip_output_truncated'),
                        'pip_output_decoded_with_replacement':data.get('pip_output_decoded_with_replacement'),
                        'pip_output_redacted':data.get('pip_output_redacted'),
                        'pip_exit_code':data.get('pip_exit_code'),
                        'console_tail_substituted':False,
                        'auth_material_persisted':False,
                    }
                    payload['error']=data.get('error')
                progress.append('c10_paho_wheel_install',data['status'],payload)

        return self.pip(self.q/'client/bin/python',[candidate],root=self.q,
                        min_free_bytes=DISK['C10'],observer=observe_paho)

    def qualify(self,receipt):
        # Re-run live semantic gates when entering a new attempt; measurements are
        # compared against this target's own prior qualification, never old paths.
        output=Path(tempfile.mkdtemp(prefix='qualification-',dir=self.e))
        gate=self.r/'runtime-preflight-freeze.txt'
        if gate.exists() or gate.is_symlink():
            file_at(self.r,gate.name)
        self.call(sys.executable,'-B',S/'qualify_packages.py',self.r,output,'--new-runtime')
        data=json.loads((output/'result.json').read_bytes())
        if not data['qualified'] or data['mode']!='new-runtime':
            raise Blocked('new runtime qualification contract failed')
        measured=data['measured_native_binaries']
        if receipt and receipt.get('status')=='PASS' and receipt.get('data',{}).get('native_binaries')!=measured:
            raise Blocked('new-runtime binary changed since its previous qualification')
        return dict(native_binaries=measured,qualification=str(output.relative_to(self.e)))

    def smoke(self):
        artifacts=json.loads((DOC/'evidence/CP06-E/artifacts.json').read_bytes())
        for rel,x in artifacts.items():
            verified(ROOT,rel,x['sha256'],x['bytes'])
        cases=[]
        for n in range(1,11):
            with tempfile.TemporaryDirectory(prefix='model-',dir=self.scratch) as t:
                env=dict(self.env,HOME=t,TMPDIR=t,XDG_CACHE_HOME=t,XDG_CONFIG_HOME=t,TORCH_HOME=t,KERAS_HOME=t,YOLO_CONFIG_DIR=t,AGRISENSE_DB_PATH=t+'/probe.sqlite3')
                text=self.call(self.p,'-IB',S/'model_smoke.py',n,env=env,limit=100)
                row=json.loads(next(l.split('=',1)[1] for l in text.splitlines() if l.startswith('SMOKE_RESULT=')))
                if row['exit']!=0 or (n<=4 and not row['outputs']) or Path(row['resolved'])!=self.p.resolve():
                    raise Blocked(f'real model case {n} did not satisfy result contract')
                cases.append(row)
        for rel,x in artifacts.items():
            verified(ROOT,rel,x['sha256'],x['bytes'])
        return cases

    def execute(self,stage,prior,record):
        r=self.r
        if stage=='C01':
            if not re.fullmatch('[0-9a-f]{40}',self.a.entry):
                raise Blocked('entry must be the exact published commit SHA')
            if self.call('git','rev-parse','HEAD').strip()!=self.a.entry:
                raise Blocked('checkout is not the requested publication')
            self.call('git','merge-base','--is-ancestor',BASE,self.a.entry)
            if self.call('git','status','--porcelain','--untracked-files=all').strip():
                raise Blocked('cold checkout is not clean')
            self.call('git','diff','--exit-code',BASE,self.a.entry,'--','scripts/f02_b3_2_runtime','scripts/f04_broker','tests','artifacts','models','agrisense','config','model_registry.json','requirements-unified.txt','docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt',DOC/'RECOVERY_INPUT_LOCK.json',DOC/'RECOVERY_WHEELS.requirements.txt')
            return {'entry':self.a.entry}
        if stage=='C02':
            if platform.system()!='Linux' or platform.machine()!='x86_64' or platform.libc_ver()[0]!='glibc' or tuple(map(int,platform.libc_ver()[1].split('.')))<(2,36):
                raise Blocked('requires x86-64 Linux with compatible glibc >=2.36')
            for tool in ('gcc','cc','make','git','tar','curl','perl','readelf','ldd','bash','dpkg-query','python3.11'):
                if not shutil.which(tool,path=self.env['PATH']):
                    raise Blocked(f'missing host tool: {tool}')
            for pkg,version in (('libffi8','3.4.4-'),('liblzma5','5.4.1-')):
                if not self.call('dpkg-query','-W','-f=${Version}',pkg).startswith(version):
                    raise Blocked(f'host ABI mismatch: {pkg}')
            for lib in ('libffi.so.8','liblzma.so.5','libX11.so.6','libXext.so.6'):
                if not Path('/usr/lib/x86_64-linux-gnu',lib).is_file():
                    raise Blocked(f'missing host library: {lib}')
            self.call('python3.11','-I','-m','ensurepip','--version')
            self.call('python3.11','-IB','-m','venv',self.scratch/'host-venv-check')
            mem=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))
            if mem<2_500_000 or len(os.sched_getaffinity(0))<2 or os.statvfs(r).f_favail<100000:
                raise Blocked('insufficient RAM, CPU slots or inodes')
            return dict(available_ram_kib=mem,affinity=sorted(os.sched_getaffinity(0)),free_bytes=shutil.disk_usage(r).free)
        if stage=='C03':
            src=r/'src'; src.mkdir(exist_ok=True,mode=0o700); private(src,self.repo)
            rows=[]
            for x in self.lock['archives']:
                rel=x['cache_relative']; p=r/rel
                if p.exists() or p.is_symlink():
                    verified(r,rel,x['expected_sha256'],x['actual_bytes']); rows.append([rel,'REUSED']); continue
                if self.a.input_cache:
                    c=self.a.input_cache/rel
                    if c.exists() or c.is_symlink():
                        verified(self.a.input_cache,rel,x['expected_sha256'],x['actual_bytes'])
                        with tempfile.TemporaryDirectory(dir=p.parent) as t:
                            tmp=Path(t)/p.name; shutil.copyfile(c,tmp); verified(Path(t),p.name,x['expected_sha256'],x['actual_bytes']); os.replace(tmp,p)
                        rows.append([rel,'CACHE_COPY']); continue
                out=acquire(x,r,floor=x['actual_bytes']+256*1024**2)
                record.setdefault('intake',[]).append(out)
                if out['status']!='VERIFIED':
                    raise Blocked(f"native input unavailable: {rel}; expected {x['actual_bytes']} bytes SHA-256 {x['expected_sha256']}")
                rows.append([rel,'ACQUIRED'])
            verify_archives(r,self.lock)
            return {'archives':rows}
        if stage in SPECS:
            check={'C04':self.build_tools_live,'C05':lambda:self.rscript(S/'native_stage.sh','foundation-check'),'C06':lambda:self.python_live(base_only=bool(self.stage_receipt('C08.attempt'))),'C07':lambda:self.rscript(S/'native_stage.sh','gl-check')}[stage]
            try:
                if not prior:
                    raise Blocked('fresh stage requires provenance from this invocation')
                check()
                return {'action':'REUSE'}
            except Blocked:
                if prior and prior.get('status')=='PASS':
                    raise Blocked(f'{stage}: previously verified component changed; manual diagnosis required')
            require_storage(r,DISK[stage]); record['quarantine']=self.quarantine(stage,r,SPECS[stage],prior)
            stage_data={'action':'BUILD'}
            if stage=='C04':
                self.call('python3.11','-IB','-m','venv',r/'build-tools')
                candidates=[dict(pin=x['pin'],url=x['url'],filename=x['filename'],
                                 sha256=x['sha256'],bytes=x['bytes'],
                                 expected_bytes_source='RECOVERY_INPUT_LOCK.json#build_tool_wheel_candidates',
                                 historical_archive_equivalence=x['historical_archive_equivalence'])
                            for x in self.lock['build_tool_wheel_candidates']]
                stage_data['wheel_installation']=self.pip(
                    r/'build-tools/bin/python',candidates,root=r,reinstall=True,
                    min_free_bytes=DISK[stage])
            if stage=='C05':
                verify_archives(r,self.lock); self.rscript(H/'build-native.sh'); self.write_marker(r,'cp03-native.exit')
            if stage=='C06':
                verify_archives(r,self.lock); self.rscript(S/'native_stage.sh','configure'); self.rscript(S/'native_stage.sh','python')
            if stage=='C07':
                verify_archives(r,self.lock); self.rscript(S/'native_stage.sh','gl'); self.write_marker(r,'cp03-gl.exit')
            check(); return stage_data
        if stage=='C08':
            candidates=locked_scientific_candidates(
                self.lock,DOC/'RECOVERY_WHEELS.requirements.txt')
            target_bytes=self._read_target_bytes()
            stage_pass=self.stage_receipt('C08')
            if stage_pass and stage_pass.get('status')=='PASS':
                install_ev=stage_pass.get('data',{}).get('install_evidence')
                if not isinstance(install_ev,dict) or not install_ev.get('original_attempt_id'):
                    raise Blocked('C08: prior PASS receipt lacks original installation evidence binding')
                live_identity=self.packages_live()
                verified_ev=validate_c08_install_evidence(
                    self.e,install_ev['original_attempt_id'],candidates,
                    live_identity,target_bytes,self.repo,
                    expected_evidence=install_ev)
                return {
                    'action':'REUSE',
                    'install_evidence':verified_ev,
                    'venv_identity':live_identity,
                }
            require_storage(r,DISK[stage])
            # Fresh venv from the new CPython, never copy or mutate the working venv.
            if prior:
                record['quarantine']=self.quarantine(stage,r,('venv',),prior)
                self.call(r/'python312/bin/python3.12','-IB','-m','venv',r/'venv')
                self.p=executable(r)
            else:
                baseline=self.call(self.p,'-IB','-m','pip','freeze','--all')
                if baseline!='pip==25.0.1\n':
                    raise Blocked('C08 expected fresh ensurepip venv')
            bundled=self.lock['bundled_pip']; member=bundled['archive_member'].split('/Lib/',1)[1]
            verified(r,'python312/lib/python3.12/'+member,bundled['sha256'],bundled['bytes'])
            attempt_id=record.get('attempt_id') or new_attempt_id('C08')
            record['attempt_id']=attempt_id
            writer=ProgressWriter(self.e,'C08',attempt_id,target_bytes,self.repo)
            installations=install_scientific_sequential(
                self,candidates,r,progress=writer)
            live_identity=self.packages_live()
            writer.append('c08_environment_identity','PASS',{
                'venv_identity':live_identity,
                'external_wheel_count':len(installations),
            })
            install_evidence={
                'original_attempt_id':attempt_id,
                'progress_dir':str(writer.attempt_dir.relative_to(self.e)),
                'wheel_count':len(installations),
                'record_count':len(writer.records),
                'venv_identity':live_identity,
                'last_record_sha256':writer.records[-1]['record_sha256'],
            }
            validate_c08_install_evidence(
                self.e,attempt_id,candidates,live_identity,target_bytes,
                self.repo,expected_evidence=install_evidence)
            return {'action':'INSTALL','external_wheels':len(installations),
                    'wheel_installations':installations,
                    'install_evidence':install_evidence,
                    'venv_identity':live_identity}
        if stage=='C09':
            return self.qualify(prior)
        if stage=='C10':
            target_bytes=self._read_target_bytes()
            stage_pass=self.stage_receipt('C10')
            if stage_pass and stage_pass.get('status')=='PASS':
                build_ev=stage_pass.get('data',{}).get('build_evidence')
                if not isinstance(build_ev,dict) or not build_ev.get('original_attempt_id'):
                    raise Blocked('C10: prior PASS receipt lacks original build evidence binding')
                live_identity=self.c10_live_identity()
                measured=live_identity['binaries']
                if measured!=stage_pass.get('data',{}).get('binaries'):
                    raise Blocked('new broker binary changed since qualification')
                verified_ev=validate_c10_build_evidence(
                    self.e,build_ev['original_attempt_id'],self.lock['broker'],
                    live_identity,target_bytes,self.repo,expected_evidence=build_ev)
                return {'action':'REUSE','binaries':measured,'build_evidence':verified_ev}
            require_storage(self.q,DISK[stage])
            attempt_id=record.get('attempt_id') or new_attempt_id('C10')
            record['attempt_id']=attempt_id
            writer=ProgressWriter(self.e,'C10',attempt_id,target_bytes,self.repo)
            paho_install=self.build_broker(prior,progress=writer)
            try:
                live_identity=self.c10_live_identity()
                binaries=live_identity['binaries']
            except BaseException as exc:
                writer.append('c10_final_validation','FAIL',{
                    'error':f'{type(exc).__name__}: {exc}',
                })
                raise
            writer.append('c10_final_validation','PASS',{
                'binaries':binaries,
                'live_identity':live_identity,
                'mosquitto_archive_sha256':live_identity['mosquitto_archive_sha256'],
                'mosquitto_archive_bytes':live_identity['mosquitto_archive_bytes'],
                'paho_pin':'paho-mqtt==2.1.0',
                'scientific_venv_excludes_paho':True,
            })
            build_evidence={
                'original_attempt_id':attempt_id,
                'progress_dir':str(writer.attempt_dir.relative_to(self.e)),
                'record_count':len(writer.records),
                'binaries':binaries,
                'live_identity':live_identity,
                'last_record_sha256':writer.records[-1]['record_sha256'],
            }
            validate_c10_build_evidence(
                self.e,attempt_id,self.lock['broker'],live_identity,
                target_bytes,self.repo,expected_evidence=build_evidence)
            return {'action':'BUILD','binaries':binaries,
                    'paho_wheel_installation':paho_install,
                    'build_evidence':build_evidence}
        if stage in ('C11','C12'):
            fingerprint=self.fingerprints()
            if prior and prior.get('status')=='PASS' and prior.get('data',{}).get('fingerprint')==fingerprint:
                return {**prior['data'],'action':'REUSE'}
            if stage=='C11':
                if (self.q/'f04_identity_forward.so').stat().st_mtime_ns < (ROOT/'scripts/f04_broker/f04_identity_forward.c').stat().st_mtime_ns:
                    raise Blocked('immutable F04 fixture would rebuild a stale plugin; review before proceeding')
                text=self.rscript(S/'transport_controls.sh',r,self.q)
                if not re.search(r'\b5 passed\b',text) or 'skipped' in text:
                    raise Blocked('focused forwarding/TLS population did not pass completely')
                mqtt=json.loads(self.call(self.p,'-EBs',S/'transport_r1.py',self.q))
                startup=json.loads(self.call(self.p,'-EBs',S/'startup_probe.py',r))
                if mqtt.get('disposition')!='PASS' or startup.get('disposition')!='PASS':
                    raise Blocked('focused fixed-window transport or A3 startup failed')
                data=dict(mqtt=mqtt,startup=startup,forwarding_log=text)
            else:
                data=dict(model_cases=self.smoke())
            if fingerprint!=self.fingerprints():
                raise Blocked('runtime fingerprint changed across focused execution')
            return dict(action='EXECUTE',fingerprint=fingerprint,**data)
        self.packages_live(); self.python_live(); current=self.broker_live()
        if current!=self.stage_receipt('C10')['data']['binaries'] or self.fingerprints()!=self.stage_receipt('C12')['data']['fingerprint']:
            raise Blocked('final preservation mismatch')
        verify_archives(r,self.lock)
        return {'disposition':'COLD_RUNTIME_QUALIFIED','subject':self.a.entry,'fingerprint':self.stage_receipt('C12')['data']['fingerprint']}

    def run(self):
        if self.a.input_cache:
            private(self.a.input_cache,self.repo)
            for target in (self.r,self.q,self.e):
                cache=self.a.input_cache
                if target==cache or target in cache.parents or cache in target.parents:
                    raise Blocked('input cache overlaps target roots')
        fd=os.open(self.e/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'a') as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Blocked('another cold invocation owns this evidence root') from exc
            # Also lock target directories so distinct evidence roots cannot race.
            with ExitStack() as handles:
                for target in (self.r,self.q):
                    fd=os.open(target,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
                    handles.callback(os.close,fd)
                    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                mapping=dict(runtime=str(self.r),broker=str(self.q),entry=self.a.entry,contract=self.contract)
                meta=self.e/'target.json'
                if self.a.operation=='recover' and (any(self.r.iterdir()) or any(self.q.iterdir()) or any(p.name!='lock' for p in self.e.iterdir())):
                    raise Blocked('initial recover requires three empty roots; use --input-cache for archive seeds')
                if meta.exists() or meta.is_symlink():
                    if json.loads(file_at(self.e,meta.name).read_bytes())!=mapping:
                        raise Blocked('resume target/contract mismatch')
                else:
                    if any(self.r.iterdir()) or any(self.q.iterdir()):
                        raise Blocked('nonempty target roots without recovery identity')
                    atomic(meta,mapping)
                target_bytes=file_at(self.e,meta.name).read_bytes()
                self._target_bytes=target_bytes
                validate_history(self.e,target_bytes,self.repo)
                validate_progress_store(self.e,target_bytes,self.repo)
                with tempfile.TemporaryDirectory(prefix='p1-cold-') as t:
                    self.scratch=Path(t); self.env=dict(PATH='/usr/bin:/bin',HOME=t,TMPDIR=t,XDG_CACHE_HOME=t,YOLO_CONFIG_DIR=t,AGRISENSE_DB_PATH=t+'/cold.sqlite3',AGRISENCE_RUNTIME_ROOT=str(self.r),LD_LIBRARY_PATH=f'{self.r}/deps/lib:{self.r}/deps/lib64',OPENSSL_CONF=str(self.r/'src/openssl/apps/openssl.cnf'),YOLO_AUTOINSTALL='False',CUDA_VISIBLE_DEVICES='-1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',TF_NUM_INTRAOP_THREADS='1',TF_NUM_INTEROP_THREADS='1',TF_CPP_MIN_LOG_LEVEL='2',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONDONTWRITEBYTECODE='1',GIT_TERMINAL_PROMPT='0',GIT_CONFIG_NOSYSTEM='1')
                    for stage in IDS:
                        predecessor(stage,self.complete); self.stage=stage; self.deadline=time.monotonic()+TIME[stage]; self.logs=[]
                        prior=self.stage_receipt(stage); out=self.e/f'{stage}.json'
                        # Keep valid prior measurements if a revalidation is interrupted.
                        journal=self.e/f'{stage}.attempt.json'
                        attempt=dict(stage=stage,attempt_id=new_attempt_id(stage),contract=self.contract,attempt_started=True,status='RUNNING',commands=self.logs,prior_status=prior.get('status') if prior else None)
                        last_attempt=self.stage_receipt(stage+'.attempt')
                        if any(r and r.get('contract')!=self.contract for r in (prior,last_attempt)):
                            raise Blocked(f'{stage}: previous record belongs to a different contract')
                        if prior is None:
                            prior=last_attempt
                        # Preserve exact bytes for both the prior stage result and
                        # attempt journal before either path is atomically replaced.
                        # Archival errors stop here; the existing receipts remain intact.
                        preserve_stage_records(self.e,stage,target_bytes,self.repo)
                        atomic(journal,attempt)
                        try:
                            if stage in ('C02','C03','C09','C11','C12','C13') and not (stage in ('C02','C03') and self.a.operation=='resume' and prior and prior.get('status')=='PASS'):
                                attempt['free_bytes']=require_storage(self.r,DISK[stage])
                            data=self.execute(stage,prior,attempt)
                        except BaseException as exc:
                            attempt.update(status='FAIL',first_failure=f'{type(exc).__name__}: {exc}',cleanup='controller scratch removed on unwind; verified inputs and partial outputs retained')
                            atomic(journal,attempt)
                            raise
                        attempt.update(status='PASS',data=data); atomic(out,attempt); atomic(journal,attempt); self.complete.append(stage)
                        if self.stop_after==stage and stage!='C13':
                            file_at(self.e,out.name); file_at(self.e,journal.name); fsync_dir(self.e)
                            break
        if self.stop_after and self.stop_after!='C13':
            next_stage=IDS[IDS.index(self.stop_after)+1]
            return {
                'disposition':f'PARTIAL_STOPPED_AFTER_{self.stop_after}',
                'partial':True,
                'stopped_after':self.stop_after,
                'next_stage':next_stage,
                'stages':self.complete,
                'evidence':str(self.e),
                'scratch_removed':not self.scratch.exists(),
            }
        result={'disposition':'COLD_RUNTIME_QUALIFIED','stages':self.complete,'evidence':str(self.e),'scratch_removed':not self.scratch.exists()}
        if self.stop_after=='C13':
            result['stop_after']='C13'
        return result
