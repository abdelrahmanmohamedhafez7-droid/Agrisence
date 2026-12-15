"""Disposable process-containment probe, never a deployed gateway."""
import ctypes
import errno
import json
import os
from pathlib import Path
import threading
import time


def run(holder, config, report):
    results = {}
    def probe():
        try:
            os.fork()
        except OSError as exc:
            results['fork'] = exc.errno
        try:
            os.execve('/bin/true', ['/bin/true'], {})
        except OSError as exc:
            results['exec'] = exc.errno
        libc = ctypes.CDLL(None, use_errno=True)
        assert libc.syscall(435, 0, 0) == -1
        results['clone3'] = ctypes.get_errno()
    thread = threading.Thread(target=probe)
    thread.start(); thread.join(5)
    assert not thread.is_alive()
    assert results == {'fork': errno.EPERM, 'exec': errno.EPERM, 'clone3': errno.ENOSYS}
    assert holder.execute('select 1').fetchone()[0] == 1
    Path(config['evidence']).write_text(json.dumps(results))
    while not Path(config['release']).exists():
        time.sleep(0.01)
