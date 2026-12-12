"""Acquire lock-derived wheels privately, then install exact named pins.

Pip receives only ``distribution==version --hash=sha256:...`` requirement
lines.  The locked URLs are acquisition provenance; installation is offline
and resolves solely from a private, verified ``--find-links`` wheelhouse.
"""
from email import policy
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

ORIGIN = 'files.pythonhosted.org'
ACQUISITION_RETRIES = 1
ACQUISITION_TIMEOUT_SECONDS = 60
INSTALL_TIMEOUT_SECONDS = 600
TAG_PROBE_TIMEOUT_SECONDS = 30
MAX_REDIRECTS = 3
MAX_WHEEL_BYTES = 2 * 1024**3
MAX_UNPACKED_BYTES = 16 * 1024**3
MAX_WHEEL_MEMBERS = 250_000
MAX_METADATA_BYTES = 4 * 1024**2
CHUNK_BYTES = 1024**2

_PIN = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9.!+_-]*)$')
_SHA256 = re.compile(r'^[0-9a-f]{64}$')
_FILENAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._+!-]{0,254}\.whl$')
_REQUIREMENT = re.compile(
    r'^[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9][A-Za-z0-9.!+_-]* '
    r'--hash=sha256:[0-9a-f]{64}$')


class WheelError(ValueError):
    """A candidate, archive, wheelhouse, or install step violated its contract."""


