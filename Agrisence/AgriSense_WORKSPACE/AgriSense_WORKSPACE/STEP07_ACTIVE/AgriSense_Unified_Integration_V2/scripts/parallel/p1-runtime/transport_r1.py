"""One synthetic MQTT 5 delivery/denial control, using the historical TLS harness."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time

from observe_owned import cleanup, database_guard, delivery_ok, listener, snapshot

BACKEND = Path(__file__).resolve().parents[3]
TOPIC = 'agrisense/down/n2'


def main():
    q = Path(sys.argv[1]); broker = q / 'mosquitto-2.0.23/src/mosquitto'
    repo = next(d for d in BACKEND.parents if (d / '.git').exists())
    if q.resolve() != q or q.stat().st_uid != os.getuid() or q.stat().st_mode & 0o077 or repo in (q, *q.parents):
        raise SystemExit('invalid private broker prefix')
    os.umask(0o077)
    sys.path.insert(0, str(BACKEND))
    sys.path.append(str(q / 'client/lib/python3.12/site-packages'))
    baseline = snapshot(os.getpid()); result = {'controller_baseline': baseline}
    clients = {}; port = None; broker_live = None; harness = None; controller_live = None
    with tempfile.TemporaryDirectory(prefix='p1-r1-mqtt-') as scratch:
        a = Path(scratch)
        os.environ['AGRISENSE_DB_PATH'] = str(a / 'unused.sqlite3')
        from scripts.f04_broker.broker_harness import BrokerHarness
        from tests.f04_broker_support import client_connect
        import paho.mqtt.client as mqtt

        lock = threading.Lock(); changes = threading.Condition(lock)
        received = {'d1': [], 'd2': []}; disconnected = []
        subs = {}; pubs = {}

        def store(dest, key, value):
            with changes:
                dest[key] = value
                changes.notify_all()

        def wait(predicate):
            with changes:
                if not changes.wait_for(predicate, timeout=6):
                    raise RuntimeError('MQTT acknowledgement timed out')

        def message(role, msg):
            with changes:
                received[role].append((time.monotonic(), msg.topic, bytes(msg.payload)))
                changes.notify_all()

        def disconnect(role, reason):
            with changes:
                disconnected.append((role, time.monotonic(), reason.value))
                changes.notify_all()

        try:
            harness = BrokerHarness(directory=a/'broker', devices=[('d1','device-one'),('d2','device-two')],
                                    mosquitto=str(broker), node_for=lambda d: 'n' if d == 'd1' else 'n2')
            run = harness.start(timeout_s=8); port = run.port
            broker_live = snapshot(run.process.pid, a)
            result.update(broker_live=broker_live, expected_port=port, version=run.version)
            if not listener(broker_live, port) or broker_live['exe'] != str(broker) or not database_guard(broker_live, None):
                raise RuntimeError('broker listener, executable or database descriptor mismatch')
            for role in ('d2', 'd1', 'gateway'):
                cert, key = ((run.gateway_cert, run.gateway_key) if role == 'gateway' else (run.device_certs[role], run.device_keys[role]))
                c = clients[role] = client_connect(run, device_cert=cert, device_key=key, client_id='p1-r1-'+role, session_expiry_s=0)
                c.on_disconnect = lambda c,u,f,r,p,role=role: disconnect(role,r)
                c.reconnect_delay_set(min_delay=30, max_delay=30)
                c.on_subscribe = lambda c,u,m,r,p,role=role: store(subs,(role,m),[x.value for x in r])
                c.on_publish = lambda c,u,m,r,p: store(pubs,m,r.value)
                if role != 'gateway':
                    c.on_message = lambda c,u,m,role=role: message(role,m)
            for role in ('d2','d1'):
                rc, mid = clients[role].subscribe(TOPIC,qos=1)
                if rc != 0:
                    raise RuntimeError(f'subscribe send failed: {role}')
                wait(lambda: (role,mid) in subs)
                codes = subs[(role,mid)]
                result.setdefault('suback',{})[role] = dict(mid=mid,codes=codes)
                if codes not in ([[1]] if role == 'd2' else [[1],[0x87]]):
                    raise RuntimeError(f'unexpected SUBACK: {role}')
            profiles = {role: dict(protocol=int(c.protocol), tls=c.socket().version(), peer_verified=bool(c.socket().getpeercert()), connected=c.is_connected()) for role,c in clients.items()}
            result['connections'] = profiles
            if not all(p['protocol']==int(mqtt.MQTTv5) and p['tls'] in ('TLSv1.2','TLSv1.3') and p['peer_verified'] and p['connected'] for p in profiles.values()):
                raise RuntimeError('validated MQTT 5 connections required')
            controller_live = snapshot(os.getpid(), a)
            broker_live = next(p for p in controller_live['children'] if p['pid'] == run.process.pid)
            result.update(controller_live=controller_live, broker_live=broker_live)
            if not listener(broker_live, port) or not database_guard(controller_live, None):
                raise RuntimeError('live observation changed')
            if '--fail' in sys.argv and not listener(broker_live, port + 1):
                raise RuntimeError('deliberate incorrect listener port after clients connected')
            payload = b'cp05-r1-synthetic:' + secrets.token_bytes(24)
            original_socket = clients['d1'].socket()
            start = time.monotonic()
            info = clients['gateway'].publish(TOPIC,payload,qos=1)
            info.wait_for_publish(timeout=6)
            wait(lambda: info.mid in pubs)
            result['puback'] = dict(mid=info.mid, code=pubs[info.mid], published=info.is_published())
            if not info.is_published() or pubs[info.mid] != 0:
                raise RuntimeError('successful QoS 1 PUBACK required')
            continuous = True
            while time.monotonic() - start < 5:
                continuous &= clients['d1'].is_connected() and clients['d1'].socket() is original_socket
                time.sleep(.025)
            with lock:
                end = time.monotonic()
                continuous &= not disconnected and clients['d1'].is_connected() and clients['d1'].socket() is original_socket
                # Require exactly one rightful delivery and compare the bytes before hashing.
                got = [m for m in received['d2'] if m[1] == TOPIC and start <= m[0] <= end]
                unauthorized = sum(m[1] == TOPIC for m in received['d1'])
                match = len(got) == 1 and got[0][2] == payload
                result.update(observation_start=start, observation_end=end, seconds=end-start,
                              rightful_timestamp=got[0][0] if got else None, rightful_payload_match=match,
                              expected_sha256=hashlib.sha256(payload).hexdigest(),
                              received_sha256=hashlib.sha256(got[0][2]).hexdigest() if got else None,
                              unauthorized_count=unauthorized, unauthorized_continuity=continuous)
            if not delivery_ok(end-start, match, unauthorized, continuous):
                raise RuntimeError('fixed-window delivery gate failed')
        except Exception as exc:
            result['first_failure'] = f'{type(exc).__name__}: {exc}'
        finally:
            cleanup_errors = []
            for role,c in clients.items():
                try:
                    c.disconnect()
                    c.loop_stop()
                    if c.socket() is not None or c.is_connected() or c._thread is not None:
                        raise RuntimeError('socket or network loop remains')
                    # Paho 2.1 retains its wakeup pair until reset/destruction.
                    c._reset_sockets(sockpair_only=True)
                except Exception as exc:
                    cleanup_errors.append(f'{role}: {type(exc).__name__}')
            if harness and harness._proc:
                try:
                    result['broker_stop'] = harness.stop(timeout_s=4)
                except Exception as exc:
                    cleanup_errors.append(f'broker: {type(exc).__name__}')
                finally:
                    harness._proc.stdout.close()
            result['cleanup_errors'] = cleanup_errors
            result['cleanup'] = cleanup(baseline, broker_live, port, a, controller_live)
    result.update(disposable_pki_removed=not (a/'broker/pki').exists(), scratch_removed=not a.exists())
    passed = not result.get('first_failure') and not result['cleanup_errors'] and all((result['cleanup']['pass_'],result['scratch_removed'],result['disposable_pki_removed']))
    result['disposition'] = 'PASS' if passed else 'FAIL'
    print(json.dumps(result,indent=2))
    return 0 if passed else 17


if __name__ == '__main__':
    raise SystemExit(main())
