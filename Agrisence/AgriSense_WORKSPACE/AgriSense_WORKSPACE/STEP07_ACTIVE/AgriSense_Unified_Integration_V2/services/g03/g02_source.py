"""Read-only view of the durable G02 camera requests G03 consumes.

G03 is a *consumer*, not a second scheduler: it opens the allocation's scheduler store
read-only, on a declared operation id, and never writes a row there. That is what keeps the
accepted G02 semantics intact -- a pending request stays pending in G02's own accounting, and
any downstream fact G03 establishes lives in G03's store.

GC-G03-S02: the open goes through the accepted ``ManagedSqliteOpener`` (the same instrumentation
every other managed open in the product uses), and the connection is put in ``query_only``
mode before any statement runs. The previous version opened a ``mode=ro`` URI directly, which
was read-only but invisible to the A6 population -- an operation the reconciled census could
never have seen. Read-only is now *enforced by the connection* and the open is *observed*.
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3

from services.g02.schema import STORE_FILENAME as SCHEDULER_DB_NAME
from services.g03.constants import OP_G02_REQUEST_READ, REQUEST_NOT_FOUND
from services.g03.errors import G03Refused


class G02RequestSource:
    """The durable camera requests of one allocation, read only."""

    def __init__(self, allocation_root: str, *, observer=None, opener=None,
                 campaign_id: str | None = None):
        self.root = os.path.abspath(str(allocation_root))
        self.db_path = os.path.join(self.root, SCHEDULER_DB_NAME)
        self._observer = observer
        self._opener = opener
        self._campaign_id = campaign_id or f"g03-g02-source:{os.getpid()}"

    # -- connection -------------------------------------------------------- #
    def _ledger(self):
        if self._opener is not None:
            return self._opener
        from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

        return ManagedSqliteOpener(campaign_id=self._campaign_id)

    @contextlib.contextmanager
    def _connection(self):
        if not os.path.isfile(self.db_path):
            raise G03Refused("SCHEDULER_STORE_ABSENT",
                             f"no installed scheduler store at {self.db_path}")
        if self._observer is not None:
            self._observer(OP_G02_REQUEST_READ, self.db_path)
        with self._ledger().managed_connection(
                self.db_path, operation_id=OP_G02_REQUEST_READ, isolation_level=None,
                commit_on_success=False) as connection:
            connection.row_factory = sqlite3.Row
            # G03 may not write G02's store: the connection is not merely opened read-only by
            # convention, it is incapable of a write statement.
            connection.execute("PRAGMA query_only=ON")
            yield connection

    # -- reads ------------------------------------------------------------- #
    def pending_requests(self) -> list[dict]:
        """Every request G02 recorded as pending, in durable order."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT request_id FROM g02_camera_request WHERE state='pending_consumer'"
                " ORDER BY requested_at_utc, request_id").fetchall()
        return [self.request(row["request_id"]) for row in rows]

    def request(self, request_id: str | None = None, *, capture_id: str | None = None) -> dict:
        """One request, by request identity or by its server-derived capture identity."""
        with self._connection() as connection:
            if request_id is not None:
                row = connection.execute(
                    "SELECT * FROM g02_camera_request WHERE request_id=?",
                    (request_id,)).fetchone()
            elif capture_id is not None:
                rows = connection.execute(
                    "SELECT * FROM g02_camera_request WHERE capture_identity=?",
                    (capture_id,)).fetchall()
                row = rows[0] if len(rows) == 1 else None
            else:
                raise G03Refused(REQUEST_NOT_FOUND, "no request identity was given")
        if row is None:
            raise G03Refused(REQUEST_NOT_FOUND,
                             f"no durable camera request for {request_id or capture_id!r}")
        return self._shape(row)

    def job(self, job_id: str) -> dict:
        """The scheduler job that produced the request: its recorded grant and scope."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT job_id, job_family, mode, scope_farm, scope_plot, scope_resource,"
                " subject, authz_session, fence, attempt_count, state, payload_json,"
                " idempotency_key FROM g02_job WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            raise G03Refused(REQUEST_NOT_FOUND, f"no scheduler job {job_id!r}")
        return {"job_id": row["job_id"], "job_family": row["job_family"], "mode": row["mode"],
                "farm": row["scope_farm"], "plot": row["scope_plot"],
                "resource": row["scope_resource"], "subject": row["subject"],
                "authz_session": row["authz_session"], "fence": row["fence"],
                "attempt_count": row["attempt_count"], "state": row["state"],
                "idempotency_key": row["idempotency_key"],
                "payload": json.loads(row["payload_json"] or "{}")}

    # -- shape ------------------------------------------------------------- #
    @staticmethod
    def _shape(row: sqlite3.Row) -> dict:
        detail = json.loads(row["detail_json"] or "{}")
        return {
            "request_id": row["request_id"],
            "job_id": row["job_id"],
            "capture_identity": row["capture_identity"],
            "inference_identity": row["inference_identity"],
            "farm": row["scope_farm"],
            "plot": row["scope_plot"],
            "state": row["state"],
            "consumer_state": row["consumer_state"],
            "requested_at_utc": row["requested_at_utc"],
            "detail": detail,
            "binding": detail.get("capture_binding") or {},
            "contract_version": detail.get("contract_version"),
        }


__all__ = ["G02RequestSource"]
