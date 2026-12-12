"""Linux metadata-only observations for a controller and its owned descendants."""
import ipaddress
import os
from pathlib import Path
import time


def identity(pid):
    root = Path(f'/proc/{pid}')
    s = (root / 'stat').read_text().rsplit(')', 1)[1].split()
    return dict(pid=pid, state=s[0], parent=int(s[1]), group=int(s[2]),
                session=int(s[3]), start_ticks=int(s[19]), exe=os.readlink(root / 'exe'))


def alive(record):
    try:
        return identity(record['pid'])['start_ticks'] == record['start_ticks']
    except FileNotFoundError:
        # Zombies have no exe but must still count as present until reaped.
        try:
            s = Path(f"/proc/{record['pid']}/stat").read_text().rsplit(')', 1)[1].split()
            return int(s[19]) == record['start_ticks']
        except FileNotFoundError:
            return False


def tcp(pid):
    rows = []
    for table in ('tcp', 'tcp6'):
        for line in Path(f'/proc/{pid}/net/{table}').read_text().splitlines()[1:]:
            fields = line.split()
            address, port = fields[1].split(':')
            raw = bytes.fromhex(address)
            ip = str(ipaddress.ip_address(b''.join(raw[i:i+4][::-1] for i in range(0, len(raw), 4))))
            rows.append(dict(address=ip, port=int(port, 16), state=fields[3], inode=fields[9]))
    return rows


def snapshot(pid, scratch=None):
    person = identity(pid)
    root = Path(f'/proc/{pid}')
    sockets = {row['inode']: row for row in tcp(pid) if row['inode'] != '0'}
    fds = []
    for fd in sorted((root / 'fd').iterdir(), key=lambda d: int(d.name)):
        try:
            target = os.readlink(fd)
        except FileNotFoundError:
            if pid != os.getpid():
                raise
            # The controller's own transient directory enumeration descriptor.
            continue
        row = dict(fd=int(fd.name), target=target)
        if target.startswith('socket:['):
            row['tcp'] = sockets.get(target[8:-1])
            row['kind'] = ('listener' if row['tcp']['state'] == '0A' else 'connected_tcp') if row['tcp'] else 'other_socket'
        elif target.startswith('pipe:['):
            row['kind'] = 'pipe'
        elif target.removesuffix(' (deleted)').endswith(('.db', '.sqlite', '.sqlite3', '-wal', '-shm', '-journal')):
            row['kind'] = 'database'
            st = fd.stat()
            row['dev'], row['ino'] = st.st_dev, st.st_ino
        elif scratch and target.startswith(str(scratch) + '/'):
            row['kind'] = 'log' if target.endswith('.log') else 'scratch'
        else:
            row['kind'] = 'redacted_other'
            row['target'] = 'redacted'
        fds.append(row)
    person['fds'] = fds
    children = {int(c) for task in (root / 'task').iterdir() for c in (task / 'children').read_text().split()}
    person['children'] = [snapshot(c, scratch) for c in sorted(children)]
    if not alive(person):
        raise RuntimeError('identity changed during observation')
    return person


def tree(record):
    yield record
    for child in record['children']:
        yield from tree(child)


def listener(record, port):
    listeners = [fd['tcp'] for p in tree(record) for fd in p['fds'] if fd['kind'] == 'listener']
    own = [fd['tcp'] for fd in record['fds'] if fd['kind'] == 'listener']
    return any(r['address'] == '127.0.0.1' and r['port'] == port for r in own) and all(ipaddress.ip_address(r['address']).is_loopback for r in listeners)


def database_guard(record, db):
    allowed = {str(db) + s for s in ('', '-wal', '-shm', '-journal')} if db else set()
    return all(fd['target'] in allowed for p in tree(record) for fd in p['fds'] if fd['kind'] == 'database')


def descriptor_keys(record):
    return {x['target'] for x in record['fds'] if x['kind'] != 'redacted_other'}


def delivery_ok(duration, rightful, unauthorized, continuous):
    return duration >= 5 and rightful and unauthorized == 0 and continuous


def cleanup_ok(children, descriptors, listeners):
    return not (children or descriptors or listeners)


def cleanup(baseline, live, port, scratch, controller_live=None):
    owned = list(tree(live)) if live else []
    tracked_sockets = {fd['tcp']['inode'] for p in owned for fd in p['fds'] if fd.get('tcp')}
    if controller_live:
        tracked_sockets.update(fd["tcp"]["inode"] for fd in controller_live["fds"] if fd.get("tcp") and fd["target"] not in descriptor_keys(baseline))
    for _ in range(30):
        remaining = [p['pid'] for p in owned if alive(p)]
        after = snapshot(os.getpid(), scratch)
        extra = sorted(descriptor_keys(after) - descriptor_keys(baseline))
        rows = tcp(os.getpid())
        listeners = [r for r in rows if r['state'] == '0A' and r['port'] == port]
        connected = [r for r in rows if r['inode'] in tracked_sockets and r['state'] != '0A']
        if cleanup_ok(remaining, extra, listeners + connected):
            break
        time.sleep(.2)
    return dict(pass_=cleanup_ok(remaining, extra, listeners + connected),
                surviving_pids=remaining, extra_descriptors=extra,
                surviving_listeners=listeners, surviving_connected_sockets=connected,
                controller_after=after)
