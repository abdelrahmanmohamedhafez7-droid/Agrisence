"""GC-S14 §3 — G01 authorization in front of the accepted F04 ingress consumer.

What this module is
-------------------
The smallest production composition that makes a connected delivery an *authorized*
G01 operation rather than merely an authenticated one. It is deliberately not a
transport, not a device registry, not an authentication authority and not a decision
engine:

* the broker-authenticated identity comes from ``iot.f04_transport`` /
  ``iot.f04_broker_verifier`` through the accepted ``MqttTransport.receive()`` — only a
  transport can construct ``AuthenticatedPrincipalContext``, and only the installed
  verifier can mint the single-use attestation it carries;
* the ownership, live-authority, credential-revision and binding-revision decision comes
  from ``services.g01.device_authority.admit_authenticated_principal``, unchanged;
* the durable effect is produced by the existing consumer
  (``iot.f04_gateway.Gateway.ingest``) into the authoritative F02 store, unchanged.

This layer adds exactly one thing: it refuses to hand a delivery to the consumer until
G01 has authorized the identity that the transport established, it cross-checks the two
independent resolutions of that identity (G01 ownership binding vs. the verifier's own
enrollment record), and it reports a receipt that binds the committed effect to the
delivery it came from.

Ordering, stated because it is the property that matters
-------------------------------------------------------
G01 authorization happens BEFORE the consumer is called, so a refused delivery never
reaches the durable store; and the effect is only reported as an admission when the
consumer itself committed a durable receipt. Revocation is re-read on every call, so a
revocation that commits before an operation is observed by that operation.
"""
from __future__ import annotations

DEVICE_DOMAIN = "device"


def _sha256(payload: bytes) -> str:
    import hashlib

    return hashlib.sha256(payload).hexdigest()


class ConnectedIngressRefused(RuntimeError):
    """A connected delivery was not authorized, or the consumer refused it.

    ``stage`` names the boundary that refused, so a refusal is attributable rather than
    a generic failure: ``transport`` / ``authorization`` / ``enrollment`` / ``consumer``.
    """

    def __init__(self, stage: str, reason: str):
        super().__init__(f"{stage}: {reason}")
        self.stage = stage
        self.reason = reason





