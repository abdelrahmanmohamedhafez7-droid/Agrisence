"""Verify that imported upstream Rules and Cucumber source files remain unchanged."""
import json
import hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
metadata=json.loads((root/'SOURCE_INTEGRITY.json').read_text(encoding='utf-8'))
failed=[]
checked=0
derived_skipped=0
for item in metadata['original_files']:
    p=root/item['path']
    # Old source manifest references Python 3.13 .pyc bytecode that is intentionally
    # not shipped in the ZIP and is not reproducible on Python 3.11.
    # Only skip derived .pyc; verify every immutable source/config/model byte.
    if p.suffix == '.pyc':
        derived_skipped += 1
        continue
    checked += 1
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=item['sha256']:
        failed.append(item['path'])
print('source_files_checked',checked,'derived_pyc_skipped',derived_skipped)
if failed:
    raise SystemExit('SOURCE INTEGRITY FAILURE: '+', '.join(failed))
print('All supplied upstream files match their source fingerprints.')
