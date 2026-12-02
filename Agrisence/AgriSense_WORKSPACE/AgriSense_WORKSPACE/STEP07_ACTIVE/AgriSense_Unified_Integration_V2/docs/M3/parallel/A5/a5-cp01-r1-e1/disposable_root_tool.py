#!/usr/bin/env python3
"""A5-CP01-R1-E1 disposable tooling root manager (harness component).

Subcommands
  capture   copy the pristine verified installation to a fresh disposable root
            (refuses to overwrite; the copy is made by the CALLER so that the
            copy command itself is recorded in the transcript) -- this
            subcommand only PROVES the copy is faithful.
  identity  record the actually-measured identity facts of a root
  verify    run the SHARED verifier (provision_tooling.verify_tooling, strict)
  mutate    apply EXACTLY ONE identity mutation to a disposable root
            (NC01: module __version__ only; NC02: distribution METADATA
            Version only) and prove that nothing else changed.

Every subcommand emits one JSON object on stdout so the harness can record it
verbatim; exit 0 = as expected, 2 = deviation.
"""
import argparse
import hashlib
import json
import os
import re
import sys


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def import_verifier(tools_dir):
    """Import the SHARED verifier from the exact executable checkout's tools dir."""
    sys.path.insert(0, tools_dir)
    import provision_tooling  # noqa: E402
    return provision_tooling


def site_packages(root):
    cands = []
    for sub in ("venv/lib/python3.11/site-packages",
                "venv/lib/python3.12/site-packages",
                "venv/lib/python3.10/site-packages"):
        p = os.path.join(root, sub)
        if os.path.isdir(p):
            cands.append(p)
    if len(cands) != 1:
        raise SystemExit(f"cannot determine unique site-packages under {root}: {cands}")
    return cands[0]


def dist_info_dir(root):
    sp = site_packages(root)
    ds = [d for d in os.listdir(sp) if re.match(r"^rfc8785-.*\.dist-info$", d)]
    if len(ds) != 1:
        raise SystemExit(f"cannot determine unique rfc8785 dist-info under {sp}: {ds}")
    return os.path.join(sp, ds[0])


def cmd_identity(a):
    pt = import_verifier(a.tools_dir)
    facts = pt.installed_identity(a.root)
    keep = ("root", "interpreter", "probe_exit", "module_version", "module_file",
            "dist_version", "dist_root", "dist_file_count", "prefix", "flags",
            "module_contained", "dist_contained", "prefix_contained",
            "module_error", "dist_error", "fatal")
    print(json.dumps({k: facts.get(k) for k in keep if k in facts}, indent=1, sort_keys=True))
    return 0


def cmd_verify(a):
    pt = import_verifier(a.tools_dir)
    ok, issues = pt.verify_tooling(__import__("pathlib").Path(a.root), strict=True)
    print(json.dumps({"ok": ok, "issue_count": len(issues), "issues": issues}, indent=1))
    return 0 if ok else 2


def cmd_capture(a):
    """Prove that ROOT is a faithful, unmodified copy of PRISTINE."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from pristine_reuse_verify import inventory
    pr, ca = inventory(a.pristine), inventory(a.root)
    diffs = []
    for section in ("files", "dirs", "links"):
        pk, ck = set(pr[section]), set(ca[section])
        diffs += [f"MISSING {section}:{x}" for x in sorted(pk - ck)]
        diffs += [f"EXTRA {section}:{x}" for x in sorted(ck - pk)]
        for c in sorted(pk & ck):
            if pr[section][c] != ca[section][c]:
                diffs.append(f"DIFFERS {section}:{c}")
    res = {"pristine_root": os.path.realpath(a.pristine), "disposable_root": os.path.realpath(a.root),
           "pristine_counts": pr["counts"], "disposable_counts": ca["counts"],
           "difference_count": len(diffs), "differences": diffs[:20],
           "verdict": "FAITHFUL_COPY" if not diffs else "NOT_A_FAITHFUL_COPY"}
    print(json.dumps(res, indent=1, sort_keys=True))
    return 0 if not diffs else 2


def cmd_mutate(a):
    root = os.path.realpath(a.root)
    if a.mode == "module":
        target = os.path.join(site_packages(root), "rfc8785", "__init__.py")
        pattern = re.compile(rb'^__version__ = "[^"]*"$', re.M)
        label = "module __version__ only"
    else:
        target = os.path.join(dist_info_dir(root), "METADATA")
        pattern = re.compile(rb'^Version: [^\r\n]*$', re.M)
        label = "distribution METADATA Version only"
    if not os.path.isfile(target):
        raise SystemExit(f"mutation target absent: {target}")
    if not os.path.realpath(target).startswith(root + os.sep):
        raise SystemExit(f"mutation target escapes the disposable root: {target}")
    with open(target, "rb") as fh:
        before = fh.read()
    matches = pattern.findall(before)
    if len(matches) != 1:
        raise SystemExit(f"expected exactly ONE match of {pattern.pattern!r} in {target}, found {len(matches)}")
    old_line = matches[0]
    new_line = (old_line.split(b":")[0] + b": " + a.version.encode()) if a.mode != "module" \
        else (b'__version__ = "' + a.version.encode() + b'"')
    if old_line == new_line:
        raise SystemExit("mutation would be a no-op (already at target version)")
    after = before.replace(old_line, new_line, 1)
    if after == before:
        raise SystemExit("mutation produced no change")
    with open(target, "wb") as fh:
        fh.write(after)
    res = {"mode": label, "disposable_root": root, "file": target,
           "file_rel_to_root": os.path.relpath(target, root),
           "bytes_before": len(before), "bytes_after": len(after),
           "sha256_before": hashlib.sha256(before).hexdigest(),
           "sha256_after": hashlib.sha256(after).hexdigest(),
           "old_line": old_line.decode(), "new_line": new_line.decode(),
           "replaced_occurrences": 1, "match_count_before": len(matches),
           "single_field_mutation": True, "mutated_version": a.version}
    print(json.dumps(res, indent=1, sort_keys=True))
    return 0


def main(argv):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("capture"); p.add_argument("--pristine", required=True); p.add_argument("--root", required=True); p.set_defaults(fn=cmd_capture)
    p = sub.add_parser("identity"); p.add_argument("--tools-dir", required=True); p.add_argument("--root", required=True); p.set_defaults(fn=cmd_identity)
    p = sub.add_parser("verify"); p.add_argument("--tools-dir", required=True); p.add_argument("--root", required=True); p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("mutate"); p.add_argument("--root", required=True); p.add_argument("--mode", choices=["module", "dist"], required=True); p.add_argument("--version", default="9.9.9"); p.set_defaults(fn=cmd_mutate)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
