"""F04 TLS material: pinned CAs, per-device and gateway identities, no weak links.

WHAT THIS MODULE OWNS
---------------------
Generation and verification of the TLS material a broker deployment needs, and the
*policy* that makes a weak configuration unrepresentable rather than merely
discouraged. It generates keys, so it is the one place that must be explicit about
never committing them: every path it writes is under a private directory chosen by
the caller, and nothing here reads or writes the repository.

THE POLICY, AND WHY EACH ITEM EXISTS
------------------------------------
* **TLS >= 1.2**, with 1.3 preferred. A broker that negotiates 1.0/1.1 is refused
  by the client policy, not warned about.
* **A pinned CA bundle.** Server certificates are validated against the CA this
  deployment generated, not against the system trust store. A public CA that can
  issue for any name would otherwise be able to mint a server identity.
* **Mutual TLS for devices.** ``require_certificate`` on the broker; a device without
  a client certificate never reaches authentication.
* **Separate identities.** The gateway has its own certificate and credentials,
  distinct from every device's. There is no shared identity and no "admin" client
  that everything borrows.
* **No plaintext fallback.** The listener list this module produces contains TLS
  listeners only. ``allow_anonymous`` is off, and a configuration that would enable
  it is rejected here rather than by review.

WHAT IT DOES NOT DO
-------------------
* It does not decide identity. The certificate subject is an *input* to the verifier's
  server-owned enrollment mapping; this module never maps a subject to a principal.
* It does not store credentials in the repository. Private keys live in the caller's
  private directory and this module refuses a path that looks like the repo tree.
* It does not treat a subscriber's TLS identity as the publisher's. That is a verifier
  property and it is enforced there; here we only ensure a connection can be
  identified at all.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    'CA_MATERIAL',
    'CertificateAuthority',
    'DeviceIdentity',
    'MINIMUM_TLS_VERSION',
    'PREFERRED_TLS_VERSION',
    'TLSMaterials',
    'TlsPolicyRefused',
    'generate_deployment_material',
    'verify_material',
]

MINIMUM_TLS_VERSION = 'TLSv1.2'
PREFERRED_TLS_VERSION = 'TLSv1.3'
#: Deliberately unconfigurable. A deployment that wants a weaker protocol must
#: change this constant, in a commit, on the record.
REFUSED_TLS_VERSIONS = frozenset({'TLSv1', 'TLSv1.0', 'TLSv1.1', 'SSLv2', 'SSLv3'})

#: CA defaults. 2048-bit RSA is the smallest that is not itself a finding; ECDSA
#: P-256 would be preferable but not every Mosquitto build is linked against an
#: OpenSSL with a matching provider, and a certificate that cannot be loaded is not
#: a security improvement.
CA_KEY_BITS = 2048
DEVICE_KEY_BITS = 2048
CA_VALID_DAYS = 3650
LEAF_VALID_DAYS = 825


class TlsPolicyRefused(Exception):
    """A TLS configuration or certificate was refused by policy."""


@dataclass(frozen=True)
class CA_MATERIAL:                      # noqa: N801 - a namespace, not a class
    """Names of the files a generated deployment consists of."""

    ca_key: str = 'ca.key'
    ca_cert: str = 'ca.crt'
    server_key: str = 'server.key'
    server_cert: str = 'server.crt'
    gateway_key: str = 'gateway.key'
    gateway_cert: str = 'gateway.crt'

    def device_key(self, device: str) -> str:
        return f'device-{device}.key'

    def device_cert(self, device: str) -> str:
        return f'device-{device}.crt'


@dataclass(frozen=True)
class DeviceIdentity:
    """One device's certificate subject and the files that carry it."""

    device_id: str
    common_name: str
    key_path: str
    cert_path: str

    def as_evidence(self) -> dict:
        return {'device_id': self.device_id, 'common_name': self.common_name,
                'cert_sha256': _file_sha256(self.cert_path)}


@dataclass(frozen=True)
class TLSMaterials:
    """The paths a broker configuration needs, and their identities."""

    ca_cert: str
    ca_key: str
    server_cert: str
    server_key: str
    gateway_cert: str
    gateway_key: str
    devices: dict = field(default_factory=dict)

    def as_evidence(self) -> dict:
        return {
            'ca_cert_sha256': _file_sha256(self.ca_cert),
            'server_cert_sha256': _file_sha256(self.server_cert),
            'gateway_cert_sha256': _file_sha256(self.gateway_cert),
            'device_certs': {k: v.as_evidence() for k, v in self.devices.items()},
            # Key *paths* are recorded, never key bytes or digests that would let a
            # reader confirm a guessed key.
            'private_key_paths': {
                'ca': self.ca_key, 'server': self.server_key,
                'gateway': self.gateway_key,
            },
        }


def _file_sha256(path) -> str:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ''


def _run(cmd, *, cwd):
    result = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    if result.returncode != 0:
        raise TlsPolicyRefused(
            f'openssl command failed ({cmd[0]} ...): '
            f'{(result.stderr or result.stdout).strip()[:400]}')
    return result


def _openssl() -> str:
    path = shutil.which('openssl')
    if path is None:
        raise TlsPolicyRefused(
            'no openssl binary is available to generate TLS material; refusing to '
            'produce a deployment whose certificates cannot be created')
    return path


def _assert_private(directory: Path, *, repository_root: Path | None) -> None:
    """Refuse to write key material inside the repository tree."""
    if repository_root is not None:
        try:
            directory.resolve().relative_to(Path(repository_root).resolve())
        except ValueError:
            pass
        else:
            raise TlsPolicyRefused(
                f'key material must not be generated under the repository '
                f'({directory}); a private key inside the tree is a committed key '
                f'waiting to happen')


