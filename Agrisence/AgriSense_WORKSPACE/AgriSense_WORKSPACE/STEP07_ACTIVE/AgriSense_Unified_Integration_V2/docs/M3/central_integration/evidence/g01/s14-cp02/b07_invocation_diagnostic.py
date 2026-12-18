"""Diagnostic record for the B07_R14 exception — NOT a product control.

It executes the EXACT command shape the reviewed call site uses (fixed openssl
`pkeyutl -verify -pubin -rawin` over three memfds passed with `pass_fds`, no shell,
bounded timeout), with a throwaway Ed25519 key generated here, and records:

* a valid signature verifies (exit 0);
* a wrong signature does not verify (non-zero exit), which is what the reviewed code
  turns into `RecoveryRefused('authorization signature verification failed')`.

Why a diagnostic and not a test: the accepted end-to-end controls for this call site
(`tests/test_f04_d50_actual_review.py`, `tests/test_f04_d52_durable_coupled_recovery.py`)
depend on a supervised gateway process that never reaches `BROKER_SUBSCRIPTIONS_READY`
in this sandbox. That failure is PRE-EXISTING: it reproduces identically at the protected
F05 base cf6ec596 and at the GC-S13 head 6a150aba. This diagnostic establishes the
behaviour of the reviewed invocation itself without claiming those controls passed.
"""
import hashlib
import json
import os
import subprocess
import tempfile


def verify(key_bytes, payload, signature):
    fds = []
    try:
        for name, content in (("key", key_bytes), ("payload", payload),
                              ("signature", signature)):
            fd = os.memfd_create("f04-review-" + name, flags=os.MFD_CLOEXEC)
            fds.append(fd)
            with os.fdopen(os.dup(fd), "wb") as out:
                out.write(content)
            os.lseek(fd, 0, os.SEEK_SET)
        return subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-pubin", "-rawin",
             "-inkey", f"/proc/self/fd/{fds[0]}",
             "-in", f"/proc/self/fd/{fds[1]}",
             "-sigfile", f"/proc/self/fd/{fds[2]}"],
            pass_fds=tuple(fds), capture_output=True, check=False, timeout=10,
        )
    finally:
        for fd in fds:
            os.close(fd)


def main():
    work = tempfile.mkdtemp(prefix="s14-b07-diag-")
    private_key = os.path.join(work, "k.pem")
    public_key = os.path.join(work, "pub.pem")
    payload = os.path.join(work, "payload.bin")
    signature = os.path.join(work, "sig.bin")
    subprocess.run(["openssl", "genpkey", "-algorithm", "Ed25519", "-out", private_key],
                   check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", private_key, "-pubout", "-out", public_key],
                   check=True, capture_output=True)
    message = b"s14-b07-reviewed-invocation"
    with open(payload, "wb") as handle:
        handle.write(message)
    subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", private_key, "-rawin",
                    "-in", payload, "-out", signature], check=True, capture_output=True)

    public_bytes = open(public_key, "rb").read()
    good = verify(public_bytes, message, open(signature, "rb").read())
    bad = verify(public_bytes, message, b"\x00" * 64)
    swapped = verify(public_bytes, b"different payload", open(signature, "rb").read())

    print(json.dumps({
        "call_site": "iot/f03_owned_recovery.py::verify_coupled_review_signature",
        "argv": ["openssl", "pkeyutl", "-verify", "-pubin", "-rawin",
                 "-inkey", "/proc/self/fd/<key>", "-in", "/proc/self/fd/<payload>",
                 "-sigfile", "/proc/self/fd/<signature>"],
        "shell": False,
        "timeout_s": 10,
        "valid_signature_exit": good.returncode,
        "wrong_signature_exit": bad.returncode,
        "wrong_payload_exit": swapped.returncode,
        "fails_closed": good.returncode == 0 and bad.returncode != 0
                        and swapped.returncode != 0,
        "openssl_version": subprocess.run(["openssl", "version"], capture_output=True,
                                          text=True).stdout.strip(),
    }, indent=1))


if __name__ == "__main__":
    main()
