import os, pathlib, shutil, subprocess
R = os.environ['R']
ENV = {'LD_LIBRARY_PATH': R + '/sqlite-install/lib', 'PATH': '/usr/bin:/bin'}
CASES = [
 ('B1 event_id from command identity', 'f03_domain',
  [("return 'f03-' + hashlib.sha256(command_id.encode()).hexdigest()[:32]",
    "return 'f03-' + hashlib.sha256(os.urandom(8)).hexdigest()[:32]")]),
 ('B2 link intent recorded before send', 'f03_domain',
  [("        self.links.record_intent(command_id=command.command_id,\n                                 resource_key=command.resource_key,\n                                 event_id=event_id, now_utc=now_utc)\n        self.calls.append({'command_id': command.command_id, 'event_id': event_id,\n                           'attempt_no': attempt_no})",
    "        self.calls.append({'command_id': command.command_id, 'event_id': event_id,\n                           'attempt_no': attempt_no})")]),
 ('B3 domain refusal becomes DispatchFailure', 'f03_domain',
  [("    return DispatchFailure(f'domain refused: {exc}')", "    return None")]),
 ('B4 window lane separation', 'f03_domain',
  [("        if self.window not in ('a', 'b'):", "        if False:")]),
 ('B5 window resource key includes lane', 'f03_domain',
  [("        return f'{WINDOW_PREFIX}{_compact([self.farm, self.plot, self.window])}'",
    "        return f'{WINDOW_PREFIX}{_compact([self.farm, self.plot])}'")]),
 ('B6 dispatch history prose', 'f03_outbox',
  [("         reason_code, history))", "         history if history is not None else reason_code, history))")]),
]
killed = survived = 0
for name, mod, pairs in CASES:
    p = pathlib.Path('iot') / f'{mod}.py'
    orig = p.read_text(); m = orig; ok = True
    for old, new in pairs:
        if old not in m:
            print(f'  {name}: NO ANCHOR'); ok = False; break
        m = m.replace(old, new, 1)
    if not ok: continue
    shutil.copy(p, '/tmp/_bak.py'); p.write_text(m)
    r = subprocess.run([R+'/venv/bin/python','-m','pytest','tests/test_f03_cp03_connected.py',
                        '-q','--no-header','-p','no:cacheprovider'],
                       capture_output=True, text=True, env=ENV)
    shutil.copy('/tmp/_bak.py', p)
    t = [l for l in r.stdout.splitlines() if 'passed' in l or 'failed' in l]
    died = r.returncode != 0
    killed += died; survived += (not died)
    print(f'  {name}: {"KILLED" if died else "SURVIVED"}  [{t[-1] if t else "?"}]')
print(f'  ==> {killed} KILLED / {survived} SURVIVED')
