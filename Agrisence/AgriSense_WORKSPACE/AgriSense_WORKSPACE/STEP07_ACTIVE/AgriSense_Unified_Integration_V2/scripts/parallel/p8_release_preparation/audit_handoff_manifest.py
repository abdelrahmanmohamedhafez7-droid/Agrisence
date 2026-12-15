#!/usr/bin/env python3
"""Build/audit the exact canonical P8 handoff file set and separate identity receipt."""
from __future__ import annotations
import argparse, hashlib, json, os, stat, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[8]
PROJECT = Path(__file__).resolve().parents[3]
DOCS = PROJECT / "docs/M3/parallel/P8-release-preparation"
MANIFEST = DOCS / "HANDOFF_MANIFEST.json"
RECEIPT = DOCS / "evidence/P8-CP05-FINAL/ACTIVE_MANIFEST_IDENTITY.json"
PREFIXES = ("docs/M3/parallel/P8-release-preparation/", "scripts/parallel/p8_release_preparation/", "tests/parallel/p8_release_preparation/")
ENTRY = {"commit": "e01edbd7de927e13286c5a7b3eb094ceae62bb1e", "tree": "74f08cfdf48a30657c35a60ef3c061f237658eec", "parent": "bed7b9bb2b515396a950d196f28fa4ee71792f80"}

def sha(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def mode(path: Path) -> str: return f"{stat.S_IMODE(path.stat().st_mode):04o}"
def git_mode(path: Path) -> str: return "100755" if path.stat().st_mode & 0o111 else "100644"
def exclusions():
    return {
      MANIFEST.relative_to(PROJECT).as_posix(): "Canonical manifest self-reference; exact manifest bytes and SHA-256 are recorded in the separate active identity receipt.",
      RECEIPT.relative_to(PROJECT).as_posix(): "Separate post-generation identity/audit receipt, excluded to avoid circular manifest digesting; it binds the manifest digest and immutable candidate/remote identities.",
    }
def enumerate_files():
    files=[]; generated=[]
    for prefix in PREFIXES:
        base=PROJECT/prefix
        if not base.is_dir(): raise SystemExit(f"missing allowed namespace: {prefix}")
        for root, dirs, names in os.walk(base, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in {"__pycache__", ".git"})
            for name in sorted(names):
                p=Path(root)/name; rel=p.relative_to(PROJECT).as_posix()
                if p.is_symlink(): raise SystemExit(f"symlink is not permitted: {rel}")
                if not p.is_file(): raise SystemExit(f"non-regular file is not permitted: {rel}")
                if p.suffix == ".pyc":
                    generated.append({"path":rel,"reason":"derived interpreter bytecode; not source or execution evidence"}); continue
                if rel in exclusions(): continue
                data=p.read_bytes()
                files.append({"path":rel,"mode":mode(p),"git_mode":git_mode(p),"bytes":len(data),"sha256":sha(data)})
    return sorted(files,key=lambda x:x["path"]), sorted(generated,key=lambda x:x["path"])
def build():
    files,generated=enumerate_files()
    data={"schema_version":1,"checkpoint":"P8_FINAL_CLOSEOUT","manifest_kind":"canonical current authorized handoff file inventory; not acceptance or release qualification",
      "repository":{"name":"abdelrahmanmohamedhafez7-droid/Agrisence","repository_id":1465939392},
      "execution_ref":"refs/heads/arena/21be6054-agrisence","entry_subject":ENTRY,
      "official_ref":{"name":"refs/heads/parallel/p8-m5-release-preparation","must_remain_at":"629ea02f6af32b5ebeeaf288c84c258a7fed4a95","advance_authorized":False},
      "allowed_namespaces":list(PREFIXES),"candidate_file_count":len(files),"files":files,
      "excluded_paths":exclusions(),"excluded_derived_artifacts":generated,
      "acceptance":{"CP04_FORMAL_ACCEPTANCE":False,"CP05_FORMAL_ACCEPTANCE":False,"M5_ACCEPTED":False,"GATE_SW_ACCEPTED":False,"GATE_FULL_ACCEPTED":False},
      "authority_boundaries":{"installation":False,"native_recovery":False,"owner_database_access":False,"production_deployment":False,"merge":False,"central_integration":False,"physical_actuation":False}}
    MANIFEST.write_text(json.dumps(data,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return data

def audit():
    data=json.loads(MANIFEST.read_text(encoding="utf-8")); current,generated=enumerate_files()
    if data.get("allowed_namespaces") != list(PREFIXES): raise SystemExit("FAIL: namespace allowlist mismatch")
    if data.get("entry_subject") != ENTRY: raise SystemExit("FAIL: entry subject mismatch")
    if data.get("excluded_paths") != exclusions(): raise SystemExit("FAIL: exclusion reconciliation mismatch")
    if data.get("files") != current or data.get("candidate_file_count") != len(current):
        listed={r.get("path") for r in data.get("files",[])}; actual={r["path"] for r in current}
        raise SystemExit(json.dumps({"status":"FAIL","missing":sorted(actual-listed),"stale":sorted(listed-actual)},indent=2))
    mbytes=MANIFEST.read_bytes(); report={"status":"PASS","manifest_path":MANIFEST.relative_to(PROJECT).as_posix(),"manifest_bytes":len(mbytes),
      "manifest_sha256":sha(mbytes),"listed_files":len(current),"listed_bytes":sum(r["bytes"] for r in current),
      "namespace_counts":{prefix:sum(r["path"].startswith(prefix) for r in current) for prefix in PREFIXES},
      "excluded_paths":exclusions(),"excluded_derived_artifacts":generated,
      "exact_membership":"PASS","mode_size_sha256":"PASS","git_mode_semantics":"PASS: regular-file Git modes 100644/100755 are explicitly recorded and later verified against the published Git tree","official_ref_must_remain":"629ea02f6af32b5ebeeaf288c84c258a7fed4a95"}
    head=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
    tree=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD^{tree}"],text=True).strip()
    report.update({"candidate_commit_at_audit":head,"candidate_tree_at_audit":tree,"identity_state":"PRE_PUBLICATION_AUDIT_ONLY"})
    RECEIPT.parent.mkdir(parents=True,exist_ok=True); RECEIPT.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps(report,sort_keys=True))

def main():
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("build","audit"));args=parser.parse_args()
    if args.action=="build":
        item=build();print(json.dumps({"status":"BUILT","manifest":str(MANIFEST),"listed_files":len(item['files'])},sort_keys=True))
    else:audit()
if __name__=="__main__":main()
