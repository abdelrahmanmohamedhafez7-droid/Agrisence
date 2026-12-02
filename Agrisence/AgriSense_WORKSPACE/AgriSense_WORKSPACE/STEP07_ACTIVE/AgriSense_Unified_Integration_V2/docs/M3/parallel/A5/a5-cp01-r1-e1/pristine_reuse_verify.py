#!/usr/bin/env python3
"""A5-CP01-R1-E1 PRV — Pristine Reuse Verify (read-only).

Proves that a DISPOSABLE COPY of the pinned tooling tree is a FAITHFUL clone of
the pristine verified installation BEFORE any mutation, so reuse of an existing
installation cannot smuggle a non-pinned artifact into an E1 control.

It is NOT a fail-closed wrapper for control execution (that historical gap is
recorded separately as A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE).
It performs no mutation, opens no socket, and provisions nothing.

Usage: pristine_reuse_verify.py --pristine ROOT --candidate COPY [--ignore REL]...
Exit:  0 = candidate is byte-identical to pristine (outside ignored rels), 2 = mismatch.
"""
import argparse, hashlib, json, os, stat, sys

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def inventory(root):
    root = os.path.realpath(root)
    files, dirs, links = {}, {}, {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        rel_dir = os.path.relpath(dirpath, root)
        for d in dirnames:
            p = os.path.join(dirpath, d)
            rel = os.path.normpath(os.path.join(rel_dir, d))
            if os.path.islink(p):
                links[rel] = os.readlink(p)
            else:
                dirs[rel] = oct(stat.S_IMODE(os.lstat(p).st_mode))
        for f in sorted(filenames):
            p = os.path.join(dirpath, f)
            rel = os.path.normpath(os.path.join(rel_dir, f))
            if os.path.islink(p):
                links[rel] = os.readlink(p)
            elif os.path.isfile(p):
                st = os.lstat(p)
                files[rel] = {"sha256": sha256(p), "bytes": st.st_size, "mode": oct(stat.S_IMODE(st.st_mode))}
            else:
                files[rel] = {"kind": "special"}
    return {"files": files, "dirs": dirs, "links": links,
            "counts": {"files": len(files), "dirs": len(dirs), "links": len(links)}}

def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pristine", required=True)
    ap.add_argument("--candidate", required=True)
    ap.add_argument("--ignore", action="append", default=[])
    ap.add_argument("--json-out")
    a = ap.parse_args(argv)
    ign = set(a.ignore)
    pr = inventory(a.pristine)
    ca = inventory(a.candidate)
    diffs = []
    def keep(rel):
        for i in ign:
            if rel == i or rel.startswith(i + os.sep):
                return False
        return True
    for section in ("files", "dirs", "links"):
        pk, ck = set(pr[section]), set(ca[section])
        for missing in sorted(pk - ck):
            if keep(missing): diffs.append(f"MISSING_IN_CANDIDATE {section}: {missing}")
        for extra in sorted(ck - pk):
            if keep(extra): diffs.append(f"EXTRA_IN_CANDIDATE {section}: {extra}")
        for common in sorted(pk & ck):
            if not keep(common): continue
            if pr[section][common] != ca[section][common]:
                diffs.append(f"CONTENT_DIFFERS {section}: {common} pristine={pr[section][common]} candidate={ca[section][common]}")
    res = {"pristine": os.path.realpath(a.pristine), "candidate": os.path.realpath(a.candidate),
           "ignored_rel_prefixes": sorted(ign), "pristine_counts": pr["counts"],
           "candidate_counts": ca["counts"], "difference_count": len(diffs),
           "differences": diffs[:40], "verdict": "IDENTICAL" if not diffs else "MISMATCH"}
    out = json.dumps(res, indent=1, sort_keys=True)
    print(out)
    if a.json_out:
        open(a.json_out, "w").write(out + "\n")
    return 0 if not diffs else 2

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
