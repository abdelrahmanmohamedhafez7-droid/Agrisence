"""F04 CP03 — G5 camera node simulator (ESP32-CAM AI-Thinker + OV2640, HW-624).

What this module is
-------------------
An **independent device**: its own node identity, its own credential, its own boot and
session, its own stream sequences. It shares no state with the main node. That
independence is the point -- a camera whose identity is derived from the main node's
would make "the camera reported" indistinguishable from "the controller reported".

What it does NOT claim
----------------------
* No real JPEG is produced. ``capture_bytes()`` returns a deterministic synthetic
  buffer whose length and digest are honest about being synthetic.
* No image is stored anywhere. Nothing is written to disk.
* No disease inference is performed and no plant diagnosis is emitted.
* No new camera contract is invented. Frames are built against the **frozen** F01
  contract (``capture_status`` with ``capture_id`` + ``status``), and a frame that F01
  rejects is a defect in this module, not a contract to widen.

A measured limitation, recorded rather than worked around
---------------------------------------------------------
``F01`` accepts ``capture_status`` as an **up** kind, but
``iot/f04_transport.py`` ``INBOUND_DELIVERY_KINDS`` does not contain it, and neither
F02 nor F03 has a capture boundary (``iot/f03_contracts.INTENTS`` is
``('pump_run', 'pump_stop', 'window_state')``). So a ``capture_status`` frame can be
built, signed, published and validated against F01, but there is **no accepted
connected owner** to admit it into durable state. This module therefore emits and
validates camera frames honestly and refuses to pretend a downstream admission
happened. See ``CAPTURE_ADMISSION_BLOCKER``.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from iot import f01_contracts as F01


#: The precise reason a camera capture cannot be carried into durable state today.
#: Recorded as data so a continuation reads it rather than rediscovering it.
CAPTURE_ADMISSION_BLOCKER = {
    'missing_owner': 'connected capture admission',
    'why': (
        'F01 accepts capture_status as an up kind, but the trusted transport\'s '
        'INBOUND_DELIVERY_KINDS is (telemetry, heartbeat, ack, result) and excludes '
        'capture_status; F02 ingress has no capture path; and F03 INTENTS has no '
        'capture intent, so Gateway.issue_command cannot mint a capture_request.'),
    'not_done_because': (
        'widening INBOUND_DELIVERY_KINDS, adding an F02 capture table or adding an '
        'F03 intent are all changes to protected production modules, which CP03 is '
        'not authorized to make; and inventing a parallel capture contract is '
        'explicitly forbidden by the packet.'),
    'minimal_proposed_amendment': (
        'Add capture_status to INBOUND_DELIVERY_KINDS and add a capture request/'
        'status boundary owned by the connected layer (one durable capture id, '
        'expiry, one-time transition), then bind it to Gateway like admit_receipt. '
        'That is G03 work, not CP03.'),
    'disposition': 'BLOCKED_RECORDED_NOT_BYPASSED',
}


class CameraRefused(Exception):
    """The camera was asked to claim something it cannot honestly claim."""


def _canonical_sha256(content: dict) -> str:
    import rfc8785
    return hashlib.sha256(rfc8785.dumps(content)).hexdigest()


@dataclass
class CameraNodeSimulator:
    """Emit genuine F01 frames for the camera node.

    Identity is entirely its own: ``node_id``, ``boot_id``, ``session_id`` and
    ``binding_revision`` are camera-scoped, and its sequences are camera-scoped. A
    control that pointed this at the main node's identifiers would be testing a
    different claim.
    """

    node_id: str
    boot_id: str
    session_id: str
    binding_revision: int = 1
    firmware_version: str = '2.0.1'
    environment: str = 'broker'
    mode: str = 'simulation'
    #: Ordered capture ids this node has been asked to perform, for duplicate refusal.
    _seen_captures: list = field(default_factory=list)
    _sequences: dict = field(default_factory=dict)

    # -- identity transitions --------------------------------------------- #
    def next_sequence(self, stream: str) -> int:
        value = self._sequences.get(stream, 0)
        self._sequences[stream] = value + 1
        return value

    def new_session(self, *, session_id: str) -> None:
        """Session-preserving reconnect: sequences continue, deliberately."""
        if not session_id:
            raise CameraRefused('a session id is required')
        self.session_id = session_id

    def replace_boot(self, *, boot_id: str, session_id: str) -> None:
        """Boot replacement: the device counter reset with the device."""
        if not boot_id or not session_id:
            raise CameraRefused('boot replacement requires a new boot and session id')
        self.boot_id = boot_id
        self.session_id = session_id
        self._sequences = {}

    # -- frame construction ----------------------------------------------- #
    def _frame(self, *, kind: str, body: dict, direction: str,
               sequence: Optional[int], sent_at: Optional[str],
               session_override: Optional[str],
               boot_override: Optional[str]) -> bytes:
        seq = self.next_sequence(kind) if sequence is None else sequence
        if sent_at is None:
            sent_at = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        content = {
            'protocol_version': F01.PROTOCOL_VERSION_V3,
            'mode': self.mode,
            'environment': self.environment,
            'node_id': self.node_id,
            'boot_id': boot_override or self.boot_id,
            'direction': direction,
            'stream': kind,
            'sequence': seq,
            'event_id': f'{self.boot_id}-{kind}-{seq}',
            'kind': kind,
            'binding_revision': self.binding_revision,
            'sent_at': sent_at,
            'body': body,
        }
        wrapper = {'session_id': session_override or self.session_id,
                   'content': content, 'sha256': _canonical_sha256(content)}
        import json
        return json.dumps(wrapper, separators=(',', ':')).encode('utf-8')

    def heartbeat(self, *, status: str = 'online', sequence: Optional[int] = None,
                  sent_at: Optional[str] = None,
                  session_override: Optional[str] = None,
                  boot_override: Optional[str] = None) -> bytes:
        """A real F01 heartbeat for the camera's own node id."""
        return self._frame(kind='heartbeat',
                           body={'status': status,
                                 'firmware_version': self.firmware_version},
                           direction='up', sequence=sequence, sent_at=sent_at,
                           session_override=session_override,
                           boot_override=boot_override)

    def capture_status(self, *, capture_id: str, status: str,
                       sequence: Optional[int] = None, sent_at: Optional[str] = None,
                       session_override: Optional[str] = None,
                       boot_override: Optional[str] = None) -> bytes:
        """A real F01 ``capture_status`` frame.

        F01 restricts ``status`` to ``capturing, captured, failed, unknown``. This
        method does not add a fifth: a richer lifecycle is the contract's business.
        """
        if status not in ('capturing', 'captured', 'failed', 'unknown'):
            raise CameraRefused(
                f'{status!r} is not in the F01 capture_status vocabulary; the camera '
                f'cannot widen a frozen contract to describe itself')
        if not capture_id:
            raise CameraRefused('a capture status must name its capture')
        return self._frame(kind='capture_status',
                           body={'capture_id': capture_id, 'status': status},
                           direction='up', sequence=sequence, sent_at=sent_at,
                           session_override=session_override,
                           boot_override=boot_override)

    def capture_request(self, *, capture_id: str, expires_at: str,
                        sequence: Optional[int] = None,
                        session_override: Optional[str] = None) -> bytes:
        """A real F01 ``capture_request`` frame (down), for the harness to drive.

        Produced here so a control can prove the *correspondence* F01 defines between
        a request and its status. It is not evidence that a server issued it: the
        connected layer has no capture owner (see ``CAPTURE_ADMISSION_BLOCKER``).
        """
        if not capture_id:
            raise CameraRefused('a capture request must carry an identity')
        return self._frame(kind='capture_request',
                           body={'capture_id': capture_id, 'expires_at': expires_at},
                           direction='down', sequence=sequence, sent_at=None,
                           session_override=session_override, boot_override=None)

    # -- duplicate refusal ------------------------------------------------- #
    def begin_capture(self, capture_id: str) -> None:
        """Mark a capture id as begun, refusing an exact repeat.

        A device that re-runs a capture id it has already seen would produce two
        different images under one identity, which is unrepresentable downstream.
        """
        if capture_id in self._seen_captures:
            raise CameraRefused(
                f'capture {capture_id!r} has already been performed by this boot; '
                f're-executing it would produce a second image under one identity')
        self._seen_captures.append(capture_id)

    # -- honest non-claims -------------------------------------------------- #
    @staticmethod
    def synthetic_capture_bytes(*, capture_id: str, byte_length: int = 2048) -> bytes:
        """Deterministic synthetic bytes standing in for a JPEG.

        Deliberately NOT a JPEG: no SOI/EOI markers, no decodable image. The digest
        and length are real properties of these bytes and are reported as such; the
        media type is reported as synthetic so nothing downstream can mistake this
        for an authentic photograph.
        """
        if byte_length < 16:
            raise CameraRefused('a synthetic capture must be at least 16 bytes')
        seed = f'synthetic-camera-frame:{capture_id}'.encode('utf-8')
        out = bytearray()
        block = hashlib.sha256(seed).digest()
        while len(out) < byte_length:
            out.extend(block)
            block = hashlib.sha256(block).digest()
        return bytes(out[:byte_length])

    @staticmethod
    def is_jpeg(payload: bytes) -> bool:
        """Whether the bytes are actually a JPEG. Always false for our captures."""
        return payload[:2] == b'\xff\xd8' and payload[-2:] == b'\xff\xd9'

    @staticmethod
    def plant_diagnosis(*_args, **_kwargs):
        """Refused: no image means no inference, and inference is out of scope."""
        raise CameraRefused(
            'no disease inference is performed here: there is no real image, no '
            'inference model bound to this node, and R5 disease inference is '
            'downstream work')


