"""Actual connected STOP-conflict causality; injected rows are not device claims."""
from iot import f03_inbox, f04_recovery_index
from test_f04_normal_receiver_reconcile import _normal_run
from test_f04_pump_lifecycle import _iso


def _append_competing_stop(ledger, run, stop, authority, clock):
    f04_recovery_index.install_owned(ledger)
    # Disposable, explicitly injected applied state result to challenge conflict
    # detection. It is not authenticated or a real device observation.
    f03_inbox._store(ledger,receipt_id='zz-injected-competing-stop',kind='result',
        command_id=stop.command_id,command_sha256=stop.command_sha256,
        payload={'observed_at_utc':'9999-12-31T23:59:59Z','outcome':'failed'},
        now_utc=_iso(clock()),applied=True)
    assert len(f04_recovery_index.stop_states(ledger,stop.command_id))==2


def test_connected_late_stop_conflict_refuses_measurement_and_debit(tmp_path, f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,confirm_fault='before',
                recovery_hook=_append_competing_stop,expect_stop_conflict=True)


def test_connected_conflict_suppression_mutation_causes_wrong_confirmation(tmp_path, f04_plugin_path, monkeypatch):
    original=f04_recovery_index.stop_states
    def mutant(conn, command_id):
        return original(conn,command_id)[:1]
    monkeypatch.setattr(f04_recovery_index,'stop_states',mutant)
    # Insert the competing result using the unmutated selector in the hook.
    def injected(ledger,run,stop,authority,clock):
        f04_recovery_index.install_owned(ledger)
        f03_inbox._store(ledger,receipt_id='zz-injected-competing-stop',kind='result',
            command_id=stop.command_id,command_sha256=stop.command_sha256,
            payload={'observed_at_utc':'9999-12-31T23:59:59Z','outcome':'failed'},
            now_utc=_iso(clock()),applied=True)
        assert len(original(ledger,stop.command_id))==2
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,confirm_fault='before',
                recovery_hook=injected)


def test_connected_incomplete_selection_mutation_strands_qualified_receipt(tmp_path, f04_plugin_path, monkeypatch):
    original=f04_recovery_index.candidate
    def omit_measurement(conn, command_id, kind):
        return None if kind=='operation_evidence' else original(conn,command_id,kind)
    monkeypatch.setattr(f04_recovery_index,'candidate',omit_measurement)
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,confirm_fault='before',
                expect_selection_mutation=True)


def test_connected_recovery_fair_to_ineligible_and_oversized_linked_histories(tmp_path, f04_plugin_path):
    from iot import f03_domain, f03_ledger
    from test_f04_d37_connected_stress import _populate_owned_history
    def inject(ledger,run,stop,authority,clock):
        _populate_owned_history(ledger,run,stop,authority,clock)
        links=f03_domain.DomainLinkStore(ledger); now=_iso(clock())
        ledger.execute('BEGIN IMMEDIATE')
        try:
            for i in range(20):
                command_id=f'000-history-{i:05d}'
                cmd=f03_ledger.get_command(ledger,command_id)
                links.record_intent(command_id=command_id,resource_key=cmd.resource_key,
                    event_id=f03_domain.correlation_event_id(command_id),now_utc=now)
                links.record_resolution(command_id=command_id,operation_id=cmd.operation_id,
                                        duplicate=False,now_utc=now)
                # Injected stress row, deliberately linked to a nonexistent owner
                # operation; it does not claim an authenticated device effect.
                f03_inbox._store(ledger,receipt_id=f'stress-ack-{i}',kind='ack',
                    command_id=command_id,command_sha256=cmd.command_sha256,
                    payload={'status':'received'},now_utc=now,applied=True)
                if i==0:
                    for j in range(5000):
                        f03_inbox._store(ledger,receipt_id=f'stress-ineligible-{j:05d}',kind='result',
                            command_id=command_id,command_sha256=cmd.command_sha256,
                            payload={'evidence_kind':'operation_evidence','delivered_ml':None,'stress':j},
                            now_utc=now,applied=False)
            ledger.commit()
        except BaseException:
            ledger.rollback()
            raise
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,confirm_fault='before',
                recovery_hook=inject)
