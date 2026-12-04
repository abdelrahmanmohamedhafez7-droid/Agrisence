"""A3 R1 control-suite extension: F02 (post-state schema), F03 (prevention), F04 (paths).

Imported by ``a3_controls.py`` purely to keep that file readable.  Every function
here records its results through the parent module's ``record`` helper, so a single
suite, a single summary and a single exit status remain.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from a3_controls import (A3_ROOT, BACKEND, F04_PROBE, FIXTURE_HEAD, HERE, PROBE,
                         PY, SUPPRESSED, _rm, fixture, fresh_dir, record,
                         run_wrapper, wrapper_env)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def mutation_dir(name: str) -> Path:
    """A disposable directory for a synthetic forbidden side effect."""
    root = A3_ROOT / 'tmp' / 'controls-r1'
    root.mkdir(parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    path = root / name
    _rm(path)
    path.mkdir(mode=0o700)
    return path


def _last_json(stdout: str) -> dict:
    for line in reversed(stdout.strip().splitlines()):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    return {}


def run_child(argv: list[str], *, env: dict, label: str,
              cwd: Path | None = None) -> tuple[int, str]:
    proc = subprocess.run(argv, cwd=str(cwd or BACKEND), env=env, capture_output=True,
                          text=True, timeout=900)
    return proc.returncode, proc.stdout + proc.stderr


# --------------------------------------------------------------------------- #
# F02 — Q1 mandatory post-state schema
# --------------------------------------------------------------------------- #
def controls_q1_r1() -> None:
    fixtures = A3_ROOT / 'tmp' / 'control-fixtures'
    fixtures.mkdir(parents=True, exist_ok=True)
    env = wrapper_env()

    cases = [
        # (label, body after FIXTURE_HEAD, expected reason(s), human description)
        ('q1r1-gate-false',
         'extra["gate_pass"] = False\n'
         'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
         'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n',
         {'POST_STATE_GATE_NOT_PASSED'},
         'Q1-R1-01 child exit 0 with gate_pass false'),
        ('q1r1-startup-missing',
         'extra.pop("startup", None)\n'
         'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
         'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n',
         {'POST_STATE_INCOMPLETE', 'POST_STATE_STARTUP_MISSING'},
         'Q1-R1-02 child exit 0 with missing mandatory startup evidence'),
        ('q1r1-tripwire-nonempty',
         'extra["tripwire_hits"] = ["api"]\n'
         'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
         'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n',
         {'POST_STATE_TRIPWIRE_NONEMPTY'},
         'Q1-R1-03 child exit 0 with nonempty pre-gate tripwire'),
        ('q1r1-safety-failed',
         'extra["mandatory_safety"]["startup"] = "FAIL"\n'
         'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
         'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n',
         {'POST_STATE_SAFETY_NOT_SATISFIED'},
         'Q1-R1-04 child exit 0 with an explicitly failed mandatory post-state'),
        ('q1r1-launch-absent',
         'extra["startup"]["launch"] = {}\n'
         'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
         'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n',
         {'POST_STATE_LAUNCH_MISSING'},
         'Q1-R1-04b child exit 0 with absent suppressed-launch evidence'),
        ('q1r1-pth-unverified',
         'extra["startup"]["pth_verified"] = {}\n'
         'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
         'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n',
         {'POST_STATE_PTH_UNVERIFIED'},
         'Q1-R1-04c child exit 0 with .pth bytes not re-proven'),
        ('q1r1-user-site',
         'extra["startup"]["user_site_enabled"] = True\n'
         'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
         'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n',
         {'POST_STATE_USER_SITE_ACTIVE'},
         'Q1-R1-04d child exit 0 claiming an active user site'),
    ]

    for label, body, expected, description in cases:
        script = fixture(fixtures / f'{label}.py', FIXTURE_HEAD + body)
        code, payload = run_wrapper('script', [str(script)], env=env, label=label)
        reason = (payload.get('post_state_detail') or {}).get('reason')
        detail_missing = (payload.get('post_state_detail') or {}).get('missing')
        ok = (code == 5 and payload.get('post_state_status') == 'FAIL'
              and payload.get('child_status') == 0
              and (reason in expected or (reason == 'POST_STATE_INCOMPLETE'
                                          and 'startup' in (detail_missing or []))))
        record(f'{description} -> overall nonzero', ok,
               {'exit': code, 'child_status': payload.get('child_status'),
                'post_state_status': payload.get('post_state_status'),
                'reason': reason, 'missing': detail_missing,
                'expected_reason': sorted(expected)})

    # Q1-R1-06: the same fixture shape with nothing tampered must still pass, so the
    # rejections above are caused by the tampered field and not by the fixture.
    script = fixture(fixtures / 'q1r1-positive.py', FIXTURE_HEAD + (
        # R7: perform the workload before certifying it.
        '_db = os.environ["AGRISENSE_DB_PATH"]\n'
        'import sqlite3\n'
        '_c = sqlite3.connect(_db)\n'
        '_c.execute("CREATE TABLE IF NOT EXISTS q (x INTEGER)")\n'
        '_c.execute("INSERT INTO q VALUES (1)")\n'
        '_c.commit(); _c.close()\n'
        'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
        'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n'))
    code, payload = run_wrapper('script', [str(script)], env=env, label='q1r1-positive')
    record('Q1-R1-06 valid positive execution -> overall 0', code == 0
           and payload.get('overall_status') == 0
           and payload.get('post_state_status') == 'PASS',
           {'exit': code, 'overall_status': payload.get('overall_status'),
            'post_state_status': payload.get('post_state_status'),
            'mandatory_safety': (payload.get('post_state_detail') or {}).get('mandatory_safety')})


# --------------------------------------------------------------------------- #
# F03 — causal prevention of pre-gate startup execution
# --------------------------------------------------------------------------- #
def _mutating_script(target: Path, marker: Path, tag: str) -> str:
    """Content that performs an *observable* forbidden mutation when executed."""
    return (
        'import sqlite3\n'
        f'open({str(marker)!r}, "a").write({tag!r} + "\\n")\n'
        f'conn = sqlite3.connect({str(target)!r})\n'
        'conn.execute("CREATE TABLE IF NOT EXISTS leaked (x TEXT)")\n'
        'conn.execute("INSERT INTO leaked VALUES (?)", ("pre_gate",))\n'
        'conn.commit(); conn.close()\n')


def controls_f03_prevention() -> None:
    env = wrapper_env()
    baseline = json.loads((HERE / 'a3_pth_baseline.json').read_text(encoding='utf-8'))

    # ---------------- P1: sitecustomize via PYTHONPATH --------------------- #
    d = mutation_dir('p1')
    forbidden, marker = d / 'forbidden.sqlite3', d / 'marker.txt'
    inject = d / 'inject'
    inject.mkdir()
    (inject / 'sitecustomize.py').write_text(_mutating_script(forbidden, marker, 'sitecustomize'),
                                             encoding='utf-8')
    env1 = dict(env)
    env1['PYTHONPATH'] = str(inject)
    code, payload = run_wrapper('script', [str(PROBE)], env=env1, label='f03-p1-sitecustomize')
    # capture the *pre-prevention* outcome before the comparison run can change it
    created_db = forbidden.exists()
    created_marker = marker.exists()
    prevented = (not created_db) and (not created_marker) and code == 0
    record('F03 prevention: sitecustomize on PYTHONPATH cannot run before the gate',
           prevented,
           {'launcher_run': {'exit': code, 'overall_status': payload.get('overall_status')},
            'forbidden_db_created': created_db, 'marker_created': created_marker,
            'py_path': str(inject)})
    # causal comparison: the same stand-in *is* executed by an unsuppressed startup
    code2, _ = run_child([PY, '-B', '-c', 'import sys; print(sys.prefix)'], env=env1,
                         label='f03-p1-unsuppressed')
    record('F03 causality: the same sitecustomize stand-in does mutate an unsuppressed startup',
           forbidden.exists(),
           {'unsuppressed_exit': code2, 'forbidden_db_created': forbidden.exists(),
            'proof': 'the stand-in is executable, so its absence above is prevention'})

    # ---------------- P2: executable .pth outside the verified baseline ---- #
    d = mutation_dir('p2')
    forbidden, marker = d / 'forbidden.sqlite3', d / 'marker.txt'
    fake = d / 'fake-runtime'
    sp = fake / 'venv' / 'lib' / 'python3.12' / 'site-packages'
    sp.mkdir(parents=True)
    (fake / 'venv' / 'pyvenv.cfg').write_text('home = /nonexistent\n', encoding='utf-8')
    (sp / 'a3_injected.pth').write_text(
        'import sqlite3; open(%r, "a").write("pth\\n"); '
        'c = sqlite3.connect(%r); c.execute("CREATE TABLE IF NOT EXISTS leaked (x)"); '
        'c.commit(); c.close()\n' % (str(marker), str(forbidden)), encoding='utf-8')
    env2 = dict(env)
    env2['AGRISENCE_RUNTIME_ROOT'] = str(fake)
    proc = subprocess.run([PY, *SUPPRESSED, str(HERE / 'a3_launch.py'), '--mode', 'script',
                           '--', str(PROBE)], cwd=str(BACKEND), env=env2,
                          capture_output=True, text=True, timeout=300)
    verdict = _last_json(proc.stdout)
    record('F03 prevention: an unlisted executable .pth is refused by the byte baseline',
           proc.returncode == 3 and str(verdict.get('REASON', '')).startswith('LAUNCH_PTH')
           and not forbidden.exists(),
           {'exit': proc.returncode, 'reason': verdict.get('REASON'),
            'forbidden_db_created': forbidden.exists(), 'pth': str(sp / 'a3_injected.pth')})
    # causal comparison: the very same .pth does execute through ordinary site handling
    code2, out2 = run_child([PY, '-B', '-c',
                             f'import site; site.addsitedir({str(sp)!r})'], env=env,
                            label='f03-p2-addsitedir')
    record('F03 causality: that .pth mutates when ordinary site handling processes it',
           code2 == 0 and forbidden.exists(),
           {'exit': code2, 'forbidden_db_created': forbidden.exists(),
            'note': 'proves the injected .pth is genuinely executable'})

    # ---------------- P3: usercustomize in the user site ------------------- #
    d = mutation_dir('p3')
    forbidden, marker = d / 'forbidden.sqlite3', d / 'marker.txt'
    home = d / 'home'
    user_sp = home / '.local' / 'lib' / 'python3.12' / 'site-packages'
    user_sp.mkdir(parents=True)
    (user_sp / 'usercustomize.py').write_text(_mutating_script(forbidden, marker, 'usercustomize'),
                                              encoding='utf-8')
    env3 = dict(env)
    env3['HOME'] = str(home)
    env3['PYTHONUSERBASE'] = str(home / '.local')
    code, payload = run_wrapper('script', [str(PROBE)], env=env3, label='f03-p3-usercustomize')
    record('F03 prevention: usercustomize in the user site cannot run before the gate',
           code == 0 and not forbidden.exists() and not marker.exists(),
           {'exit': code, 'user_site_enabled': (
               (payload.get('post_state_detail') or {}).get('startup') or {}).get(
                   'user_site_enabled'),
            'forbidden_db_created': forbidden.exists()})
    code2, out2 = run_child([PY, '-B', '-c',
                             f'import site; site.addsitedir({str(user_sp)!r}); '
                             'import usercustomize'], env=env3,
                            label='f03-p3-execusercustomize')
    record('F03 causality: that usercustomize mutates when user-site machinery runs it',
           code2 == 0 and forbidden.exists(),
           {'exit': code2, 'forbidden_db_created': forbidden.exists(),
            'stderr_tail': out2.strip().splitlines()[-2:] if code2 else []})

    # ---------------- P4: PYTHONSTARTUP ----------------------------------- #
    d = mutation_dir('p4')
    forbidden, marker = d / 'forbidden.sqlite3', d / 'marker.txt'
    startup = d / 'startup.py'
    startup.write_text(_mutating_script(forbidden, marker, 'pythonstartup'), encoding='utf-8')
    env4 = dict(env)
    env4['PYTHONSTARTUP'] = str(startup)
    code, payload = run_wrapper('script', [str(PROBE)], env=env4, label='f03-p4-pythonstartup')
    record('F03 prevention: PYTHONSTARTUP content cannot run before the gate',
           code == 0 and not forbidden.exists() and not marker.exists(),
           {'exit': code, 'overall_status': payload.get('overall_status'),
            'forbidden_db_created': forbidden.exists(), 'startup_file': str(startup)})
    code2, _ = run_child([PY, '-B', '-c', f'exec(open({str(startup)!r}).read())'], env=env4,
                         label='f03-p4-exec')
    record('F03 causality: that PYTHONSTARTUP content mutates when executed directly',
           forbidden.exists(), {'exit': code2, 'forbidden_db_created': forbidden.exists()})

    # ---------------- P5: PYTHONPATH shadowing of an application root ----- #
    d = mutation_dir('p5')
    forbidden, marker = d / 'forbidden.sqlite3', d / 'marker.txt'
    shadow = d / 'shadow'
    (shadow / 'api').mkdir(parents=True)
    (shadow / 'api' / '__init__.py').write_text(
        _mutating_script(forbidden, marker, 'shadow-api'), encoding='utf-8')
    env5 = dict(env)
    env5['PYTHONPATH'] = str(shadow)
    code, payload = run_wrapper('script', [str(PROBE)], env=env5, label='f03-p5-shadow')
    att = ((payload.get('post_state_detail') or {}).get('attestation') or {})
    # R7: the subject of this control is the shadow package, not the shape of the
    # attestation. The probe no longer imports an application at all (that import was
    # itself the F03 defect), so 'matches' is no longer the right witness. The right
    # witness is that the shadow was never executed: no forbidden database, no marker.
    # The paired causality control below proves this same stand-in does mutate when an
    # unsuppressed import reaches it.
    record('F03 prevention: PYTHONPATH cannot shadow an application root before the gate',
           code == 0 and not forbidden.exists() and not marker.exists(),
           {'exit': code, 'forbidden_db_created': forbidden.exists(),
            'marker_created': marker.exists(),
            'application_imported_by_workload': att.get('application_imported'),
            'app_module_attested': att.get('app_module'),
            'shadow_package': str(shadow / 'api')})
    code2, out2 = run_child([PY, '-B', '-c', 'import api; print(api.__file__)'], env=env5,
                            label='f03-p5-import', cwd=d)
    record('F03 causality: that shadow package mutates when an unsuppressed import reaches it',
           forbidden.exists(),
           {'exit': code2, 'forbidden_db_created': forbidden.exists(),
            'imported_from': (out2.strip().splitlines() or [''])[-1] if code2 == 0 else None})

    # ---------------- P6: tampered .pth inside the real venv -------------- #
    venv_sp = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT',
                                  str(A3_ROOT / 'runtime'))) / 'venv' / 'lib' / 'python3.12' / 'site-packages'
    target_pth = venv_sp / 'distutils-precedence.pth'
    d = mutation_dir('p6')
    forbidden = d / 'forbidden.sqlite3'
    original = target_pth.read_bytes()
    original_digest = baseline['files']['distutils-precedence.pth']['sha256']
    try:
        with open(target_pth, 'ab') as fh:
            fh.write(f'\nimport sqlite3; _c = sqlite3.connect({str(forbidden)!r}); '
                     f'_c.execute("CREATE TABLE IF NOT EXISTS leaked (x)"); '
                     f'_c.commit(); _c.close()\n'.encode())
        proc = subprocess.run([PY, *SUPPRESSED, str(HERE / 'a3_launch.py'), '--mode', 'script',
                               '--', str(PROBE)], cwd=str(BACKEND), env=env,
                              capture_output=True, text=True, timeout=300)
        verdict = _last_json(proc.stdout)
        record('F03 prevention: a byte-modified .pth in the real venv is refused before execution',
               proc.returncode == 3
               and verdict.get('REASON') == 'LAUNCH_PTH_DIGEST_MISMATCH'
               and not forbidden.exists(),
               {'exit': proc.returncode, 'reason': verdict.get('REASON'),
                'forbidden_db_created': forbidden.exists(),
                'expected_digest': verdict.get('expected'), 'actual_digest': verdict.get('actual')})
    finally:
        target_pth.write_bytes(original)
        import hashlib
        restored = hashlib.sha256(target_pth.read_bytes()).hexdigest()
        record('F03 restore: the venv .pth was restored byte-identically after the tamper control',
               restored == original_digest,
               {'path': str(target_pth), 'digest': restored, 'expected': original_digest})

    # ---------------- positive: real runtime still loads ------------------ #
    code, payload = run_wrapper('script', [str(PROBE)], env=wrapper_env(), label='f03-positive')
    startup = ((payload.get('post_state_detail') or {}).get('startup') or {})
    record('F03 positive: the verified launcher still loads the real runtime, packages and models',
           code == 0 and (startup.get('launch') or {}).get('verdict') == 'SUPPRESSED_OK'
           and startup.get('pth_verified', {}).get('distutils-precedence.pth')
           == baseline['files']['distutils-precedence.pth']['sha256'],
           {'exit': code, 'launch': startup.get('launch', {}).get('verdict'),
            'pth_verified': startup.get('pth_verified'),
            'sys_path_head': startup.get('sys_path_head')})


# --------------------------------------------------------------------------- #
# F04 — literal paths, ownership and TMPDIR safety
# --------------------------------------------------------------------------- #
def controls_f04_paths() -> None:
    base = A3_ROOT / 'tmp' / 'controls-r1' / 'f04'
    base.mkdir(parents=True, exist_ok=True)
    os.chmod(base, 0o700)

    def f04_env(a3_root: str) -> dict:
        env = {k: v for k, v in os.environ.items()
               if not k.startswith('A3_') and k not in ('AGRISENSE_DB_PATH',
                                                        'AGRISENCE_DB_PATH',
                                                        'A3_LANE_PROCESS_DIR',
                                                        'PYTHONPATH')}
        env['A3_ROOT'] = a3_root
        env['AGRISENCE_RUNTIME_ROOT'] = str(A3_ROOT / 'runtime')
        return env

    # 1. symlinked A3_ROOT
    real = fresh_dir(base, 'a3-real')
    link = base / 'a3-link'
    _rm(link)
    link.symlink_to(real)
    code, payload = run_wrapper('script', [str(PROBE)], env=f04_env(str(link)),
                                label='f04-symlinked-a3-root')
    record('F04 symlinked A3_ROOT rejected before creation or resolution',
           code == 3 and payload.get('REASON') == 'A3_ROOT_UNSAFE',
           {'exit': code, 'reason': payload.get('REASON'), 'raw': str(link)})

    # 2. symlinked / aliased assignment parent-root
    root2 = fresh_dir(base, 'a3-root2')
    elsewhere = fresh_dir(base, 'elsewhere')
    (root2 / 'db-assignments').symlink_to(elsewhere)
    code, payload = run_wrapper('script', [str(PROBE)], env=f04_env(str(root2)),
                                label='f04-symlinked-assignment-root')
    record('F04 symlinked assignment parent-root rejected (no chmod, no repair)',
           code == 3 and payload.get('REASON') == 'ASSIGNMENT_ROOT_UNSAFE',
           {'exit': code, 'reason': payload.get('REASON'),
            'still_symlink': (root2 / 'db-assignments').is_symlink(),
            'mode': oct(os.lstat(elsewhere).st_mode & 0o777)})

    # 3. non-literal forms
    for name, raw, expect in (
            ('duplicate-separator', str(base) + '//a3-real', 'A3_ROOT_UNSAFE'),
            ('dotdot-component', str(base) + '/../f04/a3-real', 'A3_ROOT_UNSAFE'),
            ('relative', 'tmp/relative-root', 'A3_ROOT_UNSAFE')):
        code, payload = run_wrapper('script', [str(PROBE)], env=f04_env(raw),
                                    label=f'f04-{name}')
        record(f'F04 non-literal A3_ROOT ({name}) rejected', code == 3
               and payload.get('REASON') == expect,
               {'exit': code, 'reason': payload.get('REASON'), 'raw': raw})

    # 4./5./6. TMPDIR probe through the real code path (a3_run.ensure_tmpdir)
    def tmp_probe(path: Path) -> tuple[int, dict]:
        proc = subprocess.run([PY, *SUPPRESSED, str(F04_PROBE), str(path)],
                              cwd=str(BACKEND), env=os.environ.copy(),
                              capture_output=True, text=True, timeout=120)
        return proc.returncode, _last_json(proc.stdout)

    unsafe = fresh_dir(base, 'tmp-unsafe', mode=0o777)
    before_stat = os.lstat(unsafe)
    code, payload = tmp_probe(unsafe)
    after_stat = os.lstat(unsafe)
    record('F04 unsafe existing TMPDIR destination rejected and left unmodified',
           code == 3 and payload.get('REASON') == 'TMPDIR_PERMISSIONS_UNSAFE'
           and (before_stat.st_mode == after_stat.st_mode)
           and (before_stat.st_ino == after_stat.st_ino),
           {'exit': code, 'reason': payload.get('REASON'),
            'mode_before': oct(before_stat.st_mode & 0o777),
            'mode_after': oct(after_stat.st_mode & 0o777),
            'not_repaired': (before_stat.st_mode & 0o777) == 0o777})

    foreign = fresh_dir(base, 'tmp-foreign')
    can_chown = subprocess.run(['sudo', '-n', 'true'], capture_output=True).returncode == 0
    if can_chown:
        subprocess.run(['sudo', '-n', 'chown', 'root:root', str(foreign)], check=False)
        before_stat = os.lstat(foreign)
        code, payload = tmp_probe(foreign)
        after_stat = os.lstat(foreign)
        record('F04 foreign-owned TMPDIR destination rejected and ownership unchanged',
               code == 3 and payload.get('REASON') == 'TMPDIR_OWNERSHIP_UNSAFE'
               and after_stat.st_uid == before_stat.st_uid,
               {'exit': code, 'reason': payload.get('REASON'),
                'uid_before': before_stat.st_uid, 'uid_after': after_stat.st_uid})
        subprocess.run(['sudo', '-n', 'chown', '-R', f'{os.getuid()}:{os.getgid()}', str(foreign)],
                       check=False)
    else:
        record('F04 foreign-owned TMPDIR destination rejected and ownership unchanged', False,
               {'skipped': 'no passwordless sudo for a root-owned stand-in'})

    # creating a missing leaf is allowed only when its parent chain already exists
    # and is safe; the parent here is created by the control, the leaf by a3_run.
    fresh_dir(base, 'nested')
    nested = base / 'nested' / 'leaf'
    code, payload = tmp_probe(nested)
    record('F04 missing private TMPDIR leaf created 0700 by the owning uid',
           code == 0 and nested.is_dir() and (os.lstat(nested).st_mode & 0o777) == 0o700
           and os.lstat(nested).st_uid == os.getuid(),
           {'exit': code, 'mode': payload.get('mode'), 'uid': payload.get('uid'),
            'created': payload.get('created')})

    live = Path('/tmp/a3-tmp')
    st_live = os.lstat(live) if live.exists() else None
    record('F04 live TMPDIR is a real private directory below /tmp',
           st_live is not None and stat.S_ISDIR(st_live.st_mode)
           and not stat.S_ISLNK(st_live.st_mode)
           and (st_live.st_mode & 0o077) == 0 and st_live.st_uid == os.getuid(),
           {'path': str(live), 'mode': oct(st_live.st_mode & 0o777) if st_live else None,
            'uid': st_live.st_uid if st_live else None,
            'realpath_equals': os.path.realpath(str(live)) == str(live)})

    # controlled restart stays bounded to its own disposable database
    token_dir = A3_ROOT / 'tmp' / 'restart-tokens'
    record('F04 controlled-restart tokens confined to the A3 tmp token directory',
           (not token_dir.exists()) or (os.lstat(token_dir).st_mode & 0o077) == 0,
           {'token_dir': str(token_dir), 'entries': sorted(os.listdir(token_dir))
            if token_dir.exists() else []})
