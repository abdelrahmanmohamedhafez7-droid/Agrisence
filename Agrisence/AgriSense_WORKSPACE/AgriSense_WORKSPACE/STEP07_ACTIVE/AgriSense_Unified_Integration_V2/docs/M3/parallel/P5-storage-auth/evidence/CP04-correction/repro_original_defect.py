from scripts.parallel.p5_storage_auth import (
    cp02_fixture_db as fx,
    cp02_authorization as az,
    cp02_interface as it,
    cp02_revocation as rev,
    cp04_backup as backup,
    cp04_restore as restore,
    cp04_interface as iface,
)
from scripts.parallel.p5_storage_auth.cp02_principal import (
    FixturePrincipalProvider,
)
import shutil

fixture = fx.create_fixture()
roots = []

def protected_read(path, correlation):
    conn = fx.open_connection(path)
    try:
        result = az.op_detail(
            conn,
            provider=FixturePrincipalProvider(),
            context_ref=fx.CTX_BOB,
            claims=it.RequestClaims(
                tenant_id="p5-ta",
                farm_id="f1",
                plot_id="p1",
                crop_session_id="c1",
                record_id="rec-1",
            ),
            now_tick=50,
            correlation_id=correlation,
        )
        return (
            result.allowed,
            result.decision.reason_class,
            result.value is not None,
        )
    finally:
        conn.close()

try:
    source = fixture["db_path"]

    bk = backup.backup_snapshot(
        source,
        snapshot_at_utc="2026-12-14T00:00:00Z",
    )
    roots.append(bk["backup_root"])

    rev.revoke_membership_on_connection(source, "m-bob")

    print("CURRENT", protected_read(source, "review-current"))

    pending = restore.restore_backup(
        bk["backup_root"],
        expected_manifest_sha256=bk["manifest_sha256"],
        current_authority_path=source,
    )
    roots.append(pending["restored_root"])

    print(
        "PENDING",
        pending["activation"]["activation_state"],
        pending["authority_activated"],
        protected_read(pending["restored_db_path"], "review-pending"),
    )

    record = {
        "record_schema": iface.BACKUP_AUTHORITY_RECORD_SCHEMA,
        "restored_authority_digest": pending["activation"]["restored_authority_digest"],
        "current_authority_digest": pending["activation"]["current_authority_digest"],
        "evidence_source": "independent-fixture",
        "fixture_only": True,
        "outcome": "reconciled_current_authority_applied",
    }

    reconciled = restore.restore_backup(
        bk["backup_root"],
        expected_manifest_sha256=bk["manifest_sha256"],
        current_authority_path=source,
        reconciliation_record=record,
    )
    roots.append(reconciled["restored_root"])

    print(
        "RECONCILED",
        reconciled["activation"]["activation_state"],
        reconciled["authority_activated"],
        protected_read(reconciled["restored_db_path"], "review-reconciled"),
    )

finally:
    for root in roots:
        shutil.rmtree(root, ignore_errors=True)
    fx.dispose_fixture_root(fixture["root"])
