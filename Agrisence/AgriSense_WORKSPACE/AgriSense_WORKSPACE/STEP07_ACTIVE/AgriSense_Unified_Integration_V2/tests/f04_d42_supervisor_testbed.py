"""TEST-ONLY Linux direct-child supervisor prototype, not a gateway boundary.

This helper does not control descendants, protect a live deployment, or grant an
assignment. It uses a pidfd instead of signaling an unverified numeric PID and
will not report termination until the specific child has been reaped.
"""
import os
import signal
import subprocess


class DisposableChild:
    def __init__(self, command):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, start_new_session=True, close_fds=True)
        try:
            self.pidfd = os.pidfd_open(self.process.pid, 0)
        except BaseException:
            self.process.kill(); self.process.wait()
            raise
        self.confirmed_dead = False

    def wait_until_dead(self, timeout):
        try:
            result = self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
        self.confirmed_dead = True
        return result

    def terminate_and_confirm(self, timeout):
        if self.process.poll() is None:
            signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
        result = self.process.wait(timeout=timeout)
        self.confirmed_dead = True
        return result

    def close(self):
        if self.process.poll() is None:
            self.terminate_and_confirm(5)
        os.close(self.pidfd)
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            stream.close()
