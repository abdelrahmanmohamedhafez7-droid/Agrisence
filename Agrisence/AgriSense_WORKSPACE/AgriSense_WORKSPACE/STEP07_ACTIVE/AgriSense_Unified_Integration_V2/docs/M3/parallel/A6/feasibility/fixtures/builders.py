"""Synthetic nonempty fixtures derived from pinned production source structures.

The DDL comes from feasibility/fixtures/legacy_schema.json, generated at
authoring time from the pinned Git blobs. The runtime test process never
imports production modules.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

FIXTURE_DIR = Path(__file__).resolve().parent
SCHEMA_FIXTURE = FIXTURE_DIR / "legacy_schema.json"
TS = "2026-01-02T03:04:05Z"
TS2 = "2026-01-02T04:05:06Z"
TS3 = "2026-01-02T05:06:07Z"


def load_schema() -> dict:
    return json.loads(SCHEMA_FIXTURE.read_text(encoding="utf-8"))


def execute_script(conn: sqlite3.Connection, statements) -> None:
    for sql in statements:
        conn.execute(sql)


def build_greenhouse_legacy(conn: sqlite3.Connection) -> dict:
    """Nonempty M3-D/E legacy state using actual source DDL."""
    ddl = load_schema()["greenhouse_legacy"]["ddl"]
    order = [
        "irrigation_states", "irrigation_events", "vent_simulation_states",
        "vent_simulation_operations", "vent_simulation_events", "vent_overrides",
        "vent_override_events", "pump_simulation_operations",
        "pump_simulation_events", "pump_simulation_policies",
        "pump_simulation_cycles",
    ]
    for name in order:
        conn.execute(ddl[name])
    conn.execute(ddl["light_samples_legacy"])

    irrigation_state = {
        "daily_used_ml": 125.0, "cycle_used_ml": 250.0, "irrigating": False,
        "daily_date": "2026-01-02", "last_dose_time": TS2,
        "last_dose_ml": 125.0, "last_moisture_vwc_pct": 31.5,
    }
    conn.execute(
        "INSERT INTO irrigation_states(state_key,crop,medium,method,payload,updated_at) VALUES(?,?,?,?,?,?)",
        ("tomato|soil|drip|farm=farm-a|plot=plot-1", "tomato", "soil", "drip",
         json.dumps(irrigation_state, sort_keys=True), TS2),
    )
    conn.execute(
        "INSERT INTO irrigation_states(state_key,crop,medium,method,payload,updated_at) VALUES(?,?,?,?,?,?)",
        ("cucumber|coco|drip", "cucumber", "coco", "drip",
         json.dumps({"daily_used_ml": 0.0, "cycle_used_ml": 80.0, "irrigating": False}, sort_keys=True), TS),
    )
    conn.execute(
        "INSERT INTO irrigation_events(event_id,state_key,timestamp_utc,payload) VALUES(?,?,?,?)",
        ("evt-irrig-0001", "tomato|soil|drip|farm=farm-a|plot=plot-1", TS2,
         json.dumps({"delivered_ml": 125.0, "moisture_vwc_pct": 31.5}, sort_keys=True)),
    )
    conn.execute(
        "INSERT INTO irrigation_events(event_id,state_key,timestamp_utc,payload) VALUES(?,?,?,?)",
        ("evt-irrig-0002", "cucumber|coco|drip", TS,
         json.dumps({"delivered_ml": 80.0}, sort_keys=True)),
    )

    conn.execute(
        "INSERT INTO light_samples(kind,timestamp_utc,payload,created_at) VALUES(?,?,?,?)",
        ("ppfd", TS, json.dumps({"value": 410.5, "unit": "umol/m2/s"}), TS),
    )
    conn.execute(
        "INSERT INTO light_samples(kind,timestamp_utc,payload,created_at) VALUES(?,?,?,?)",
        ("lux", TS2, json.dumps({"value": 22000, "unit": "lux"}), TS2),
    )

    conn.execute(
        "INSERT INTO vent_simulation_states(resource_key,farm,plot,reported_state,reported_quality,"
        "initialization_timestamp,last_confirmed_transition_at,desired_state,active_command_identity,"
        "active_ventilation_reasons,state_version,policy_identity,updated_at,payload) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ('vent_v1:["farm-a","plot-1"]', "farm-a", "plot-1", "closed", "good", TS, TS,
         "closed", None, "[]", 3, "policy-v1", TS2, json.dumps({"window": "legacy"}, sort_keys=True)),
    )
    conn.execute(
        "INSERT INTO vent_simulation_operations(operation_id,resource_key,farm,plot,status,version,"
        "desired_state,previous_reported_state,created_by_event_id,created_at,ack_at,movement_started_at,"
        "result_pending_at,confirmed_at,expired_at,failed_at,cancelled_at,payload) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("op-vent-0001", 'vent_v1:["farm-a","plot-1"]', "farm-a", "plot-1", "confirmed", 2,
         "open", "closed", "evt-vent-0001", TS, TS, TS2, TS2, TS3, None, None, None,
         json.dumps({"requested_position": "open"}, sort_keys=True)),
    )
    # A non-terminal legacy operation exercises reconciliation/blocking semantics.
    conn.execute(
        "INSERT INTO vent_simulation_operations(operation_id,resource_key,farm,plot,status,version,"
        "desired_state,previous_reported_state,created_by_event_id,created_at,ack_at,movement_started_at,"
        "result_pending_at,confirmed_at,expired_at,failed_at,cancelled_at,payload) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("op-vent-0002", 'vent_v1:["farm-a","plot-2"]', "farm-a", "plot-2", "moving", 1,
         "open", "closed", "evt-vent-0002", TS, TS, TS2, None, None, None, None, None,
         json.dumps({"requested_position": "open"}, sort_keys=True)),
    )
    conn.execute(
        "INSERT INTO vent_simulation_events(event_id,operation_id,resource_key,event_type,expected_version,"
        "timestamp_utc,outcome,payload) VALUES(?,?,?,?,?,?,?,?)",
        ("evt-vent-0001", "op-vent-0001", 'vent_v1:["farm-a","plot-1"]', "confirmed", 1, TS3,
         "confirmed", json.dumps({"observed": "open"}, sort_keys=True)),
    )
    conn.execute(
        "INSERT INTO vent_overrides(override_id,farm,plot,scope,requested_position,operator,reason,status,"
        "version,duration_s,activated_at,expires_at,released_at,created_by_event_id,payload) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("ovr-0001", "farm-a", "plot-1", "window", "open", "synthetic-operator", "heat",
         "active", 1, 300.0, TS, TS3, None, "evt-ovr-0001", json.dumps({"note": "synthetic"}, sort_keys=True)),
    )
    conn.execute(
        "INSERT INTO vent_override_events(event_id,override_id,event_type,version,at,payload) VALUES(?,?,?,?,?,?)",
        ("evt-ovr-0001", "ovr-0001", "activated", 1, TS, json.dumps({"note": "synthetic"}, sort_keys=True)),
    )

    conn.execute(
        "INSERT INTO pump_simulation_operations(operation_id,resource_key,farm,plot,crop,medium,method,"
        "environment,status,version,proposed_dose_ml,estimated_run_s,nominal_flow_ml_per_min,reservation_ml,"
        "delivered_ml,uncertain_ml,created_by_event_id,created_at,updated_at,cycle_number,payload) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("op-pump-0001", "pump-farm-a-plot-1", "farm-a", "plot-1", "tomato", "soil", "drip",
         "greenhouse", "confirmed", 4, 125.0, 30.0, 250.0, 125.0, 125.0, 0.0,
         "evt-pump-0001", TS, TS3, 1, json.dumps({"simulated": True}, sort_keys=True)),
    )
    conn.execute(
        "INSERT INTO pump_simulation_events(event_id,operation_id,resource_key,event_type,expected_version,"
        "timestamp_utc,outcome,cycle_number,payload) VALUES(?,?,?,?,?,?,?,?,?)",
        ("evt-pump-0001", "op-pump-0001", "pump-farm-a-plot-1", "confirmed", 3, TS3,
         "confirmed", 1, json.dumps({"delivered_ml": 125.0}, sort_keys=True)),
    )
    conn.execute(
        "INSERT INTO pump_simulation_policies(resource_key,max_daily_ml,max_cycle_ml,max_run_s,"
        "nominal_flow_ml_per_min,tolerance_pct,configured_by_event_id,configured_at,changes_audit) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        ("pump-farm-a-plot-1", 1000.0, 300.0, 120.0, 250.0, 15.0, "evt-policy-0001", TS, "[]"),
    )
    conn.execute(
        "INSERT INTO pump_simulation_cycles(resource_key,cycle_number,status,budget_ml,wait_s,opened_at,"
        "closed_at,completion_reason,unresolved_uncertainty_ml,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
        ("pump-farm-a-plot-1", 1, "closed", 300.0, 0.0, TS, TS3, "confirmed", 0.0, "synthetic"),
    )
    conn.execute("PRAGMA user_version=1")
    return logical_snapshot(conn)


def build_iot_v1(conn: sqlite3.Connection) -> dict:
    """Nonempty F02 IoT v1 state using the exact pinned schema DDL."""
    spec = load_schema()["iot_v1"]
    execute_script(conn, spec["tables"].values())
    execute_script(conn, spec["indexes"])
    execute_script(conn, spec["triggers"])
    conn.execute(spec["schema_meta_insert"])
    conn.execute("INSERT INTO iot_deployment VALUES('simulation','a6lab','active',?)", (TS,))
    conn.execute("INSERT INTO iot_tenant VALUES('simulation','a6lab','tenant-a','active')")
    conn.execute("INSERT INTO iot_tenant VALUES('simulation','a6lab','tenant-b','active')")
    conn.execute("INSERT INTO iot_plot VALUES('simulation','a6lab','tenant-a','farm-a','plot-1','active')")
    conn.execute("INSERT INTO iot_plot VALUES('simulation','a6lab','tenant-b','farm-b','plot-9','active')")
    conn.execute(
        "INSERT INTO iot_node VALUES('simulation','a6lab','node-main-1','tenant-a','main','active','inv-main-1',?)",
        (TS,),
    )
    conn.execute(
        "INSERT INTO iot_node VALUES('simulation','a6lab','node-cam-1','tenant-a','camera','active','inv-cam-1',?)",
        (TS,),
    )
    conn.execute(
        "INSERT INTO iot_credential_ref VALUES('simulation','a6lab','node-main-1',1,'device-principal-a','active',?,NULL)",
        (TS,),
    )
    conn.execute(
        "INSERT INTO iot_binding_revision VALUES('simulation','a6lab','node-main-1',1,'tenant-a','active',?,NULL)",
        (TS,),
    )
    conn.execute("INSERT INTO iot_channel VALUES('simulation','a6lab','node-main-1','ch-soil-1',?)", (TS,))
    conn.execute(
        "INSERT INTO iot_channel_revision VALUES('simulation','a6lab','node-main-1',1,'ch-soil-1','tenant-a',"
        "'farm-a','plot-1','soil_moisture','%','sensor',NULL,'synthetic','enabled')"
    )
    conn.execute(
        "INSERT INTO iot_resource_binding VALUES('simulation','a6lab','node-main-1',1,'tenant-a','farm-a','plot-1',"
        "'pump','v1:[\"farm-a\",\"plot-1\"]','-','enabled')"
    )
    conn.execute(
        "INSERT INTO iot_channel_grant VALUES('simulation','a6lab','node-main-1',1,'ch-soil-1','telemetry_channel','active')"
    )
    conn.execute(
        "INSERT INTO iot_node_grant VALUES('simulation','a6lab','node-main-1',1,'heartbeat_node','active')"
    )
    conn.execute(
        "INSERT INTO iot_boot VALUES('simulation','a6lab','node-main-1','boot-1','active',?,NULL,1)", (TS,)
    )
    conn.execute(
        "INSERT INTO iot_session VALUES('simulation','a6lab','node-main-1','session-1','boot-1',1,1,'active',?,NULL)",
        (TS,),
    )
    conn.execute(
        "INSERT INTO iot_stream_cursor VALUES('simulation','a6lab','node-main-1','boot-1','telemetry',1,?)", (TS,)
    )
    digest = hashlib.sha256(b'{"synthetic":true}').hexdigest()
    conn.execute(
        "INSERT INTO iot_event VALUES('simulation','a6lab','node-main-1','boot-1','telemetry',1,'evt-iot-0001',"
        "'f01-msg/3.0',?,'session-1',1,1,'tenant-a','farm-a','plot-1','telemetry',?,?, 'accepted')",
        (digest, sqlite3.Binary(b'{"synthetic":true}'), TS),
    )
    conn.execute(
        "INSERT INTO iot_observation VALUES('simulation','a6lab','node-main-1','boot-1','telemetry',1,'ch-soil-1',1,"
        "'tenant-a','farm-a','plot-1','soil_moisture',23.5,'%','sensor','ok','synthetic',NULL,'synthetic',?,?,?,"
        "'raw_only',NULL,NULL,NULL,NULL)",
        (TS, TS, TS),
    )
    # R1: tenant B also has genuine nonempty protected state so tenant and
    # IDOR controls are non-vacuous. Tenant B has its own node, channel,
    # binding, resource, observation and event under a distinct scope.
    conn.execute(
        "INSERT INTO iot_node VALUES('simulation','a6lab','node-b-1','tenant-b','main','active','inv-b-1',?)",
        (TS,),
    )
    conn.execute(
        "INSERT INTO iot_credential_ref VALUES('simulation','a6lab','node-b-1',1,'device-principal-b','active',?,NULL)",
        (TS,),
    )
    conn.execute(
        "INSERT INTO iot_binding_revision VALUES('simulation','a6lab','node-b-1',1,'tenant-b','active',?,NULL)",
        (TS,),
    )
    conn.execute("INSERT INTO iot_channel VALUES('simulation','a6lab','node-b-1','ch-b-1',?)", (TS,))
    conn.execute(
        "INSERT INTO iot_channel_revision VALUES('simulation','a6lab','node-b-1',1,'ch-b-1','tenant-b',"
        "'farm-b','plot-9','soil_moisture','%','sensor',NULL,'synthetic','enabled')"
    )
    conn.execute(
        "INSERT INTO iot_resource_binding VALUES('simulation','a6lab','node-b-1',1,'tenant-b','farm-b','plot-9',"
        "'pump','v1:[\"farm-b\",\"plot-9\"]','-','enabled')"
    )
    conn.execute(
        "INSERT INTO iot_channel_grant VALUES('simulation','a6lab','node-b-1',1,'ch-b-1','telemetry_channel','active')"
    )
    conn.execute(
        "INSERT INTO iot_node_grant VALUES('simulation','a6lab','node-b-1',1,'heartbeat_node','active')"
    )
    conn.execute(
        "INSERT INTO iot_boot VALUES('simulation','a6lab','node-b-1','boot-b-1','active',?,NULL,1)", (TS,)
    )
    conn.execute(
        "INSERT INTO iot_session VALUES('simulation','a6lab','node-b-1','session-b-1','boot-b-1',1,1,'active',?,NULL)",
        (TS,),
    )
    conn.execute(
        "INSERT INTO iot_stream_cursor VALUES('simulation','a6lab','node-b-1','boot-b-1','telemetry',1,?)", (TS,)
    )
    conn.execute(
        "INSERT INTO iot_event VALUES('simulation','a6lab','node-b-1','boot-b-1','telemetry',1,'evt-iot-b-0001',"
        "'f01-msg/3.0',?,'session-b-1',1,1,'tenant-b','farm-b','plot-9','telemetry',?,?, 'accepted')",
        (digest, sqlite3.Binary(b'{"synthetic":"tenant-b"}'), TS),
    )
    conn.execute(
        "INSERT INTO iot_observation VALUES('simulation','a6lab','node-b-1','boot-b-1','telemetry',1,'ch-b-1',1,"
        "'tenant-b','farm-b','plot-9','soil_moisture',41.25,'%','sensor','ok','synthetic',NULL,'synthetic',?,?,?,"
        "'raw_only',NULL,NULL,NULL,NULL)",
        (TS, TS, TS),
    )
    conn.execute(
        "INSERT INTO iot_stream_cursor VALUES('simulation','a6lab','node-main-1','boot-1','heartbeat',1,?)", (TS,)
    )
    conn.execute(
        "INSERT INTO iot_event VALUES('simulation','a6lab','node-main-1','boot-1','heartbeat',1,'evt-iot-0002',"
        "'f01-msg/3.0',?,'session-1',1,1,'tenant-a',NULL,NULL,'heartbeat',?,?, 'accepted')",
        (digest, sqlite3.Binary(b'{"synthetic":true}'), TS2),
    )
    conn.execute(
        "INSERT INTO iot_heartbeat VALUES('simulation','a6lab','node-main-1','boot-1','heartbeat',1,1,"
        "'online','fw-1.0',?,?,?)",
        (TS2, TS2, TS2),
    )
    conn.execute(
        "INSERT INTO iot_registry_audit VALUES('audit-0001','simulation','a6lab','node-main-1','node_enrolled',"
        "'synthetic-admin',?,'{}')",
        (TS,),
    )
    conn.execute("PRAGMA user_version=2")
    return logical_snapshot(conn)


def logical_snapshot(conn: sqlite3.Connection, *, include_schema: bool = True) -> dict:
    """Independent complete ordered logical record dump used as test oracle."""
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    data = {}
    for table in tables:
        cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        rows = conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall()
        data[table] = {"columns": cols, "rows": [list(r) for r in rows]}
    result = {"tables": data, "user_version": conn.execute("PRAGMA user_version").fetchone()[0]}
    if include_schema:
        result["schema_objects"] = [tuple(r) for r in conn.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY type,name"
        )]
    return result


def digest_snapshot(snapshot: dict) -> str:
    return hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