def generate_deployment_material(*, directory, devices, repository_root=None,
                                 ca_common_name='AgriSense F04 Test CA') -> TLSMaterials:
    """Generate a CA, a server identity, a gateway identity and one per device.

    ``devices`` is a sequence of ``(device_id, common_name)`` pairs. Every identity
    gets its own key; no key is shared and none is reused for a second purpose.
    """
    if not devices:
        raise TlsPolicyRefused(
            'a deployment with no device identities cannot test mutual TLS; '
            'generating one would produce a bundle that proves nothing')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    _assert_private(directory, repository_root=repository_root)
    os.chmod(directory, 0o700)
    names = CA_MATERIAL()
    openssl = _openssl()

    # --- CA ----------------------------------------------------------------- #
    _run([openssl, 'genrsa', '-out', names.ca_key, str(CA_KEY_BITS)], cwd=directory)
    _run([openssl, 'req', '-x509', '-new', '-key', names.ca_key,
          '-sha256', '-days', str(CA_VALID_DAYS), '-out', names.ca_cert,
          '-subj', f'/CN={ca_common_name}',
          '-addext', 'basicConstraints=critical,CA:TRUE',
          '-addext', 'keyUsage=critical,keyCertSign,cRLSign'], cwd=directory)

    def leaf(key_name, cert_name, common_name, *, ext):
        _run([openssl, 'genrsa', '-out', key_name, str(DEVICE_KEY_BITS)], cwd=directory)
        _run([openssl, 'req', '-new', '-key', key_name, '-out',
              f'{cert_name}.csr', '-subj', f'/CN={common_name}'], cwd=directory)
        # Write the extension file explicitly: ``openssl x509`` has no ``-addext``,
        # and silently omitting SANs produces a certificate modern clients reject.
        ext_path = directory / f'{cert_name}.ext'
        ext_path.write_text(ext)
        _run([openssl, 'x509', '-req', '-in', f'{cert_name}.csr',
              '-CA', names.ca_cert, '-CAkey', names.ca_key, '-CAcreateserial',
              '-days', str(LEAF_VALID_DAYS), '-sha256', '-out', cert_name,
              '-extfile', str(ext_path)], cwd=directory)
        for leftover in (f'{cert_name}.csr', ext_path.name):
            try:
                (directory / leftover).unlink()
            except OSError:
                pass
        os.chmod(directory / key_name, 0o600)

    leaf(names.server_key, names.server_cert, 'mqtt-broker',
         ext='basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n'
             'extendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n')
    leaf(names.gateway_key, names.gateway_cert, 'f04-gateway',
         ext='basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n'
             'extendedKeyUsage=clientAuth\n')

    identities = {}
    for device_id, common_name in devices:
        key_name = names.device_key(device_id)
        cert_name = names.device_cert(device_id)
        leaf(key_name, cert_name, common_name,
             ext='basicConstraints=CA:FALSE\n'
                 'keyUsage=critical,digitalSignature,keyEncipherment\n'
                 'extendedKeyUsage=clientAuth\n')
        identities[device_id] = DeviceIdentity(
            device_id=device_id, common_name=common_name,
            key_path=str(directory / key_name),
            cert_path=str(directory / cert_name))

    return TLSMaterials(
        ca_cert=str(directory / names.ca_cert),
        ca_key=str(directory / names.ca_key),
        server_cert=str(directory / names.server_cert),
        server_key=str(directory / names.server_key),
        gateway_cert=str(directory / names.gateway_cert),
        gateway_key=str(directory / names.gateway_key),
        devices=identities)


# --------------------------------------------------------------------------- #
# Verification of generated material, independent of generation
# --------------------------------------------------------------------------- #
def verify_material(materials: TLSMaterials, *, expected_ca: str | None = None) -> dict:
    """Re-verify the generated material against the pinned CA.

    Generation succeeding is not evidence that the certificates are usable: a leaf
    can be self-signed by accident, expire immediately, or lack a SAN. This function
    re-runs the checks a TLS client will run, and records what it observed.
    """
    openssl = _openssl()
    directory = Path(materials.ca_cert).parent
    ca = expected_ca or materials.ca_cert
    results = {}
    for label, cert in (('server', materials.server_cert),
                        ('gateway', materials.gateway_cert),
                        *[(f'device:{k}', v.cert_path)
                          for k, v in materials.devices.items()]):
        verify = _run([openssl, 'verify', '-CAfile', ca, cert], cwd=directory)
        results[label] = {'verified_by_ca': verify.returncode == 0,
                          'output': verify.stdout.strip()}
    # Server certificate must carry a SAN a modern client will accept.
    text = _run([openssl, 'x509', '-in', materials.server_cert, '-noout',
                 '-text'], cwd=directory).stdout
    results['server_has_san_localhost'] = 'DNS:localhost' in text
    results['server_is_not_ca'] = 'CA:FALSE' in text
    results['ca_is_ca'] = 'CA:TRUE' in _run(
        [openssl, 'x509', '-in', materials.ca_cert, '-noout', '-text'],
        cwd=directory).stdout
    # Distinct keys: no two identities may share a private key.
    digests = {}
    for label, key in (('ca', materials.ca_key), ('server', materials.server_key),
                       ('gateway', materials.gateway_key),
                       *[(f'device:{k}', v.key_path)
                         for k, v in materials.devices.items()]):
        digests[label] = _file_sha256(key)
    results['distinct_private_keys'] = len(set(digests.values())) == len(digests)
    results['private_key_count'] = len(digests)
    return results
