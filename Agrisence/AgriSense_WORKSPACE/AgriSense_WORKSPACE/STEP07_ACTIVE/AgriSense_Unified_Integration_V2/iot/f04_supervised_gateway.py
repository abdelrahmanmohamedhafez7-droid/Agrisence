"""Actual F04 gateway entry for the contained whole-process supervisor.

Configuration and the domain binding factory are trusted deployment inputs,
not MQTT input. The F03 holder, F02 executor, gateway, and MQTT publication stay
in this process. This entry does not authorize interrupted-owner recovery.
"""
from __future__ import annotations

from datetime import datetime, timezone
import importlib
import signal


def _load_factory(path):
    if not isinstance(path, str) or path.count(':') != 1 or not all(path.split(':')):
        raise ValueError('trusted domain factory must be module:function')
    module, name = path.split(':')
    fn = getattr(importlib.import_module(module), name)
    if not callable(fn):
        raise ValueError('domain factory is not callable')
    return fn


def run(holder, config, report):
    """Construct the real gateway, then connect and acknowledge subscriptions.

    The domain factory must return existing server-owned reconciliation bindings;
    empty bindings are refused rather than silently disabling owner correlation.
    Broker readiness means accepted CONNACK and actual accepted SUBACKs, not
    proof that an ACL permits every required publication or subscription.
    """
    from iot.f02_b23_executor import SimulationExecutor
    from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping, install
    from iot.f04_gateway import Gateway
    from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
    from iot.f04_runtime import ContinuousRuntime

    if holder.assignment.environment != 'broker':
        raise ValueError('supervised MQTT gateway requires broker assignment')

    # GC-S17-R2: the F03 authority resolution is BOUND to the ledger this lease protects,
    # before anything is constructed, before readiness and before any protected effect. A
    # configured ledger that is not the admitted one is refused here -- two independently
    # valid ledgers must never let the gate authorize against an authority nobody holds.
    from services.g01.device_authority import (bind_admitted_ledger as _bind_admitted_ledger,
                                               live_authority as _bound_live_authority)
    admitted_ledger = _bind_admitted_ledger(holder)
    clock = lambda: datetime.now(timezone.utc)
    broker = dict(config['broker'])
    if broker.get('diagnostic_only') or broker.get('require_trusted_forwarding') is not True:
        raise ValueError('gateway requires trusted forwarding and effecting configuration')
    bc = BrokerConfig(**broker)
    if not bc.trusted_prefix or not bc.certfile or not bc.keyfile or not bc.client_id:
        raise ValueError('gateway mTLS identity and trusted forwarding are required')
    subscriptions = config['subscriptions']
    if not isinstance(subscriptions, list) or not subscriptions:
        raise ValueError('at least one trusted subscription is required')
    if any(not isinstance(s, str) or not s.startswith(bc.trusted_prefix) for s in subscriptions):
        raise ValueError('subscription must use trusted forwarding namespace')
    enrollments = [EnrollmentMapping(**x) for x in config['enrollments']]
    if not enrollments:
        raise ValueError('explicit broker enrollments are required')
    verifier = BrokerVerifier(enrollments=enrollments, clock=clock)
    install(verifier)
    domains = _load_factory(config['domain_factory'])(holder, config.get('domain_config', {}), clock)
    if not isinstance(domains, dict) or not domains:
        raise ValueError('explicit nonempty domain reconciliation bindings are required')
    transport = MqttTransport(config=bc, verifier=verifier, clock=clock)

    # GC-S15 §3: G01 authorization is REQUIRED at this entry, not offered as an option.
    #
    # This is the operational gateway: the only configuration that runs against a real
    # broker as a supervised process. A device telemetry or heartbeat delivery reaches
    # ``Gateway.ingest`` only after the G01 gate has authorized the identity the broker
    # established, and the gate -- not the gateway -- derives the F02 principal, so the
    # broker's single-use attestation is redeemed exactly once per delivery.
    #
    # There is deliberately no configuration key that turns this off: a deployment that
    # asked for an unauthorized operational ingress would be asking for a different
    # product, so the request is refused rather than honoured.
    if 'g01_authorization' in config and config['g01_authorization'] not in (True, {}):
        raise ValueError('G01 authorization cannot be disabled for the operational gateway')
    from services.g01.connected_ingress import ConnectedIngressRefused, authorize_delivery
    from services.g01.device_authority import binding_for as _g01_binding_for
    from services.g01.device_authority import binding_ordering_guard as _g01_ordering_guard

    def g01_gate(delivery):
        "Authorize one operational delivery as a G01 device operation."
        return authorize_delivery(delivery, environment='broker')

    def g01_binding_reader(node_id):
        """Server-owned re-read of the G01 ownership binding at the mutation boundary.

        GC-S17 CP02: F02 calls this inside its own write transaction, so a revocation that
        committed before that point refuses the mutation. It is the accepted read-only
        ``g01-device-binding-for`` operation, not a new one, and it is injected here -- the
        operational entry -- so no caller of ``submit_ingest`` can choose a different
        reader or omit the check.
        """
        return _g01_binding_for(node_id)

    def g01_live_authority_reader(node_id):
        """Server-owned re-read of the LIVE F03 authority at the mutation boundary.

        GC-S17-R1: the sealed authorization carries the F03 boot, session, credential and
        revisions the gate saw. This re-reads the ledger's own revision-ordered current
        authority inside F02's transaction, so an F03 transition committed after the gate
        is refused instead of being ignored.

        GC-S17-R2: the path is the one bound to the admitted lease, passed explicitly, so
        the boundary cannot resolve a different ledger than the gate did.
        """
        return _bound_live_authority(node_id, db_path=admitted_ledger)

    def g01_ordering_guard():
        """The cross-store writer exclusion held from the last read to the F02 commit.

        GC-S17-R1: F02's ``BEGIN IMMEDIATE`` locks only F02's database, so the G01 store is
        held by its own mechanism (allocation admission + ``BEGIN IMMEDIATE``) for the
        duration of the boundary. A revocation either committed before it -- and is seen by
        the reads inside -- or waits for it and is ordered after the delivery.
        """
        return _g01_ordering_guard()

    # GC-G02 S03 / CP01: the operational scheduler composition.
    #
    # Central's finding: the typed owner-thread projection existed, but the production
    # entry never supplied the submitter, so the composition was only ever proven from a
    # test-owned worker. The composition below is the gateway's own: it submits to THIS
    # executor -- the process's single F02 owner -- and it adds no database owner, no
    # second scheduler and no HTTP dependency. It is optional in configuration and
    # mandatory in behaviour once configured: a composition that cannot be admitted
    # (no allocation, no authority, no installed store) refuses at startup.
    scheduler_config = config.get('scheduler')
    composition = None
    prepared = None
    projection_guard = None
    if scheduler_config:
        from services.g02.gateway_composition import SchedulerComposition as _Composition
        prepared = _Composition(scheduler_config, clock=clock, report=report)
        # The guard must be installed on the executor at construction: a boundary that can
        # be attached later would be a boundary an operator could forget.
        projection_guard = prepared.guard

    # GC-G02-S03-R1: the approved freshness policy is selected by trusted deployment
    # configuration (never by a scheduler request), so the owner thread projects real
    # channel freshness instead of running with no policy at all.
    projection_policy = None
    selector = config.get('projection_policy')
    if selector is not None:
        from iot.f02c_contracts import select_approved_policy
        projection_policy = select_approved_policy(selector)

    try:
        with SimulationExecutor(config['f02_root'], environment='broker', capacity=8,
                                require_g01_authorization=True,
                                g01_binding_reader=g01_binding_reader,
                                g01_live_authority_reader=g01_live_authority_reader,
                                g01_ordering_guard=g01_ordering_guard,
                                projection_guard=projection_guard,
                                projection_policy=projection_policy) as executor:
            gateway = Gateway(executor=executor, environment='broker', transport=transport,
                clock=clock, ledger_conn=holder, node_topics=config['node_topics'],
                backend_root=config['backend_root'], domain_domains=domains,
                enforce_preflight=True, ingress_authorizer=g01_gate)
            runtime = ContinuousRuntime(gateway=gateway, transport=transport, clock=clock,
                max_loops=int(config.get('max_loops', 200)),
                receive_timeout_s=float(config.get('receive_timeout_s', 0.25)))
            report('GATEWAY_INITIALIZED')
            transport.connect()
            for topic in subscriptions:
                transport.subscribe(topic, qos=1)
            signal.signal(signal.SIGTERM, lambda signum, frame: runtime.stop())
            if transport._closed or not transport._connected:
                raise RuntimeError('broker connection ended before readiness')
            report('BROKER_SUBSCRIPTIONS_READY')
            # Started only after the broker is ready and subscriptions are accepted, so the
            # supervisor's readiness contract is unchanged: every scheduled occurrence is
            # produced by a gateway that is provably connected.
            if prepared is not None:
                composition = prepared.start(executor)
            runtime.run()
    finally:
        if composition is not None:
            composition.stop()
        # Unlike runtime.close(), do not suppress an unsuccessful transport close.
        # The F03 sender interlock must keep ownership from being cleanly released
        # while any bound transport could still publish.
        transport.close()
