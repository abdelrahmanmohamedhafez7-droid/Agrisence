import hashlib,json,os,re,sys,xml.etree.ElementTree as E
from pathlib import Path
nodes,junit,log,precheck,out=map(Path,sys.argv[1:]); issues=[]
selectors=nodes.read_text().splitlines(); text=log.read_text(errors='replace')
report_lines=[s.removeprefix('ISOLATION_CHILD_REPORT=') for s in text.splitlines() if s.startswith('ISOLATION_CHILD_REPORT=')]
if len(report_lines)!=1: issues.append(f'child report count {len(report_lines)}')
else:
 try:
  report=json.loads(report_lines[0]); (out/'child-attestation.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
  if report.get('status')!='PASS':issues.append('child report status not PASS')
 except ValueError:issues.append('child report JSON invalid')
if 'ISOLATION_CHILD_STATUS=PASS' not in text:issues.append('parent isolation validation not PASS')
try:
 root=E.parse(junit).getroot(); cases=list(root.iter('testcase'))
 counts={x:sum(any(c.tag==x for c in t) for t in cases) for x in ('failure','error','skipped')}
 passing=sum(not any(c.tag in ('failure','error','skipped') for c in t) for t in cases)
 present={(t.get('classname','').split('.')[-1],t.get('name','').split('[')[0]) for t in cases}
 missing=[]
 for sel in selectors:
  file,*method=sel.split('::'); suite=Path(file).stem
  if method:
   if (suite,method[-1]) not in present:missing.append(sel)
  elif not any(s==suite for s,n in present):missing.append(sel)
 print('COLLECTED_TESTCASES='+str(len(cases))); print('PASSED='+str(passing))
 for k,v in counts.items(): print(k.upper()+'S='+str(v))
 print('SELECTORS='+str(len(selectors))); print('MISSING_SELECTOR_COUNT='+str(len(missing)))
 for m in missing: print('MISSING_SELECTOR='+m)
 if missing:issues.append('missing required selector coverage')
 if any(counts.values()):issues.append('junit contains failures errors or skips')
except (OSError,E.ParseError) as exc: issues.append('JUnit missing or invalid: '+str(exc))
for suffix in ('','-wal','-shm','-journal'):
 p=Path('data/agrisense_state.sqlite3'+suffix); exists=os.path.lexists(p)
 print('POST_DEFAULT_DB_'+('PRESENT' if exists else 'ABSENT')+'='+str(p))
 if exists:issues.append('default database or sidecar present')
for line in precheck.read_text().splitlines():
 if not line.startswith('PROTECTED_SHA256=PASS '):continue
 _,path,expected=line.split();p=Path(path)
 if not p.is_file(): issues.append('protected file missing '+path);continue
 actual=hashlib.sha256(p.read_bytes()).hexdigest();print(f'POST_PROTECTED_SHA256={path} {actual}')
 if actual!=expected:issues.append('protected identity mismatch '+path)
warning_matches=re.findall(r'(\d+) warnings?',text)
print('WARNINGS='+ (warning_matches[-1] if warning_matches else '0_OR_NOT_REPORTED'))
for issue in issues: print('POSTCHECK_ISSUE='+issue)
print('POSTCHECK_STATUS='+('FAIL' if issues else 'PASS'))
raise SystemExit(1 if issues else 0)
