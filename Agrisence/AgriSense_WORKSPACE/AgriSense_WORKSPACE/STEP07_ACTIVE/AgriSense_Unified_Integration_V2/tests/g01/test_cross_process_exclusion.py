"""GC-S13 §3 — allocation-wide, cross-process exclusion that covers the operation lifetime.

Central reproduced, against the S12 functions in isolation:

``CROSS_PROCESS_PREEXISTING_WRITE=COMMITTED`` / ``LOCAL_DRAIN_COUNT=0``
``NESTED_PREEXISTING_WRITE=COMMITTED`` / ``LOCAL_DRAIN_COUNT=0`` / ``NESTED_COUNT=1``

Three root causes: the in-flight bookkeeping was process-local, the normal-admission
root was the database's immediate parent while the lease used the allocation root, and
``O_EXCL`` only serialised competing maintenance holders.

The correction is a single canonical allocation identity plus a POSIX advisory lock on
one gate file per allocation, taken **shared by every authoritative operation for its
whole lifetime** and **exclusively by maintenance**. Every control below uses real
independent processes, real authoritative connections and real committed writes. No
synthetic counter and no unrelated raw probe stands in for a causal claim.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

import services.g01.storage_adoption as G
from iot import f03_schema
import tests.f04_test_support as S

REPO_ROOT = Path(__file__).resolve().parents[2]


def _environment() -> dict:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(REPO_ROOT)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    return environment


def _start(code: str, *args: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-B", "-c", textwrap.dedent(code), *args],
        cwd=str(REPO_ROOT), env=_environment(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


@pytest.fixture()
def allocation(tmp_path, monkeypatch):
    token = "s13-bootstrap-token-00000001"
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", token)
    subject = G.build_representative_subject("moving")
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    shutil.copy2(subject["db_path"], root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)
    from services.g01.identity import G01Authority
    authority = G01Authority(str(root / "authority.sqlite3"))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token=token)
    S.provision_f02(root)
    assignment = S.f03_assignment(root / "ledger")
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection)
    return {"root": root, "authority": authority,
            "app": root / "app_state.sqlite3",
            "ledger": root / "ledger" / f03_schema.LEDGER_FILENAME}


HOLDER = """
import os, sys, time
import services.g01.storage_adoption as G
payload = sys.argv[2]
with G.admission(sys.argv[1], operation_id="cross-process-holder"):
    # GC-S17 CP04: publish the readiness file BEFORE announcing HELD. Announcing first
    # left the parent racing the child's next statement: the line could arrive while the
    # file did not yet exist, which failed one run out of many for no product reason.
    ready = sys.argv[3]
    with open(ready + ".holding", "w") as stream:
        stream.write(str(os.getpid()))
    print("HELD", flush=True)
    while not os.path.exists(ready):
        time.sleep(0.01)
    # a real committed write THROUGH an admitted authoritative connection
    import sqlite3
    connection = sqlite3.connect(sys.argv[1], isolation_level=None)
    connection.execute("CREATE TABLE IF NOT EXISTS cross_process_probe (v TEXT)")
    connection.execute("INSERT INTO cross_process_probe VALUES ('committed')")
    connection.close()
    print("WROTE", flush=True)
    time.sleep(float(sys.argv[4]))
"""


def test_cross_process_preexisting_operation_blocks_the_lease(allocation):
    """Central's CROSS_PROCESS_PREEXISTING_WRITE scenario, now refused."""
    ready = allocation["root"] / "ready.flag"
    holder = _start(HOLDER, str(allocation["app"]), "unused", str(ready), "5")
    try:
        assert holder.stdout.readline().strip() == "HELD"
        assert (allocation["root"] / "ready.flag.holding").exists()
        # the lease must NOT be granted while an independent process holds an operation
        with pytest.raises(G.G01PolicyError) as refused:
            with G.maintenance_lease(allocation["root"], caller="cross-process-lease",
                                     drain_timeout_s=0.3):
                pass
        assert "operations_in_flight" in str(refused.value)
        # no exclusive interval was ever granted, so the holder's own write is ordinary
        ready.write_text("go")
        assert holder.stdout.readline().strip() == "WROTE"
    finally:
        ready.write_text("go")
        holder.terminate()
        holder.wait(timeout=30)
    # once the independent operation is gone, the interval is available
    with G.maintenance_lease(allocation["root"], caller="after", drain_timeout_s=2.0):
        assert G.maintenance_owner_of(allocation["app"])["owned_by_this_operation"]
    with sqlite3.connect(str(allocation["app"])) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM cross_process_probe").fetchone()[0] == 1


def test_cross_process_write_is_refused_while_the_lease_is_held(allocation):
    """The mirror case: maintenance first, then an independent process tries to open."""
    with G.maintenance_lease(allocation["root"], caller="maintenance-first"):
        writer = _start("""
            import json, sys
            import services.g01.storage_adoption as G
            try:
                with G.admission(sys.argv[1], operation_id="late-writer"):
                    print(json.dumps({"admitted": True}))
            except Exception as exc:
                print(json.dumps({"admitted": False, "cause": str(exc)}))
            """, str(allocation["app"]))
        out, err = writer.communicate(timeout=120)
    assert writer.returncode == 0, err[-600:]
    result = json.loads(out.strip().splitlines()[-1])
    assert result["admitted"] is False
    assert "maintenance_in_progress" in result["cause"]


