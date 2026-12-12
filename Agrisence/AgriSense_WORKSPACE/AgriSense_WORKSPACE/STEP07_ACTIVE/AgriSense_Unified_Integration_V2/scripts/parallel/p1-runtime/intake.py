#!/usr/bin/env python3
"""CP02-A: acquire pinned inputs into an existing private, real prefix."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tarfile


FLOOR = 15 * 1024**3
CACHE = 350_000_000
SYSROOT = ('debian_wheezy_amd64-sysroot', 'usr', 'include')
REQUIRED = {'X11/Xlib.h', 'X11/extensions/Xext.h', 'xcb/xcb.h'}


def private(path):
    info = path.lstat()
    if path.resolve() != path or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f'not a real owner-private directory: {path}')


def digest(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data, 'sha256').hexdigest()


def inspect(path, chromium):
    headers, licenses = {}, []
    with tarfile.open(path, 'r|gz') as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            if name.is_absolute() or '..' in name.parts or not (member.isdir() or member.isfile() or member.issym() or member.islnk()):
                raise ValueError(f'unsafe archive member: {name}')
            if member.issym() or member.islnk():
                link = PurePosixPath(member.linkname)
                depth = len(name.parts) - 1 if member.issym() else 0
                for part in link.parts:
                    depth += -1 if part == '..' else 1
                    if depth < 1:
                        raise ValueError(f'link escapes source root: {name}')
                if link.is_absolute():
                    raise ValueError(f'absolute link: {name}')
            if member.isfile() and len(name.parts) <= 3 and name.name.upper().startswith(('LICENSE', 'COPYING', 'COPYRIGHT')) and len(licenses) < 25:
                licenses.append(str(name))
            if chromium and name.parts[3:6] == SYSROOT and name.parts[6:7] in [('X11',), ('xcb',)]:
                key = '/'.join(name.parts[6:])
                if member.isdir():
                    continue
                if not member.isfile() or key in headers:
                    raise ValueError(f'unexpected header member: {name}')
                if key in REQUIRED:
                    body = archive.extractfile(member).read()
                    if not body or b'#' not in body:
                        raise ValueError(f'invalid header: {name}')
                    headers[key] = hashlib.sha256(body).hexdigest()
                else:
                    headers[key] = None
    if chromium and not REQUIRED <= headers.keys():
        raise ValueError(f'missing headers: {sorted(REQUIRED - headers.keys())}')
    return dict(license_members=licenses, header_file_count=len(headers), required_headers={k: headers[k] for k in sorted(REQUIRED) if k in headers})


def acquire(item, prefix, *, floor=FLOOR):
    name = item['name']
    result = {k: item[k] for k in ('name', 'url', 'version_or_ref', 'expected_sha256', 'distribution', 'extraction')}
    result.update(status='BLOCKED', acquisition_exit=None)
    try:
        if Path(name).name != name or not name.endswith('.tar.gz') or not item['url'].startswith('https://codeload.github.com/'):
            raise ValueError('invalid acquisition record')
        dst = (prefix if name.startswith('cpython-') else prefix / 'src') / name
        tmp = dst.with_suffix('.gz.part')
        for path in (dst, tmp):
            if path.exists() or path.is_symlink():
                st = path.lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
                    raise ValueError(f'unsafe cache entry: {path.name}')
        if dst.exists() or tmp.exists() and digest(tmp) == item['expected_sha256']:
            source = dst if dst.exists() else tmp
            result['acquisition'] = 'reused cached bytes'
        else:
            if shutil.disk_usage(prefix).free < floor:
                raise ValueError(f'free space below acquisition floor: {floor} bytes')
            proc = subprocess.run(['curl', '-fLsS', '--max-time', '90', '--max-filesize', str(CACHE), item['url'], '-o', str(tmp)], capture_output=True, text=True, timeout=95)
            result.update(acquisition='new download', acquisition_exit=proc.returncode)
            if proc.returncode:
                raise ValueError(proc.stderr.strip())
            source = tmp
        result.update(actual_sha256=digest(source), actual_bytes=source.stat().st_size)
        if item.get('actual_bytes') is not None and result['actual_bytes'] != item['actual_bytes']:
            raise ValueError('archive byte count mismatch; not promoted')
        if result['actual_sha256'] != item['expected_sha256']:
            raise ValueError('archive SHA-256 mismatch; not promoted')
        result.update(inspect(source, name == 'chromium-net.tar.gz'))
        if source == tmp:
            tmp.rename(dst)
        result.update(status='VERIFIED', cache_path=str(dst))
    except (OSError, ValueError, tarfile.TarError, subprocess.TimeoutExpired) as exc:
        result['error'] = str(exc)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('prefix', type=Path)
    ap.add_argument('ledger', type=Path)
    args = ap.parse_args()
    os.umask(0o077)
    private(args.prefix)
    repo = Path(__file__).resolve().parent
    while not (repo / '.git').exists() and repo != repo.parent:
        repo = repo.parent
    if repo in args.prefix.parents or args.prefix == repo:
        ap.error('cache must be outside the checkout')
    (args.prefix / 'src').mkdir(mode=0o700, exist_ok=True)
    private(args.prefix / 'src')
    chromium, *rest = sorted(json.loads(args.ledger.read_bytes())['archives'], key=lambda x: x['name'] != 'chromium-net.tar.gz')
    results = [acquire(chromium, args.prefix)]
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results.extend(pool.map(lambda x: acquire(x, args.prefix), rest))
    print(json.dumps(results, indent=2))
    return 0 if all(x['status'] == 'VERIFIED' for x in results) else 11


if __name__ == '__main__':
    raise SystemExit(main())