def canonicalize_name(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def _origin(url, *, acquisition=False, filename=None):
    if not isinstance(url, str) or not url or any(ord(ch) < 0x20 for ch in url):
        raise WheelError('invalid wheel URL')
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise WheelError('invalid wheel URL authority') from exc
    if (parts.scheme != 'https' or parts.netloc != ORIGIN or parts.hostname != ORIGIN
            or parts.username is not None or parts.password is not None or port is not None
            or parts.query or parts.fragment):
        raise WheelError('unapproved wheel origin or URL components')
    if not parts.path.startswith('/') or parts.path.startswith('//') or '\\' in parts.path:
        raise WheelError('unsafe wheel URL path')
    raw_parts = parts.path.split('/')[1:]
    if not raw_parts or any(not part for part in raw_parts):
        raise WheelError('unsafe wheel URL path')
    decoded = []
    for part in raw_parts:
        try:
            value = unquote(part, errors='strict')
        except UnicodeDecodeError as exc:
            raise WheelError('invalid escaped wheel URL path') from exc
        if value in ('.', '..') or '/' in value or '\\' in value or '\x00' in value:
            raise WheelError('unsafe wheel URL path')
        decoded.append(value)
    if acquisition and (len(decoded) < 3 or decoded[0] != 'packages'):
        raise WheelError('wheel URL is not an approved files.pythonhosted.org package path')
    if filename is not None and decoded[-1] != filename:
        raise WheelError('wheel URL filename does not match the locked candidate')
    return f'{parts.scheme}://{parts.netloc}'


def validate_redirect(source_url, target_url, *, filename=None):
    """Accept only HTTPS redirects that remain on the approved wheel origin."""
    source = _origin(source_url, acquisition=True)
    target = _origin(target_url, acquisition=True, filename=filename)
    if source != target:
        raise WheelError('wheel redirect left the approved origin')
    return target


def validate_redirect_chain(chain, *, maximum=MAX_REDIRECTS):
    if len(chain) > maximum:
        raise WheelError('wheel redirect limit exceeded')
    for item in chain:
        validate_redirect(item['from'], item['to'], filename=item.get('filename'))
    return True


def parse_candidate(record):
    """Validate and normalize one immutable lock-derived candidate mapping."""
    if not isinstance(record, dict):
        raise WheelError('wheel candidate must be a mapping')
    pin = record.get('pin')
    match = _PIN.fullmatch(pin) if isinstance(pin, str) else None
    if not match:
        raise WheelError('candidate must be an exact distribution==version pin')
    name, version = match.groups()
    filename = record.get('filename')
    if (not isinstance(filename, str) or not _FILENAME.fullmatch(filename)
            or '/' in filename or '\\' in filename or filename in ('.whl', '..whl')):
        raise WheelError('unsafe wheel candidate filename')
    digest = record.get('sha256')
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise WheelError('candidate has an invalid SHA-256 pin')
    url = record.get('url')
    _origin(url, acquisition=True, filename=filename)
    expected_bytes = record.get('bytes', record.get('expected_bytes'))
    if expected_bytes is not None and (
            type(expected_bytes) is not int or expected_bytes <= 0 or expected_bytes > MAX_WHEEL_BYTES):
        raise WheelError('candidate has an invalid or over-limit byte count')
    expected_bytes_source = record.get('expected_bytes_source')
    if expected_bytes is None:
        if expected_bytes_source is not None:
            raise WheelError('candidate has a size source but no expected byte count')
    else:
        if expected_bytes_source is None:
            expected_bytes_source = 'candidate_record'
        if expected_bytes_source not in (
                'candidate_record',
                'RECOVERY_INPUT_LOCK.json#build_tool_wheel_candidates',
                'RECOVERY_INPUT_LOCK.json#packages',
                'CP06-R1/evidence/broker-input-check.txt'):
            raise WheelError('candidate expected byte count has an unrecognized provenance')
    historical_equivalence = record.get('historical_archive_equivalence')
    if historical_equivalence is not None and (
            not isinstance(historical_equivalence, str) or len(historical_equivalence) > 500):
        raise WheelError('candidate historical provenance note is invalid')
    supplied_name = record.get('name')
    supplied_version = record.get('version')
    if supplied_name is not None and canonicalize_name(supplied_name) != canonicalize_name(name):
        raise WheelError('candidate name disagrees with its exact pin')
    if supplied_version is not None and supplied_version != version:
        raise WheelError('candidate version disagrees with its exact pin')
    return {
        'pin': pin,
        'name': name,
        'canonical_name': canonicalize_name(name),
        'version': version,
        'url': url,
        'origin': f'https://{ORIGIN}',
        'filename': filename,
        'sha256': digest,
        'expected_bytes': expected_bytes,
        'expected_bytes_source': expected_bytes_source,
        'historical_archive_equivalence': historical_equivalence,
    }


def requirement_line(candidate):
    item = candidate if 'canonical_name' in candidate else parse_candidate(candidate)
    return f"{item['pin']} --hash=sha256:{item['sha256']}"


def requirements_bytes(candidates):
    return ''.join(requirement_line(item) + '\n' for item in candidates).encode('ascii')


def validate_requirement_text(text):
    if isinstance(text, bytes):
        try:
            text = text.decode('ascii')
        except UnicodeDecodeError as exc:
            raise WheelError('non-ASCII wheel requirements') from exc
    lines = text.splitlines()
    if not lines or any(not _REQUIREMENT.fullmatch(line) for line in lines):
        raise WheelError('requirements must contain only exact named pins and SHA-256 hashes')
    if len(lines) != len(set(lines)):
        raise WheelError('duplicate pinned wheel requirement')
    return lines


def build_install_argv(python, wheelhouse, requirement_file, *, reinstall=False):
    argv = [
        str(python), '-IB', '-m', 'pip', '--isolated', 'install',
        '--disable-pip-version-check', '--no-cache-dir', '--no-index', '--no-deps',
        '--require-hashes', '--only-binary=:all:', '--retries', str(ACQUISITION_RETRIES),
        '--timeout', str(ACQUISITION_TIMEOUT_SECONDS), '--find-links', str(wheelhouse),
    ]
    if reinstall:
        argv.append('--force-reinstall')
    argv.extend(('-r', str(requirement_file)))
    return argv


def validate_install_policy(argv, requirement_text, wheelhouse):
    """Fail closed if pip loses isolation, hash enforcement, or the private source."""
    args = list(map(str, argv))
    required = (
        '--isolated', 'install', '--disable-pip-version-check', '--no-cache-dir',
        '--no-index', '--no-deps', '--require-hashes', '--only-binary=:all:',
        '--retries', str(ACQUISITION_RETRIES), '--timeout', str(ACQUISITION_TIMEOUT_SECONDS),
        '--find-links',
    )
    missing = [flag for flag in required if flag not in args]
    if missing:
        raise WheelError('pip install is missing required flags: ' + ', '.join(missing))
    validate_requirement_text(requirement_text)
    if args.count('--find-links') != 1:
        raise WheelError('pip install must have exactly one private --find-links wheelhouse')
    index = args.index('--find-links')
    if index + 1 >= len(args) or args[index + 1] != str(wheelhouse):
        raise WheelError('pip --find-links does not name the verified private wheelhouse')
    if args.count('-r') != 1 or args[-2] != '-r':
        raise WheelError('pip install must read only the generated named-pin requirements file')
    if any('://' in arg or arg.startswith('file:') or arg.lower().endswith('.whl') for arg in args):
        raise WheelError('pip command contains a direct URL or wheel-path requirement')
    if '--index-url' in args or '--extra-index-url' in args or '--find-links=' in args:
        raise WheelError('pip install contains an unapproved package source option')
    return True


def assert_private_directory(path):
    path = Path(path)
    try:
        st = path.lstat()
    except OSError as exc:
        raise WheelError(f'missing private directory: {path}') from exc
    if (path.resolve() != path or not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
            or stat.S_IMODE(st.st_mode) != 0o700):
        raise WheelError(f'unsafe wheelhouse/target directory: {path}')
    return path


def _assert_private_file(path, parent, *, mode=0o600):
    path, parent = Path(path), Path(parent)
    try:
        st = path.lstat()
    except OSError as exc:
        raise WheelError(f'missing private wheelhouse file: {path.name}') from exc
    if (path.parent != parent or path.resolve() != path or not stat.S_ISREG(st.st_mode)
            or st.st_uid != os.getuid() or st.st_nlink != 1 or stat.S_IMODE(st.st_mode) != mode):
        raise WheelError(f'unsafe private wheelhouse file: {path.name}')
    return st


def verify_wheelhouse_contents(wheelhouse, expected_names):
    wheelhouse = assert_private_directory(wheelhouse)
    expected = set(expected_names)
    if not expected or any(Path(name).name != name or name in ('', '.', '..') for name in expected):
        raise WheelError('invalid expected wheelhouse filenames')
    actual = {path.name for path in wheelhouse.iterdir()}
    if actual != expected:
        raise WheelError(f'wheelhouse candidate set mismatch: expected {sorted(expected)}, found {sorted(actual)}')
    for name in expected:
        _assert_private_file(wheelhouse / name, wheelhouse)
    return sorted(actual)


def _check_storage(target_root, min_free_bytes, next_bytes=0):
    target_root = assert_private_directory(target_root)
    try:
        free = shutil.disk_usage(target_root).free
    except OSError as exc:
        raise WheelError(f'cannot measure wheel staging storage: {exc}') from exc
    required = min_free_bytes + next_bytes
    if free < required:
        raise WheelError(f'insufficient storage for verified wheel staging: {free} available, {required} required')
    return free


def _safe_zip_member(name, is_directory):
    if (not isinstance(name, str) or not name or name.startswith('/') or '\\' in name
            or '\x00' in name or re.match(r'^[A-Za-z]:', name)):
        raise WheelError(f'unsafe wheel archive path: {name!r}')
    trimmed = name[:-1] if is_directory and name.endswith('/') else name
    # PurePosixPath normalizes empty and dot components (for example ``a/./b``),
    # so validate the raw archive spelling before constructing a path.
    components = trimmed.split('/')
    if not trimmed or any(part in ('', '.', '..') for part in components):
        raise WheelError(f'unsafe wheel archive path: {name!r}')
    path = PurePosixPath(trimmed)
    if path.is_absolute() or not path.parts:
        raise WheelError(f'unsafe wheel archive path: {name!r}')
    return path


def _expand_tag(tag):
    if not isinstance(tag, str) or not re.fullmatch(r'[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+', tag):
        raise WheelError(f'invalid wheel compatibility tag: {tag!r}')
    python_tag, abi_tag, platform_tag = tag.split('-', 2)
    return {
        f'{py}-{abi}-{plat}'
        for py in python_tag.split('.')
        for abi in abi_tag.split('.')
        for plat in platform_tag.split('.')
    }


def _filename_tags(filename):
    stem = filename[:-4]
    pieces = stem.rsplit('-', 3)
    if len(pieces) != 4 or not pieces[0]:
        raise WheelError('wheel filename has no valid PEP 425 tag triple')
    return _expand_tag('-'.join(pieces[1:]))


def inspect_wheel(path, candidate):
    """Check a wheel's archive safety, metadata identity, and declared tags."""
    candidate = candidate if 'canonical_name' in candidate else parse_candidate(candidate)
    path = Path(path)
    try:
        with zipfile.ZipFile(path, 'r') as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_WHEEL_MEMBERS:
                raise WheelError('wheel archive has an invalid member count')
            seen = set()
            unpacked = 0
            metadata_paths = []
            wheel_paths = []
            roots = set()
            for info in infos:
                name = info.filename
                if name in seen:
                    raise WheelError(f'duplicate wheel archive member: {name!r}')
                seen.add(name)
                _safe_zip_member(name, info.is_dir())
                mode = (info.external_attr >> 16) & 0xFFFF
                file_type = stat.S_IFMT(mode)
                if file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise WheelError(f'wheel archive contains a non-regular member: {name!r}')
                if info.flag_bits & 0x1:
                    raise WheelError(f'encrypted wheel member is forbidden: {name!r}')
                unpacked += info.file_size
                if unpacked > MAX_UNPACKED_BYTES:
                    raise WheelError('wheel archive exceeds the unpacked-size bound')
                parts = PurePosixPath(name).parts
                if len(parts) >= 2 and parts[0].endswith('.dist-info'):
                    roots.add(parts[0])
                    if parts[1] == 'METADATA' and len(parts) == 2:
                        metadata_paths.append(name)
                    if parts[1] == 'WHEEL' and len(parts) == 2:
                        wheel_paths.append(name)
            if len(roots) != 1 or len(metadata_paths) != 1 or len(wheel_paths) != 1:
                raise WheelError('wheel must contain one matching dist-info/METADATA and WHEEL pair')
            metadata_info = archive.getinfo(metadata_paths[0])
            wheel_info = archive.getinfo(wheel_paths[0])
            if max(metadata_info.file_size, wheel_info.file_size) > MAX_METADATA_BYTES:
                raise WheelError('wheel metadata exceeds the configured bound')
            metadata = BytesParser(policy=policy.default).parsebytes(archive.read(metadata_info))
            wheel_meta = BytesParser(policy=policy.default).parsebytes(archive.read(wheel_info))
            name = metadata.get('Name')
            version = metadata.get('Version')
            if not name or canonicalize_name(name) != candidate['canonical_name']:
                raise WheelError('wheel METADATA name does not match the exact pinned distribution')
            if version != candidate['version']:
                raise WheelError('wheel METADATA version does not match the exact pin')
            raw_tags = wheel_meta.get_all('Tag', [])
            tags = set()
            for value in raw_tags:
                tags.update(_expand_tag(value.strip()))
            if not tags:
                raise WheelError('wheel WHEEL metadata contains no compatibility tags')
            file_tags = _filename_tags(candidate['filename'])
            if not (tags & file_tags):
                raise WheelError('wheel filename tags disagree with WHEEL metadata')
            return {
                'metadata_name': name,
                'canonical_name': candidate['canonical_name'],
                'metadata_version': version,
                'dist_info': next(iter(roots)),
                'wheel_tags': sorted(tags),
                'filename_tags': sorted(file_tags),
                'archive_members': len(infos),
                'unpacked_bytes': unpacked,
            }
    except WheelError:
        raise
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as exc:
        raise WheelError(f'invalid wheel archive: {exc}') from exc


def probe_target_tags(python, runner):
    code = (
        'import json,sys; from pip._vendor.packaging.tags import sys_tags; '
        'print(json.dumps({"implementation":sys.implementation.name,"version":list(sys.version_info[:3]),'
        '"tags":sorted(map(str,sys_tags()))}))'
    )
    try:
        output = runner([str(python), '-IB', '-c', code], TAG_PROBE_TIMEOUT_SECONDS)
        if isinstance(output, str):
            output = output.encode('utf-8')
        result = json.loads(output)
    except WheelError:
        raise
    except Exception as exc:
        raise WheelError(f'cannot probe target interpreter wheel tags: {exc}') from exc
    if result.get('implementation') != 'cpython' or not result.get('tags'):
        raise WheelError('target interpreter returned no compatible CPython tags')
    return {'implementation': result['implementation'], 'version': result['version'], 'tags': set(result['tags'])}


def verify_wheel_compatible(candidate, metadata, target_tags):
    expected = set(metadata['wheel_tags']) & set(target_tags)
    if not expected:
        raise WheelError(f'incompatible wheel tag for target interpreter: {candidate["filename"]}')
    return sorted(expected)


def hash_file(path):
    digest = hashlib.sha256()
    total = 0
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(CHUNK_BYTES), b''):
            digest.update(block)
            total += len(block)
    return total, digest.hexdigest()


