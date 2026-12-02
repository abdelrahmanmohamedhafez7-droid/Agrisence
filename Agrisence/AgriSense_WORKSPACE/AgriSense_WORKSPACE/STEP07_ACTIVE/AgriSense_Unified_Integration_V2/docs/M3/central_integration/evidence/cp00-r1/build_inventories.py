#!/usr/bin/env python3
"""Read-only Git CP00 inventory builder. Does not import application code."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess

REPO = "/home/user/Agrisence"
ART = Path("/home/user/central-integration-cp00-r1-arena-d047b5b9")
BASE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
LANES = {
    "A1": {
        "executable": "7eba346a09ae543e9de106ca999dc6b6fc657444",
        "frozen": "41db190a46bd7427c0077035df8d13c0ceb34a22",
    },
    "A2": {
        "executable": "71a9df1fabd70e75d938c0ddedcd270b30f7605c",
        "frozen": "73075c2952d1fc4d42a82735e09a883f5443d150",
    },
    "A3": {
        "executable": "697f140e8cdc3cb4715f5704aedce6ba84b636c0",
        "frozen": "2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4",
    },
    "A4": {
        "executable": "884d0ad769297132d64eda3f93afd378e87b37f2",
        "frozen": "40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9",
    },
}


def git_bytes(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=REPO)


def write_nul(path: Path, paths: set[str]) -> None:
    payload = b"".join(os.fsencode(p) + b"\0" for p in sorted(paths, key=os.fsencode))
    path.write_bytes(payload)


def parse_raw(data: bytes) -> list[dict]:
    fields = data.split(b"\0")
    records: list[dict] = []
    i = 0
    while i < len(fields):
        header = fields[i]
        i += 1
        if not header:
            continue
        if not header.startswith(b":"):
            raise ValueError(f"Unexpected raw header: {header!r}")
        parts = header.split(b" ")
        if len(parts) != 5:
            raise ValueError(f"Unexpected raw header fields: {parts!r}")
        old_mode = parts[0][1:].decode("ascii")
        new_mode = parts[1].decode("ascii")
        old_oid = parts[2].decode("ascii")
        new_oid = parts[3].decode("ascii")
        status = parts[4].decode("ascii")
        if i >= len(fields):
            raise ValueError("Missing pathname")
        old_path = os.fsdecode(fields[i])
        i += 1
        new_path = None
        if status.startswith(("R", "C")):
            if i >= len(fields):
                raise ValueError("Missing rename/copy destination")
            new_path = os.fsdecode(fields[i])
            i += 1
        involved = [old_path] + ([new_path] if new_path is not None else [])
        records.append({
            "status": status,
            "old_mode": old_mode,
            "new_mode": new_mode,
            "old_oid": old_oid,
            "new_oid": new_oid,
            "old_path": old_path,
            "new_path": new_path,
            "involved_paths": involved,
            "current_path": new_path if new_path is not None else (None if status == "D" else old_path),
            "mode_changed": old_mode != new_mode,
            "symlink_old_or_new": old_mode == "120000" or new_mode == "120000",
            "gitlink_old_or_new": old_mode == "160000" or new_mode == "160000",
        })
    return records


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    inv_dir = ART / "inventories"
    inv_dir.mkdir(exist_ok=True)
    all_data: dict[str, dict] = {}
    for lane, identities in LANES.items():
        endpoints = {
            "baseline_to_executable": (BASE, identities["executable"]),
            "baseline_to_frozen": (BASE, identities["frozen"]),
            "executable_to_frozen": (identities["executable"], identities["frozen"]),
        }
        lane_data: dict[str, dict] = {"identities": identities, "transitions": {}}
        for label, (old, new) in endpoints.items():
            raw = git_bytes("diff", "--raw", "-z", "-M", "--full-index", old, new)
            records = parse_raw(raw)
            paths = {p for r in records for p in r["involved_paths"]}
            current_paths = {r["current_path"] for r in records if r["current_path"] is not None}
            stem = f"{lane}.{label}"
            raw_path = inv_dir / f"{stem}.raw.z"
            nul_path = inv_dir / f"{stem}.paths.nul"
            current_nul_path = inv_dir / f"{stem}.current-paths.nul"
            json_path = inv_dir / f"{stem}.records.json"
            raw_path.write_bytes(raw)
            write_nul(nul_path, paths)
            write_nul(current_nul_path, current_paths)
            document = {
                "lane": lane,
                "transition": label,
                "old_commit": old,
                "new_commit": new,
                "rename_detection": True,
                "path_semantics": "involved_paths includes both source and destination for renames/copies; current_paths excludes deletion sources",
                "record_count": len(records),
                "path_count": len(paths),
                "current_path_count": len(current_paths),
                "status_counts": {s: sum(1 for r in records if r["status"] == s) for s in sorted({r["status"] for r in records})},
                "records": records,
            }
            json_path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            lane_data["transitions"][label] = {
                "old_commit": old,
                "new_commit": new,
                "record_count": len(records),
                "path_count": len(paths),
                "current_path_count": len(current_paths),
                "status_counts": document["status_counts"],
                "paths": sorted(paths, key=os.fsencode),
                "current_paths": sorted(current_paths, key=os.fsencode),
                "artifacts": {
                    "raw_z": str(raw_path),
                    "paths_nul": str(nul_path),
                    "current_paths_nul": str(current_nul_path),
                    "records_json": str(json_path),
                },
                "sha256": {
                    "raw_z": sha256(raw_path),
                    "paths_nul": sha256(nul_path),
                    "current_paths_nul": sha256(current_nul_path),
                    "records_json": sha256(json_path),
                },
            }
        all_data[lane] = lane_data

    intersections: dict[str, dict] = {}
    inter_dir = ART / "intersections"
    inter_dir.mkdir(exist_ok=True)
    lane_names = list(LANES)
    for transition in ("baseline_to_executable", "baseline_to_frozen", "executable_to_frozen"):
        transition_results: dict[str, dict] = {}
        for i, left in enumerate(lane_names):
            for right in lane_names[i + 1:]:
                lp = set(all_data[left]["transitions"][transition]["paths"])
                rp = set(all_data[right]["transitions"][transition]["paths"])
                common = lp & rp
                key = f"{left}__{right}"
                out = inter_dir / f"{transition}.{key}.paths.nul"
                write_nul(out, common)
                transition_results[key] = {
                    "count": len(common),
                    "paths": sorted(common, key=os.fsencode),
                    "artifact": str(out),
                    "sha256": sha256(out),
                }
        intersections[transition] = transition_results

    # Cross-transition lane collisions: baseline-to-frozen lane path against every other transition.
    cross: dict[str, dict] = {}
    for left in lane_names:
        left_paths = set(all_data[left]["transitions"]["baseline_to_frozen"]["paths"])
        for right in lane_names:
            if left == right:
                continue
            for transition in ("baseline_to_executable", "baseline_to_frozen", "executable_to_frozen"):
                right_paths = set(all_data[right]["transitions"][transition]["paths"])
                common = left_paths & right_paths
                key = f"{left}.baseline_to_frozen__{right}.{transition}"
                out = inter_dir / f"cross.{key}.paths.nul"
                write_nul(out, common)
                cross[key] = {"count": len(common), "paths": sorted(common, key=os.fsencode), "artifact": str(out), "sha256": sha256(out)}

    special: dict[str, dict] = {}
    for lane, lane_data in all_data.items():
        for transition in lane_data["transitions"]:
            records = json.loads(Path(lane_data["transitions"][transition]["artifacts"]["records_json"]).read_text())["records"]
            mode_pairs: dict[str, int] = {}
            for r in records:
                pair = f"{r['old_mode']}->{r['new_mode']}"
                mode_pairs[pair] = mode_pairs.get(pair, 0) + 1
            special[f"{lane}.{transition}"] = {
                "renames_or_copies": [r for r in records if r["status"].startswith(("R", "C"))],
                "mode_pairs": mode_pairs,
                "mode_changes_existing_paths": [r for r in records if r["mode_changed"] and r["status"] not in ("A", "D")],
                "symlinks": [r for r in records if r["symlink_old_or_new"]],
                "gitlinks": [r for r in records if r["gitlink_old_or_new"]],
                "additions": [r for r in records if r["status"] == "A"],
                "deletions": [r for r in records if r["status"] == "D"],
                "type_changes": [r for r in records if r["status"] == "T"],
            }

    summary = {
        "baseline": BASE,
        "lanes": all_data,
        "pairwise_intersections": intersections,
        "cross_transition_intersections": cross,
        "special_records": special,
    }
    summary_path = ART / "inventory_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(summary_path)


if __name__ == "__main__":
    main()