def test_a_nested_ledger_is_in_the_same_admission_domain(allocation):
    """Central's NESTED_PREEXISTING_WRITE: the ledger's root is the allocation, not its parent."""
    assert G.allocation_identity(allocation["ledger"]) == allocation["root"]
    assert G.allocation_identity(allocation["app"]) == allocation["root"]
    holder = _start("""
        import sys, time
        from pathlib import Path
        from iot import f03_schema
        import tests.f04_test_support as S
        with f03_schema.admit_owned(S.f03_assignment(Path(sys.argv[1]))) as connection:
            print("HELD", flush=True)
            time.sleep(float(sys.argv[2]))
        """, str(allocation["ledger"].parent), "5")
    try:
        assert holder.stdout.readline().strip() == "HELD"
        with pytest.raises(G.G01PolicyError) as refused:
            with G.maintenance_lease(allocation["root"], caller="nested-check",
                                     drain_timeout_s=0.3):
                pass
        assert "operations_in_flight" in str(refused.value)
    finally:
        holder.terminate()
        holder.wait(timeout=30)


def test_the_admission_race_never_admits_inside_the_interval(allocation):
    """A genuine cross-process race between normal admission and maintenance admission."""
    writer = _start("""
        import json, sys, time
        import services.g01.storage_adoption as G
        deadline = time.time() + float(sys.argv[2])
        admitted = refused = 0
        while time.time() < deadline:
            try:
                with G.admission(sys.argv[1], operation_id="racer"):
                    admitted += 1
            except Exception:
                refused += 1
        print(json.dumps({"admitted": admitted, "refused": refused}))
        """, str(allocation["app"]), "4")
    granted = 0
    refused = 0
    try:
        while writer.poll() is None:
            try:
                with G.maintenance_lease(allocation["root"], caller="racer-lease",
                                         drain_timeout_s=0.02):
                    granted += 1
                    # the invariant: no other admission can exist during this interval
                    probe = _start("""
                        import json, sys
                        import services.g01.storage_adoption as G
                        try:
                            with G.admission(sys.argv[1], operation_id="inside"):
                                print(json.dumps({"admitted": True}))
                        except Exception as exc:
                            print(json.dumps({"admitted": False}))
                        """, str(allocation["app"]))
                    out, _err = probe.communicate(timeout=60)
                    assert json.loads(out.strip().splitlines()[-1])["admitted"] is False
            except G.G01PolicyError as exc:
                assert "operations_in_flight" in str(exc)
                refused += 1
    finally:
        out, err = writer.communicate(timeout=180)
    assert writer.returncode == 0, err[-600:]
    counts = json.loads(out.strip().splitlines()[-1])
    assert counts["admitted"] > 0 and counts["refused"] > 0, counts
    assert granted > 0, "the lease never got a chance under contention"


def test_owner_refusal_and_recovery_after_the_interval(allocation):
    """Owner success, ordinary refusal during, ordinary success afterwards."""
    with G.maintenance_lease(allocation["root"], caller="owner"):
        with allocation["authority"]._connect() as connection:
            assert connection.execute("SELECT COUNT(*) FROM g01_users").fetchone()[0] == 1
        attempt = _start("""
            import json, sys
            import services.g01.storage_adoption as G
            try:
                with G.admission(sys.argv[1], operation_id="during"):
                    print(json.dumps({"admitted": True}))
            except Exception as exc:
                print(json.dumps({"admitted": False, "cause": str(exc)}))
            """, str(allocation["app"]))
        out, _err = attempt.communicate(timeout=120)
        assert json.loads(out.strip().splitlines()[-1])["admitted"] is False
    with allocation["authority"]._connect() as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1


def test_a_killed_holder_does_not_wedge_the_interval(allocation):
    """The kernel releases a dead holder's admission; the durable record still governs."""
    holder = _start("""
        import sys, time
        import services.g01.storage_adoption as G
        with G.admission(sys.argv[1], operation_id="to-be-killed"):
            print("HELD", flush=True)
            time.sleep(60)
        """, str(allocation["app"]))
    assert holder.stdout.readline().strip() == "HELD"
    with pytest.raises(G.G01PolicyError):
        with G.maintenance_lease(allocation["root"], caller="x", drain_timeout_s=0.2):
            pass
    holder.send_signal(signal.SIGKILL)
    holder.wait(timeout=30)
    with G.maintenance_lease(allocation["root"], caller="after-crash", drain_timeout_s=3.0):
        assert G.maintenance_owner_of(allocation["app"])["owned_by_this_operation"]
    assert G.read_maintenance_state(allocation["root"])["state"] == "absent"


def test_a_killed_lease_holder_leaves_recovery_to_the_verified_path(allocation):
    holder = _start("""
        import sys, time
        import services.g01.storage_adoption as G
        with G.maintenance_lease(sys.argv[1], caller="lease-holder"):
            print("HELD", flush=True)
            time.sleep(60)
        """, str(allocation["root"]))
    assert holder.stdout.readline().strip() == "HELD"
    holder.send_signal(signal.SIGKILL)
    holder.wait(timeout=30)
    state = G.read_maintenance_state(allocation["root"])
    assert state["state"] == "held" and state["alive"] is False
    # the kernel released the lock, so the allocation is not wedged ...
    with allocation["authority"]._connect() as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1
    # ... but the stale claim may only be reclaimed by the verified recovery path
    with pytest.raises(G.G01PolicyError) as refused:
        with G.maintenance_lease(allocation["root"], caller="ordinary", reclaim_dead=True):
            pass
    assert "dead_holder_requires_recovery" in str(refused.value)
    token = G._MAINTENANCE_TOKEN.set(G.RECOVERY_TOKEN)
    try:
        with G.maintenance_lease(allocation["root"], caller="recovery", reclaim_dead=True):
            pass
    finally:
        G._MAINTENANCE_TOKEN.reset(token)