def verify_wheel_bytes(path, candidate, *, wheelhouse=None):
    candidate = candidate if 'canonical_name' in candidate else parse_candidate(candidate)
    path = Path(path)
    if wheelhouse is None:
        if path.is_symlink() or not path.is_file():
            raise WheelError('wheel candidate is not a regular file')
    else:
        _assert_private_file(path, wheelhouse)
    size = path.stat().st_size
    if size <= 0 or size > MAX_WHEEL_BYTES:
        raise WheelError('wheel archive size is outside the configured bound')
    if candidate['expected_bytes'] is not None and size != candidate['expected_bytes']:
        raise WheelError(f'wheel byte count mismatch: expected {candidate["expected_bytes"]}, observed {size}')
    actual_size, digest = hash_file(path)
    if actual_size != size or digest != candidate['sha256']:
        raise WheelError(f'SHA-256 mismatch for {candidate["filename"]}: {digest}')
    return {'bytes': size, 'sha256': digest}


class _BoundedRedirectHandler(HTTPRedirectHandler):
    def __init__(self, chain, filename):
        super().__init__()
        self.chain = chain
        self.filename = filename

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if len(self.chain) >= MAX_REDIRECTS:
            raise WheelError('wheel redirect limit exceeded')
        validate_redirect(req.full_url, newurl, filename=self.filename)
        self.chain.append({'from': req.full_url, 'to': newurl, 'status': int(code), 'filename': self.filename})
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_wheel(candidate, wheelhouse, target_root, *, min_free_bytes=0):
    """Download one pinned candidate into an owner-private wheelhouse file."""
    candidate = candidate if 'canonical_name' in candidate else parse_candidate(candidate)
    wheelhouse = assert_private_directory(wheelhouse)
    target_root = assert_private_directory(target_root)
    target = wheelhouse / candidate['filename']
    part = wheelhouse / (candidate['filename'] + '.part')
    attempts = 0
    last_error = None
    for attempt in range(ACQUISITION_RETRIES + 1):
        attempts = attempt + 1
        chain = []
        fd = None
        try:
            if target.exists() or target.is_symlink() or part.exists() or part.is_symlink():
                raise WheelError('wheelhouse target unexpectedly exists before acquisition')
            _check_storage(target_root, min_free_bytes, candidate['expected_bytes'] or 1)
            opener = build_opener(_BoundedRedirectHandler(chain, candidate['filename']))
            request = Request(candidate['url'], headers={
                'User-Agent': 'p1-verified-wheel/1',
                'Accept': 'application/octet-stream',
                'Accept-Encoding': 'identity',
            })
            with opener.open(request, timeout=ACQUISITION_TIMEOUT_SECONDS) as response:
                final_url = response.geturl()
                validate_redirect(candidate['url'], final_url, filename=candidate['filename'])
                status = getattr(response, 'status', 200)
                if status != 200:
                    raise WheelError(f'wheel acquisition returned HTTP {status}')
                length_header = response.headers.get('Content-Length')
                if length_header is not None:
                    try:
                        declared = int(length_header)
                    except (TypeError, ValueError) as exc:
                        raise WheelError('invalid wheel Content-Length') from exc
                    if declared <= 0 or declared > MAX_WHEEL_BYTES:
                        raise WheelError('wheel Content-Length exceeds configured bound')
                    if candidate['expected_bytes'] is not None and declared != candidate['expected_bytes']:
                        raise WheelError('wheel Content-Length differs from the locked byte count')
                else:
                    declared = candidate['expected_bytes']
                    if declared is None:
                        raise WheelError('wheel response has no Content-Length and the candidate has no locked byte count')
                _check_storage(target_root, min_free_bytes, declared)
                fd = os.open(part, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
                digest = hashlib.sha256()
                count = 0
                next_space_check = CHUNK_BYTES
                with os.fdopen(fd, 'wb') as output:
                    fd = None
                    while True:
                        block = response.read(CHUNK_BYTES)
                        if not block:
                            break
                        count += len(block)
                        if count > MAX_WHEEL_BYTES:
                            raise WheelError('wheel download exceeds configured bound')
                        if candidate['expected_bytes'] is not None and count > candidate['expected_bytes']:
                            raise WheelError('wheel download exceeds locked byte count')
                        digest.update(block)
                        output.write(block)
                        if count >= next_space_check:
                            _check_storage(target_root, min_free_bytes, 0)
                            next_space_check = count + CHUNK_BYTES
                    output.flush()
                    os.fsync(output.fileno())
                if count != declared:
                    raise WheelError('wheel download byte count differs from its recorded size')
                if count <= 0 or (candidate['expected_bytes'] is not None and count != candidate['expected_bytes']):
                    raise WheelError('wheel download byte count differs from locked candidate')
                actual = digest.hexdigest()
                if actual != candidate['sha256']:
                    raise WheelError(f'SHA-256 mismatch for {candidate["filename"]}: {actual}')
            os.replace(part, target)
            _assert_private_file(target, wheelhouse)
            validate_redirect_chain(chain)
            return {
                'requested_url': candidate['url'],
                'final_url': final_url,
                'redirect_chain': chain,
                'attempts': attempts,
                'status': 'HASH_AND_SIZE_VERIFIED',
                'declared_bytes': declared,
                'size_source': candidate['expected_bytes_source'] if candidate['expected_bytes'] is not None else 'HTTPS_Content-Length',
                'actual_bytes': count,
                'actual_sha256': actual,
            }
        except WheelError:
            if part.exists() and not part.is_symlink():
                part.unlink()
            if fd is not None:
                os.close(fd)
            raise
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if part.exists() and not part.is_symlink():
                part.unlink()
            if fd is not None:
                os.close(fd)
            if attempt >= ACQUISITION_RETRIES:
                raise WheelError(f'bounded wheel acquisition failed: {type(exc).__name__}: {exc}') from exc
    raise WheelError(f'bounded wheel acquisition failed: {last_error}')


def requirements_text(candidates):
    try:
        return requirements_bytes(candidates).decode('ascii')
    except (UnicodeDecodeError, UnicodeEncodeError) as exc:
        raise WheelError('candidate pins are not ASCII') from exc


def _target_inventory(python, runner):
    code = r'''import importlib.metadata as m,json
rows=[]
for d in m.distributions():
 name=d.metadata.get('Name')
 if not name: continue
 direct=d.read_text('direct_url.json')
 rows.append({'name':name,'version':d.version,'direct_url':json.loads(direct) if direct else None})
print(json.dumps(rows,sort_keys=True))'''
    output = runner([str(python), '-IB', '-c', code], TAG_PROBE_TIMEOUT_SECONDS)
    if isinstance(output, str):
        output = output.encode('utf-8')
    try:
        rows = json.loads(output)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WheelError(f'target interpreter returned invalid distribution inventory: {exc}') from exc
    if not isinstance(rows, list):
        raise WheelError('target interpreter distribution inventory is not a list')
    return rows


def validate_installed_pins(distribution_rows, candidates):
    results = []
    for raw in candidates:
        candidate = raw if 'canonical_name' in raw else parse_candidate(raw)
        matches = [row for row in distribution_rows
                   if canonicalize_name(row.get('name', '')) == candidate['canonical_name']]
        if len(matches) != 1:
            raise WheelError(f'installed distribution count is not one for {candidate["pin"]}: {len(matches)}')
        row = matches[0]
        if row.get('version') != candidate['version']:
            raise WheelError(f'installed distribution version mismatch for {candidate["pin"]}')
        if row.get('direct_url') is not None:
            raise WheelError(f'named-pin install unexpectedly created direct_url.json for {candidate["pin"]}')
        results.append({'pin': candidate['pin'], 'installed_name': row['name'],
                        'installed_version': row['version'], 'direct_url_json_present': False})
    return results


def assert_exact_inventory(distribution_rows, expected_pins):
    expected = {}
    for pin in expected_pins:
        match = _PIN.fullmatch(pin) if isinstance(pin, str) else None
        if not match:
            raise WheelError(f'invalid expected inventory pin: {pin!r}')
        expected[canonicalize_name(match.group(1))] = match.group(2)
    observed = {}
    for row in distribution_rows:
        canonical = canonicalize_name(row.get('name', ''))
        if not canonical or canonical in observed:
            raise WheelError(f'duplicate or missing installed distribution name: {row!r}')
        observed[canonical] = row.get('version')
    if observed != expected:
        raise WheelError(f'installed distribution inventory mismatch: expected {sorted(expected.items())}, observed {sorted(observed.items())}')
    return True


def install_named_wheels(python, candidates, target_root, runner, *, min_free_bytes=0,
                         reinstall=False, fetcher=None):
    """Acquire, validate and install lock-derived wheels from a private wheelhouse.

    ``runner(argv, timeout)`` must return subprocess output or raise on failure.
    The optional ``fetcher`` is a test seam; downloaded bytes are still verified
    by this function before they can reach pip.
    """
    target_root = assert_private_directory(target_root)
    normalized = [parse_candidate(item) for item in candidates]
    if not normalized:
        raise WheelError('no wheel candidates were supplied')
    names = [item['canonical_name'] for item in normalized]
    if len(names) != len(set(names)):
        raise WheelError('duplicate distribution in private wheel installation batch')
    target_probe = probe_target_tags(python, runner)
    receipts = []
    total_unpacked_bytes = 0
    install_result = None
    temp_path = None
    with tempfile.TemporaryDirectory(prefix='.p1-wheel-install-', dir=target_root) as temp:
        temp_path = Path(temp)
        os.chmod(temp_path, 0o700)
        assert_private_directory(temp_path)
        wheelhouse = temp_path / 'wheelhouse'
        wheelhouse.mkdir(mode=0o700)
        assert_private_directory(wheelhouse)
        for candidate in normalized:
            _check_storage(target_root,min_free_bytes,candidate['expected_bytes'] or 1)
            if fetcher is None:
                acquisition = fetch_wheel(candidate, wheelhouse, target_root,
                                          min_free_bytes=min_free_bytes)
            else:
                acquisition = fetcher(candidate, wheelhouse, target_root, min_free_bytes)
            archive_path = wheelhouse / candidate['filename']
            declared_bytes = acquisition.get('declared_bytes')
            if declared_bytes is None:
                declared_bytes = candidate['expected_bytes']
            if type(declared_bytes) is not int or declared_bytes <= 0:
                raise WheelError(f'wheel acquisition did not record a positive size for {candidate["pin"]}')
            if (candidate['expected_bytes'] is not None
                    and declared_bytes != candidate['expected_bytes']):
                raise WheelError(f'wheel acquisition size differs from locked candidate for {candidate["pin"]}')
            measured_candidate = dict(candidate, expected_bytes=declared_bytes)
            byte_record = verify_wheel_bytes(archive_path, measured_candidate, wheelhouse=wheelhouse)
            metadata = inspect_wheel(archive_path, candidate)
            compatible = verify_wheel_compatible(candidate, metadata, target_probe['tags'])
            total_unpacked_bytes += metadata['unpacked_bytes']
            receipts.append({
                'pin': candidate['pin'], 'source_url': candidate['url'],
                'filename': candidate['filename'], 'expected_sha256': candidate['sha256'],
                'actual_sha256': byte_record['sha256'],
                'expected_bytes': declared_bytes, 'locked_expected_bytes': candidate['expected_bytes'],
                'locked_expected_bytes_source': candidate['expected_bytes_source'],
                'size_source': acquisition.get('size_source',
                    candidate['expected_bytes_source'] if candidate['expected_bytes'] is not None
                    else 'fetcher_recorded_size'),
                'actual_bytes': byte_record['bytes'], 'archive_status': 'HASH_AND_SIZE_VERIFIED',
                'final_url': acquisition.get('final_url'),
                'redirect_chain': acquisition.get('redirect_chain', []),
                'download_attempts': acquisition.get('attempts', 1),
                'metadata_name': metadata['metadata_name'], 'metadata_version': metadata['metadata_version'],
                'dist_info': metadata['dist_info'], 'wheel_tags': metadata['wheel_tags'],
                'compatible_tags': compatible,
                'archive_unpacked_bytes': metadata['unpacked_bytes'],
                'historical_archive_equivalence': candidate['historical_archive_equivalence'],
            })
        verify_wheelhouse_contents(wheelhouse, [item['filename'] for item in normalized])
        install_reserve_bytes = 2 * total_unpacked_bytes
        free_before_install = _check_storage(
            target_root, min_free_bytes + install_reserve_bytes, 0)
        req_bytes = requirements_bytes(normalized)
        req_path = temp_path / 'requirements.txt'
        fd = os.open(req_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(req_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        _assert_private_file(req_path, temp_path)
        argv = build_install_argv(python, wheelhouse, req_path, reinstall=reinstall)
        validate_install_policy(argv, req_bytes, wheelhouse)
        output = runner(argv, INSTALL_TIMEOUT_SECONDS)
        if isinstance(output, str):
            output = output.encode('utf-8')
        if not isinstance(output, bytes):
            raise WheelError('pip runner did not return bytes or text output')
        inventory = _target_inventory(python, runner)
        installed = validate_installed_pins(inventory, normalized)
        install_result = {
            'pip_policy': {
                'isolated': True, 'no_index': True, 'no_deps': True, 'require_hashes': True,
                'only_binary': True, 'private_find_links': True, 'named_pins_only': True,
                'direct_url_or_wheel_path_requirements': False,
            },
            'requirement_lines': validate_requirement_text(req_bytes),
            'requirements_sha256': hashlib.sha256(req_bytes).hexdigest(),
            'install_arguments': argv,
            'pip_output_bytes': len(output),
            'pip_output_sha256': hashlib.sha256(output).hexdigest(),
            'candidate_count': len(normalized), 'candidates': receipts,
            'archive_unpacked_bytes_total': total_unpacked_bytes,
            'pre_install_space_check': {
                'free_bytes': free_before_install,
                'reserved_free_bytes': min_free_bytes + install_reserve_bytes,
                'installation_expansion_reserve_bytes': install_reserve_bytes,
                'expansion_reserve_multiplier': 2,
            },
            'installed_pins': installed,
            'target_interpreter': {'implementation': target_probe['implementation'],
                                   'version': target_probe['version'],
                                   'compatible_tag_count': len(target_probe['tags'])},
            'install_source': 'verified private --find-links wheelhouse',
        }
    install_result['wheelhouse_removed_after_install'] = not temp_path.exists()
    if not install_result['wheelhouse_removed_after_install']:
        raise WheelError('private wheel staging directory survived install cleanup')
    return install_result


def assert_raw_freeze(actual, expected, expected_sha256=None):
    """Compare exact pip freeze bytes; never parse, sort, strip, or normalize."""
    if isinstance(actual, str):
        actual = actual.encode('utf-8')
    if isinstance(expected, str):
        expected = expected.encode('utf-8')
    if not isinstance(actual, bytes) or not isinstance(expected, bytes):
        raise WheelError('freeze values must be raw bytes or UTF-8 text')
    expected_digest = hashlib.sha256(expected).hexdigest()
    actual_digest = hashlib.sha256(actual).hexdigest()
    if expected_sha256 is not None and expected_digest != expected_sha256:
        raise WheelError(f'locked expected freeze digest is inconsistent: {expected_digest}')
    if actual != expected:
        raise WheelError(f'raw freeze bytes mismatch: expected {expected_digest} ({len(expected)} bytes), observed {actual_digest} ({len(actual)} bytes)')
    return actual_digest