def authorize_delivery(delivery, *, environment: str, declared_farm: str | None = None,
                       declared_plot: str | None = None, opener=None) -> dict:
    """Authorize one transport delivery as a G01 device operation.

    Returns the admission receipt. Raises :class:`ConnectedIngressRefused` for every
    refusal, including every refusal raised by the accepted G01 boundary and by the F02
    principal derivation -- a refusal is never converted into a pass.
    """
    from services.g01 import device_authority

    context = getattr(delivery, "principal_context", None)
    if context is None:
        raise ConnectedIngressRefused(
            "transport", "the delivery carries no authenticated principal context")

    # 1. G01: ownership + live F03 authority + credential + binding revision.
    try:
        admission = device_authority.admit_authenticated_principal(
            context, declared_farm=declared_farm, declared_plot=declared_plot,
            opener=opener, delivery=delivery)
    except device_authority.DeviceAuthorityRefused as exc:
        raise ConnectedIngressRefused("authorization", str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - the F02 boundary raises its own types
        raise ConnectedIngressRefused("authorization",
                                      f"{type(exc).__name__}: {exc}") from exc

    # 2. The environment of the delivery must be this ingress's environment. The
    #    authoritative derivation itself already happened inside the G01 boundary above
    #    (it is what redeems the single-use attestation), so it is NOT repeated here: a
    #    second derivation of the same context is a replay and is refused.
    if getattr(context, "environment", None) != environment:
        raise ConnectedIngressRefused(
            "enrollment",
            f"the delivery environment {getattr(context, 'environment', None)!r} is not "
            f"this ingress environment {environment!r}")

    # 3. Transport provenance and resource scope. The subject the broker attested must
    #    be present (an unattested context has no business here), and the delivery must
    #    arrive on the server-owned uplink topic OF THE NODE G01 AUTHORIZED -- a message
    #    from an authorized device about another node's resource is not authorized by
    #    this device's binding.
    provenance = getattr(context, "provenance", None) or {}
    subject = provenance.get("tls_peer_subject") or provenance.get("broker_publisher")
    if not subject:
        raise ConnectedIngressRefused(
            "transport", "the delivery carries no broker-attested subject")
    topic = getattr(delivery, "observed_topic", "") or ""
    expected_topic = f"agrisense/up/{admission['node_id']}"
    if topic != expected_topic:
        raise ConnectedIngressRefused(
            "scope",
            f"the delivery arrived on {topic!r}, which is not the server-owned uplink "
            f"of the authorized node ({expected_topic!r})")
    if admission["derived_principal"].principal_ref != admission["device_id"]:
        raise ConnectedIngressRefused(
            "enrollment",
            "the derived F02 principal is not the device G01 authorized")

    return {
        "domain": DEVICE_DOMAIN,
        "node_id": admission["node_id"],
        # GC-S17-R1: the grant identity is part of the admission the delivery carries.
        "binding_id": admission["binding_id"],
        "device_id": admission["device_id"],
        "principal_ref": admission["principal_ref"],
        "credential_id": admission["credential_id"],
        "credential_version": admission["credential_version"],
        "authority_revision": admission["authority_revision"],
        "binding_revision": admission["binding_revision"],
        "farm": admission["farm"],
        "plot": admission["plot"],
        "verifier_attestation_id": admission["verifier_attestation_id"],
        "assertion_source": admission["assertion_source"],
        "tls_peer_subject": subject,
        "delivery": {
            "topic": getattr(delivery, "observed_topic", None),
            "delivered_at_utc": getattr(delivery, "delivered_at_utc", None),
            "delivery_kind": getattr(delivery, "delivery_kind", None),
            "client_id": getattr(delivery, "client_id", None),
        },
        "admission": admission,
    }


def require_authoritative_correspondence(receipt: dict, message, *, f02_authority=None,
                                         f02_scope=None) -> dict:
    """Require one accepted delivery to name ONE authorized operation in every authority.

    GC-S16 §2/§3. Until this existed, each authority checked only itself:

    * the wire frame carried a ``binding_revision`` that F02 compared with *its own*
      session/binding revision;
    * G01 compared the *F03* live authority with the ownership grant;
    * nobody compared the wire claim with the F03/G01 authorization.

    A renewal that advanced F03 and the G01 grant to revision 2 therefore left the frame
    at revision 1, and the delivery was admitted: F02 saw its own revision 1, G01 saw its
    own revision 2, and the discrepancy was invisible because the two counters were never
    compared.

    The identities that participate here are the ones each authority actually owns. Where
    they are the same identity (node, binding revision, boot, session, credential version)
    they must be equal; where they are different kinds of counter they are not equated --
    G01's ``authority_revision`` is a grant revision, ``binding_revision`` is the node
    binding revision, and F02's ``credential_version`` is a credential row version. Only
    the same-named field in each authority is compared, and a field an authority does not
    own is not invented.

    ``f02_authority`` is the accepted ``SessionAuthority`` snapshot
    (``SimulationExecutor.authorize_session``) read in F02's own transaction. ``f02_scope``
    is the (tenant, farm, plot) F02 resolves for the frame's channels; F02 exposes that only
    *inside* its ingest transaction, so a caller that cannot obtain it passes ``None`` and
    the scope comparison is reported as ``NOT_COMPARED`` rather than assumed equal.

    Raises :class:`ConnectedIngressRefused` with stage ``correspondence`` and a reason that
    names the disagreeing authority. Nothing is mutated: this runs before the consumer.
    """
    def _refuse(field: str, detail: str):
        raise ConnectedIngressRefused("correspondence", f"{field}: {detail}")

    def _int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    live = receipt.get("admission") or {}
    compared: dict = {"fields": [], "scope": "NOT_COMPARED"}

    # 1. The frame must be about the node G01 authorized.
    node = getattr(message, "node_id", None)
    if node != receipt.get("node_id"):
        _refuse("node_id", f"the frame names node {node!r} but G01 authorized "
                           f"{receipt.get('node_id')!r}")

    # 2. The frame's binding revision must be the revision G01 authorized.
    wire_revision = _int(getattr(message, "binding_revision", None))
    g01_revision = _int(receipt.get("binding_revision"))
    if wire_revision is None or g01_revision is None or wire_revision != g01_revision:
        _refuse("binding_revision",
                f"the frame claims binding revision {wire_revision!r} but the authorized "
                f"G01/F03 binding revision is {g01_revision!r}")
    compared["fields"].append("binding_revision")

    # 3. The frame must claim the boot and session the F03 live authority holds. A frame
    #    from a superseded session is the same identity making an unauthorised claim.
    for field in ("boot_id", "session_id"):
        claimed = getattr(message, field, None)
        authoritative = live.get(field) or receipt.get(field)
        if authoritative and claimed != authoritative:
            _refuse(field, f"the frame claims {field} {claimed!r} but the authorized F03 "
                           f"live authority holds {authoritative!r}")
        if authoritative:
            compared["fields"].append(field)

    # 4. F02's own transactional authority for this principal and session.
    if f02_authority is not None:
        pairs = (("node_id", getattr(f02_authority, "node_id", None), receipt.get("node_id")),
                 ("binding_revision", _int(getattr(f02_authority, "binding_revision", None)),
                  g01_revision),
                 ("boot_id", getattr(f02_authority, "boot_id", None), getattr(message, "boot_id", None)),
                 ("session_id", getattr(f02_authority, "session_id", None),
                  getattr(message, "session_id", None)),
                 ("credential_version",
                  _int(getattr(f02_authority, "credential_version", None)),
                  _int(receipt.get("credential_version"))))
        for field, f02_value, authorized in pairs:
            if f02_value is None:
                continue
            if authorized is not None and f02_value != authorized:
                _refuse(field,
                        f"F02's transactional authority says {field}={f02_value!r} while the "
                        f"authorized operation says {authorized!r}")
            compared["fields"].append("f02." + field)

    # 5. Resource scope, only when the caller could obtain F02's own resolution.
    if f02_scope is not None:
        tenant, farm, plot = f02_scope
        g01_farm = (receipt.get("farm") or "").strip().lower() or None
        g01_plot = (receipt.get("plot") or "").strip().lower() or None
        f02_farm = (farm or "").strip().lower() or None
        f02_plot = (plot or "").strip().lower() or None
        if g01_farm != f02_farm or g01_plot != f02_plot:
            _refuse("resource_scope",
                    f"G01 authorized farm/plot {(g01_farm, g01_plot)!r} but F02 resolves "
                    f"{(f02_farm, f02_plot)!r} for this node's channel grant")
        compared["scope"] = "MATCHED"
        compared["tenant_id"] = tenant
        compared["farm"], compared["plot"] = f02_farm, f02_plot
    return compared


def admit_connected_delivery(delivery, *, environment: str, consumer,
                             declared_farm: str | None = None,
                             declared_plot: str | None = None, opener=None) -> dict:
    """Authorize a delivery, then hand it to the actual consumer.

    ``consumer`` is the existing durable F02 ingest boundary
    (``iot.f02_b23_executor.SimulationExecutor``). It is called exactly once, with the
    exact bytes the transport carried and with the principal the G01 boundary derived, and
    only after G01 authorized the delivery. Its refusals are propagated, never smoothed
    over.

    Why the executor and not the gateway bridge: the broker attestation is SINGLE USE. The
    G01 boundary redeems it (that redemption is what proves the transport identity), so a
    second derivation -- which is exactly what the gateway bridge performs -- would be a
    replay and must be refused. Handing the already-derived principal to the real F02
    boundary keeps one derivation for one delivery instead of two, and the durable effect
    is produced by the same accepted boundary either way.
    """
    receipt = authorize_delivery(delivery, environment=environment,
                                 declared_farm=declared_farm,
                                 declared_plot=declared_plot, opener=opener)
    if consumer is None:
        raise ConnectedIngressRefused("consumer", "no consumer was supplied")
    from iot.f02_b23_executor import IngressBytes

    receipt = receipt
    principal = receipt["admission"]["derived_principal"]
    try:
        handle = consumer.submit_ingest(IngressBytes(delivery.raw_payload),
                                        principal=principal)
        outcome = handle.result(timeout=30)
    except Exception as exc:  # noqa: BLE001 - the accepted boundary's own types
        raise ConnectedIngressRefused(
            "consumer", f"{type(exc).__name__}: {exc}") from exc

    # The accepted durable boundary's closed vocabulary: only ``accepted``/``duplicate``
    # with the original durable receipt is an effect. Anything else -- including an
    # accepted disposition with no receipt -- is a refusal here, exactly as the gateway
    # bridge classifies it, so silence can never be read as success.
    disposition = getattr(outcome, "disposition", None)
    durable = getattr(outcome, "receipt", None)
    if disposition not in ("accepted", "duplicate"):
        raise ConnectedIngressRefused(
            "consumer",
            f"the durable boundary returned {disposition!r} "
            f"({getattr(outcome, 'reason', '') or 'no reason'}); that is not an effect")
    if durable is None:
        raise ConnectedIngressRefused(
            "consumer",
            f"the durable boundary reported {disposition!r} with no durable receipt; an "
            "acceptance without a receipt is not an effect")
    durable = {
        "event_id": getattr(durable, "event_id", None),
        "node_id": getattr(durable, "node_id", None),
        "boot_id": getattr(durable, "boot_id", None),
        "stream": getattr(durable, "stream", None),
        "sequence": getattr(durable, "sequence", None),
        "content_sha256": getattr(durable, "content_sha256", None),
        "received_at_utc": getattr(durable, "received_at_utc", None),
        "mode": getattr(durable, "mode", None),
        "environment": getattr(durable, "environment", None),
    }
    if durable["node_id"] != receipt["node_id"]:
        raise ConnectedIngressRefused(
            "consumer",
            "the durable effect is attributed to a different node than the one G01 "
            "authorized")
    outcome = {"outcome": "accepted", "disposition": disposition,
               "established_disposition": True, "receipt": durable,
               "wire_bytes_sha256": _sha256(delivery.raw_payload)}
    receipt["outcome"] = outcome
    receipt["accepted"] = True
    receipt["committed_effect"] = {
        "durable_receipt": durable,
        "node_id": receipt["node_id"],
        "principal_ref": receipt["principal_ref"],
        "credential_version": receipt["credential_version"],
        "binding_revision": receipt["binding_revision"],
        "event_id": durable.get("event_id"),
        "boot_id": durable.get("boot_id"),
        "stream": durable.get("stream"),
        "sequence": durable.get("sequence"),
        "content_sha256": durable.get("content_sha256"),
        "wire_bytes_sha256": outcome.get("wire_bytes_sha256"),
    }
    return receipt
