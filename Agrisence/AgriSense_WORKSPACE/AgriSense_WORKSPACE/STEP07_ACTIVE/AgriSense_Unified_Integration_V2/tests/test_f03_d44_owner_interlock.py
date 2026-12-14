"""F03 owner lifetime interlock: no F04 imports, no authority grant."""
import os
import threading

import pytest
from iot.f03_schema import OwnershipRecordError, require_live_owned_handle
from test_f04_owner_stop_admission import world


def test_owner_close_refuses_bound_consumer_until_exact_release(world):
    _, owner, _, _, _, _ = world
    first, other = object(), object()
    owner.bind_lifetime_consumer(first)
    owner.bind_lifetime_consumer(first)
    with pytest.raises(OwnershipRecordError, match='another lifetime consumer'):
        owner.bind_lifetime_consumer(other)
    with pytest.raises(OwnershipRecordError, match='identity mismatch'):
        owner.release_lifetime_consumer(other)
    with pytest.raises(OwnershipRecordError, match='close effecting transport'):
        owner.close()
    assert require_live_owned_handle(owner, consumer='control') is owner
    owner.release_lifetime_consumer(first)
    owner.close()
    with pytest.raises(OwnershipRecordError, match='closed or inherited'):
        owner.bind_lifetime_consumer(first)


def test_close_and_bind_race_does_not_allow_both(world):
    _, owner, _, _, _, _ = world
    first = object(); barrier=threading.Barrier(2); bound=[]; errors=[]
    def bind():
        barrier.wait()
        try:
            owner.bind_lifetime_consumer(first); bound.append(True)
        except OwnershipRecordError:
            errors.append(True)
    worker=threading.Thread(target=bind); worker.start(); barrier.wait()
    try:
        owner.close(); closed=True
    except OwnershipRecordError:
        closed=False
    worker.join(5); assert not worker.is_alive()
    assert bool(bound) != closed
    if bound:
        assert not errors and require_live_owned_handle(owner, consumer='control') is owner
        owner.release_lifetime_consumer(first); owner.close()
    else:
        assert errors and closed


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='requires POSIX fork')
def test_inherited_handle_cannot_admit_bind_or_close(world):
    _, owner, _, _, _, _ = world
    r,w=os.pipe(); pid=os.fork()
    if pid==0:
        os.close(r); results=[]
        for action in (lambda:require_live_owned_handle(owner, consumer='fork'),
                       lambda:owner.bind_lifetime_consumer(object()), owner.close):
            try:
                action(); results.append('unexpected-success')
            except OwnershipRecordError:
                results.append('refused')
        os.write(w, ','.join(results).encode()); os._exit(0)
    os.close(w)
    output=os.read(r,100); os.close(r); _,status=os.waitpid(pid,0)
    assert os.waitstatus_to_exitcode(status)==0 and output==b'refused,refused,refused'
    assert require_live_owned_handle(owner, consumer='parent') is owner
