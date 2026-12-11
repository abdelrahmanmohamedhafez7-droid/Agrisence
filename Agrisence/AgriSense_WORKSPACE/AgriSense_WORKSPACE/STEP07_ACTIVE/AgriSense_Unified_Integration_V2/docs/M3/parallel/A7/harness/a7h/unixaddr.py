"""Length-independent AF_UNIX addressing for the receiver control socket.

NON-PRODUCTION harness support.

Linux ``sun_path`` holds at most 107 bytes. The supported receiver's control socket lives at
``<run root>/subjects/<subject>/boundaries/<name>/control.sock``. With an authoritative run id
(``a7cp01-run.R4-<head8>-<utc>-<nonce12>``, 52 characters) that path is 125 bytes, so ``bind``
raised ``OSError: AF_UNIX path too long`` immediately after the receiver had recorded ``ready``.
The receiver process exited; the supported-receiver revalidation then observed "receiver is not
running" (or, when the check won the race, the broker answered PUBACK 16 because the subscriber
was gone). Actual campaign ``a7cp01-run.R4-2dce0915-20261210T180340Z-0d8e28dc0377``, controls
A7-R2R2-G03C and A7-R2R2-G06. Bounded readiness run ids were short enough never to reach the limit.

The address handed to the kernel is shortened by holding the parent directory open as an
``O_PATH`` descriptor and addressing the socket as ``/proc/self/fd/<fd>/<name>``. The socket inode
is still created at, and connected to at, exactly the configured path: its location, owner and
mode are unchanged and every existing path check in ``supported_receiver`` keeps judging the real
path. Only the byte length the kernel sees changes. Both the receiver (``bind``) and the harness
client (``connect``) use this one helper, and they use it unconditionally so that short and long
run roots exercise the same code.
"""
from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import Iterator

#: ``sizeof(sun_path)`` on Linux is 108 including the terminating NUL.
SUN_PATH_MAX = 107


def exceeds_sun_path(path: Path | str) -> bool:
    """True when ``path`` could not be passed to ``bind``/``connect`` directly."""
    return len(os.fsencode(str(path))) > SUN_PATH_MAX


@contextlib.contextmanager
def unix_address(path: Path | str) -> Iterator[str]:
    """Yield an address for ``bind``/``connect`` that names exactly ``path``.

    The descriptor is held only for the duration of the call that uses the address.
    """
    p = Path(path)
    fd = os.open(str(p.parent), os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        yield f"/proc/self/fd/{fd}/{p.name}"
    finally:
        os.close(fd)