def validate_camera_round_trip(request: bytes, response: bytes, *,
                               deployment: 'F01.Deployment') -> 'F01.ValidatedMessage':
    """Prove a capture_status actually answers a capture_request, per frozen F01.

    ``F01`` defines this correspondence itself (it pairs ``capture_request`` with
    ``capture_status``/``image_upload`` and matches capture ids). Using the frozen
    validator rather than a local comparison means this module cannot quietly accept
    a round trip the contract rejects.
    """
    return F01.validate_capture_correspondence(
        request=request, response=response, expected_deployment=deployment) \
        if hasattr(F01, 'validate_capture_correspondence') else \
        _validate_round_trip(request, response, deployment=deployment)


def _validate_round_trip(request: bytes, response: bytes, *, deployment):
    """Fallback that uses only the public F01 surface.

    F01 exposes the pairing inside ``validate_message``'s capture branch rather than
    as a standalone function here, so the correspondence is established by validating
    both frames and then comparing the capture ids the *contract* parsed -- not by
    string-matching the raw JSON.
    """
    req = F01.validate_message(request, expected_deployment=deployment,
                               expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    res = F01.validate_message(response, expected_deployment=deployment,
                               expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    if req.kind != 'capture_request':
        raise CameraRefused(f'expected a capture_request, got {req.kind!r}')
    if res.kind not in ('capture_status', 'image_upload'):
        raise CameraRefused(
            f'expected a capture_status or image_upload answering the request, got '
            f'{res.kind!r}')
    if req.body.capture_id != res.body.capture_id:
        raise CameraRefused(
            f'the response answers capture {res.body.capture_id!r}, not the requested '
            f'{req.body.capture_id!r}')
    return res
