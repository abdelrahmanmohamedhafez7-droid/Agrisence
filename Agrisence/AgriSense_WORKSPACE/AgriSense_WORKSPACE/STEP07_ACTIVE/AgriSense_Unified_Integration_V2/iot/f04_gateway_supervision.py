"""Contained whole-gateway process primitive for supported Linux x86-64 hosts.

The child acquires its own F03 assignment and invokes a trusted, configured
factory in that same process. It never transfers a SQLite handle or authorizes
commands. A kernel seccomp filter prevents the child and its threads from
creating child processes or execing another image. Threads remain supported.

This is a cooperating-code operating contract, not a sandbox against malicious
same-UID Python/native code. It is NOT by itself an assignment-bound transport
fence or permission to recover an interrupted F03 record. A timeout never means
that a process is dead, an MQTT publication was unsent, or recovery is allowed.
"""
from __future__ import annotations

import ctypes
import importlib
import json
import os
from pathlib import Path
import platform
import select
import signal
import subprocess
import sys
import threading
import time


class SupervisionRefused(RuntimeError):
    pass


def _install_no_descendant_filter():
    """Deny fork/vfork/process clone and further exec; allow thread clone.

    This filter is deliberately limited to Linux x86-64 and is installed
    before the worker imports the factory and before it creates any threads.
    The filter is inherited by all subsequent threads. It cannot constrain a
    process or thread created before installation, hence the one-thread check.
    """
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'amd64'):
        raise SupervisionRefused('containment requires Linux x86-64')
    if threading.active_count() != 1 or len(os.listdir('/proc/self/task')) != 1:
        raise SupervisionRefused('containment must be installed before creating threads')
    class Filter(ctypes.Structure):
        _fields_ = [('code', ctypes.c_ushort), ('jt', ctypes.c_ubyte),
                    ('jf', ctypes.c_ubyte), ('k', ctypes.c_uint32)]
    class Program(ctypes.Structure):
        _fields_ = [('length', ctypes.c_ushort), ('filter', ctypes.POINTER(Filter))]
    # seccomp_data: nr at byte 0, arch at 4, arguments at 16.
    LD, JEQ, JSET, RET = 0x20, 0x15, 0x45, 0x06
    ALLOW, KILL = 0x7fff0000, 0x80000000
    EPERM, ENOSYS = 0x00050001, 0x00050026
    instructions = [
        (LD,0,0,4), (JEQ,1,0,0xc000003e), (RET,0,0,KILL),
        (LD,0,0,0), (JSET,0,1,0x40000000), (RET,0,0,KILL),
        (JEQ,0,1,57), (RET,0,0,EPERM),      # fork
        (JEQ,0,1,58), (RET,0,0,EPERM),      # vfork
        (JEQ,0,1,435), (RET,0,0,ENOSYS),    # clone3: libc may fall back to clone
        (JEQ,0,1,59), (RET,0,0,EPERM),      # execve
        (JEQ,0,1,322), (RET,0,0,EPERM),     # execveat
        (JEQ,1,0,56), (RET,0,0,ALLOW),      # non-clone syscall
        (LD,0,0,16), (JSET,1,0,0x00010000), # CLONE_THREAD
        (RET,0,0,EPERM), (RET,0,0,ALLOW),
    ]
    array = (Filter * len(instructions))(*(Filter(*row) for row in instructions))
    program = Program(len(instructions), array)
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    if libc.prctl(38, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_NO_NEW_PRIVS failed')
    if libc.prctl(22, 2, ctypes.addressof(program), 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_SECCOMP failed')


class GatewayProcess:
    """Direct-child supervisor with an identity-safe pidfd and explicit waits.

    ``factory`` is trusted deployment configuration, not request data. The
    factory is called as ``factory(admitted_f03_holder, config, report)`` inside the
    contained child. It is responsible for constructing, running and closing
    the actual gateway and its transport before returning.
    """
    def __init__(self, *, assignment, factory: str, config: dict, stdout=None, stderr=None):
        from iot.f03_schema import LedgerAssignment
        if not isinstance(assignment, LedgerAssignment):
            raise SupervisionRefused('explicit F03 assignment required')
        if not isinstance(factory, str) or factory.count(':') != 1 or not all(factory.split(':')):
            raise SupervisionRefused('trusted gateway factory must be module:function')
        if not isinstance(config, dict):
            raise SupervisionRefused('gateway configuration must be an object')
        if not hasattr(os, 'pidfd_open') or not hasattr(signal, 'pidfd_send_signal'):
            raise SupervisionRefused('pidfd supervision is unavailable')
        self._status_r, status_w = os.pipe2(os.O_CLOEXEC)
        request = {'root': str(assignment.root), 'identity': assignment.identity,
                   'environment': assignment.environment, 'schema_version': assignment.schema_version,
                   'factory': factory, 'config': config, 'status_fd': status_w}
        payload = json.dumps(request, sort_keys=True, separators=(',', ':')).encode('utf-8')
        if len(payload) > 4096:
            os.close(status_w); os.close(self._status_r)
            raise SupervisionRefused('gateway configuration exceeds pipe limit')
        try:
            self.process = subprocess.Popen([sys.executable, '-B', '-m', 'iot.f04_gateway_supervision'],
                stdin=subprocess.PIPE, stdout=stdout, stderr=stderr,
                close_fds=True, pass_fds=(status_w,), start_new_session=True)
        except BaseException:
            os.close(self._status_r)
            raise
        finally:
            os.close(status_w)
        try:
            self.pidfd = os.pidfd_open(self.process.pid, 0)
        except BaseException:
            self.process.kill(); self.process.wait(); os.close(self._status_r)
            raise
        try:
            self.process.stdin.write(payload)
            self.process.stdin.close()
        except BaseException:
            signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
            self.process.wait(); os.close(self.pidfd); os.close(self._status_r)
            raise
        self.death_confirmed = False
        self.admitted = False
        self._events = []
        self._status_buffer = b''
        self.shutdown_requested = False
        self._disposed = False

    def wait_for(self, event, timeout):
        """Wait for a child observation, never infer readiness from admission.

        A timeout leaves the process alive and eligible; it is not cancellation.
        """
        if event in self._events:
            return True
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            while b'\n' in self._status_buffer:
                line, self._status_buffer = self._status_buffer.split(b'\n', 1)
                name = line.decode('ascii')
                allowed = ('CONTAINMENT_ESTABLISHED', 'F03_ADMITTED',
                           'GATEWAY_INITIALIZED', 'BROKER_SUBSCRIPTIONS_READY')
                if len(self._events) >= len(allowed) or name != allowed[len(self._events)]:
                    raise SupervisionRefused('invalid or out-of-order child status')
                self._events.append(name)
                self.admitted = 'F03_ADMITTED' in self._events
                if name == event:
                    return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            readable, _, _ = select.select([self._status_r], [], [], remaining)
            if not readable:
                return False
            data = os.read(self._status_r, 4096)
            if not data:
                return False
            self._status_buffer += data
            if len(self._status_buffer) > 4096:
                raise SupervisionRefused('oversized child status')

    def wait_admitted(self, timeout):
        return self.wait_for('F03_ADMITTED', timeout)

    @property
    def observations(self):
        return tuple(self._events)

    def wait_death(self, timeout):
        try:
            status = self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
        self.death_confirmed = True
        return status

    def request_stop(self):
        self.shutdown_requested = True
        if not self.death_confirmed and self.process.poll() is None:
            signal.pidfd_send_signal(self.pidfd, signal.SIGTERM)

    def kill_and_wait(self, timeout):
        if not self.death_confirmed and self.process.poll() is None:
            signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
        status = self.process.wait(timeout=timeout)
        self.death_confirmed = True
        return status

    def close(self):
        if self._disposed:
            return
        if not self.death_confirmed:
            raise SupervisionRefused('cannot discard an unconfirmed gateway process')
        os.close(self.pidfd); os.close(self._status_r)
        if self.process.stdout is not None: self.process.stdout.close()
        if self.process.stderr is not None: self.process.stderr.close()
        self._disposed = True


def start_gateway(*, assignment, config, stdout=None, stderr=None):
    """Start the supported F04 gateway factory, never transfer owned handles."""
    return GatewayProcess(assignment=assignment, factory='iot.f04_supervised_gateway:run',
                          config=config, stdout=stdout, stderr=stderr)


def _child(request):
    from iot.f03_schema import LedgerAssignment, admit_owned
    assignment = LedgerAssignment(root=Path(request['root']), identity=request['identity'],
        environment=request['environment'], schema_version=request['schema_version'])
    status_fd = request['status_fd']
    _install_no_descendant_filter()
    def report(event):
        os.write(status_fd, (event + '\n').encode('ascii'))
    report('CONTAINMENT_ESTABLISHED')
    module, name = request['factory'].split(':')
    factory = getattr(importlib.import_module(module), name)
    with admit_owned(assignment) as holder:
        report('F03_ADMITTED')
        try:
            factory(holder, request['config'], report)
        finally:
            os.close(status_fd)


if __name__ == '__main__':
    _child(json.loads(sys.stdin.buffer.read(4097)))
