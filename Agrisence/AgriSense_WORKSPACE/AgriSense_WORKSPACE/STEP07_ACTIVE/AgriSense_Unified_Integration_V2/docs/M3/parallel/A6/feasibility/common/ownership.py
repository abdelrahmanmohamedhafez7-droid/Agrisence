"""A6-CP01 complete Git path ownership validation (NUL-delimited, fail-closed)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path, PurePosixPath

PREFIX = (
    "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
    "AgriSense_Unified_Integration_V2/docs/M3/parallel/A6/"
)
ALLOWED_MODES = {"100644"}
SENSITIVE_SUFFIXES = (
    ".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal",
    ".db", ".db-wal", ".db-shm", ".pem", ".key", ".p12", ".pfx", ".env",
)


class OwnershipError(RuntimeError):
    """A mandatory ownership/protected-scope control failed."""


def _git(repo: Path, args: list[str]) -> bytes:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True)
    if p.returncode != 0:
        raise OwnershipError(f"git {' '.join(args)} failed rc={p.returncode}: {p.stderr[:400]!r}")
    return p.stdout


def in_scope(path: str) -> bool:
    if not path or "\x00" in path or "\\" in path:
        return False
    pp = PurePosixPath(path)
    if pp.is_absolute() or ".." in pp.parts:
        return False
    try:
        pp.relative_to(PurePosixPath(PREFIX))
    except ValueError:
        return False
    return True


def sensitive(path: str) -> bool:
    low = path.lower()
    base = PurePosixPath(low).name
    return low.endswith(SENSITIVE_SUFFIXES) or base in {
        "id_rsa", "id_ed25519", ".netrc", ".git-credentials", "credentials",
    }


def _parse_name_status(data: bytes) -> list[tuple[str, list[str]]]:
    """Parse -z --name-status, including both rename/copy endpoints."""
    parts = data.split(b"\0")
    out: list[tuple[str, list[str]]] = []
    i = 0
    while i < len(parts):
        if not parts[i]:
            i += 1
            continue
        status = parts[i].decode("utf-8", "surrogateescape")
        i += 1
        code = status[0]
        if code in ("R", "C"):
            if i + 1 >= len(parts):
                raise OwnershipError("truncated rename/copy record")
            src = parts[i].decode("utf-8", "surrogateescape")
            dst = parts[i + 1].decode("utf-8", "surrogateescape")
            i += 2
            out.append((status, [src, dst]))
        else:
            if i >= len(parts):
                raise OwnershipError("truncated name-status record")
            path = parts[i].decode("utf-8", "surrogateescape")
            i += 1
            out.append((status, [path]))
    return out


def validate_records(records: list[tuple[str, list[str]]], *, label: str) -> list[str]:
    changed: list[str] = []
    for status, paths in records:
        if not status or status[0] not in "ACDMRTUXB?":
            raise OwnershipError(f"{label}: unknown status {status!r}")
        for p in paths:
            if not in_scope(p):
                raise OwnershipError(f"{label}: OUT_OF_SCOPE_PATH {p!r} (status {status})")
            if sensitive(p):
                raise OwnershipError(f"{label}: SENSITIVE_ARTIFACT {p!r}")
            changed.append(p)
    return changed


def _status_paths(repo: Path) -> list[tuple[str, list[str]]]:
    raw = _git(repo, ["status", "--porcelain=v1", "-z", "--untracked-files=all"])
    parts = raw.split(b"\0")
    records: list[tuple[str, list[str]]] = []
    i = 0
    while i < len(parts):
        if not parts[i]:
            i += 1
            continue
        entry = parts[i].decode("utf-8", "surrogateescape")
        i += 1
        if len(entry) < 4:
            raise OwnershipError(f"malformed status entry {entry!r}")
        xy, path = entry[:2], entry[3:]
        paths = [path]
        if "R" in xy or "C" in xy:
            if i >= len(parts):
                raise OwnershipError("truncated rename in status")
            paths.append(parts[i].decode("utf-8", "surrogateescape"))
            i += 1
        records.append((xy.strip() or "?", paths))
    return records


def validate_modes(repo: Path, base: str) -> list[str]:
    """Reject symlinks (120000), gitlinks (160000) and unexpected modes."""
    raw = _git(repo, ["diff", "--raw", "-z", "--find-renames", base, "HEAD"])
    parts = raw.split(b"\0")
    bad: list[str] = []
    i = 0
    while i < len(parts):
        if not parts[i]:
            i += 1
            continue
        meta = parts[i].decode("utf-8", "surrogateescape")
        i += 1
        fields = meta.split()
        if len(fields) < 5 or not fields[0].startswith(":"):
            raise OwnershipError(f"malformed raw diff record {meta!r}")
        old_mode, new_mode = fields[0][1:], fields[1]
        status = fields[4]
        n = 2 if status[0] in ("R", "C") else 1
        paths = []
        for _ in range(n):
            if i >= len(parts):
                raise OwnershipError("truncated raw diff paths")
            paths.append(parts[i].decode("utf-8", "surrogateescape"))
            i += 1
        if len(paths) == 2:
            pairs = ((old_mode, paths[0]), (new_mode, paths[1]))
        else:
            pairs = ((new_mode, paths[0]),)
        for mode, p in pairs:
            if not in_scope(p):
                bad.append(f"out_of_scope:{p}")
            if mode in {"120000", "160000"}:
                bad.append(f"forbidden_mode:{mode}:{p}")
        if new_mode not in ALLOWED_MODES and status[0] != "D":
            bad.append(f"unexpected_mode:{new_mode}:{paths[-1]}")
    # Untracked/staged filesystem symlinks.
    for status, paths in _status_paths(repo):
        for p in paths:
            full = repo / p
            if full.is_symlink():
                bad.append(f"filesystem_symlink:{p}")
    return bad


def validate_repository(repo: str | os.PathLike, base: str) -> dict:
    repo = Path(repo)
    aggregate = validate_records(
        _parse_name_status(_git(repo, ["diff", "--name-status", "-z", "--find-renames", base, "HEAD"])),
        label="aggregate",
    )
    staged = validate_records(
        _parse_name_status(_git(repo, ["diff", "--cached", "--name-status", "-z", "--find-renames"])),
        label="staged",
    )
    unstaged = validate_records(
        _parse_name_status(_git(repo, ["diff", "--name-status", "-z", "--find-renames"])),
        label="unstaged",
    )
    untracked_records = _status_paths(repo)
    untracked = validate_records(untracked_records, label="worktree-status")
    mode_problems = validate_modes(repo, base)
    if mode_problems:
        raise OwnershipError("mode/scope violations: " + ", ".join(mode_problems))
    # Ensure the exact approved prefix itself is not a symlink escape.
    scope_dir = repo / PREFIX
    if scope_dir.exists() and scope_dir.is_symlink():
        raise OwnershipError("A6 scope directory is a symlink")
    return {
        "aggregate_paths": sorted(set(aggregate)),
        "staged_paths": sorted(set(staged)),
        "unstaged_paths": sorted(set(unstaged)),
        "worktree_status_paths": sorted(set(untracked)),
        "changed_path_count": len(set(aggregate) | set(staged) | set(unstaged) | set(untracked)),
        "all_within_scope": True,
        "modes_ok": True,
        "symlinks_rejected": True,
        "gitlinks_rejected": True,
    }


def negative_controls(repo: str | os.PathLike) -> dict:
    """Causal controls: synthetic records must be rejected for the stated reason."""
    repo = Path(repo)
    controls = {}
    try:
        validate_records([("M", ["Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                                  "AgriSense_Unified_Integration_V2/api/app.py"])], label="control-out-of-scope")
        controls["out_of_scope_rejected"] = False
    except OwnershipError:
        controls["out_of_scope_rejected"] = True
    try:
        validate_records([("M", ["../escape"])], label="control-traversal")
        controls["traversal_rejected"] = False
    except OwnershipError:
        controls["traversal_rejected"] = True
    try:
        validate_records([("A", [PREFIX + "feasibility/fixtures/leak.sqlite3"])], label="control-sensitive")
        controls["sensitive_artifact_rejected"] = False
    except OwnershipError:
        controls["sensitive_artifact_rejected"] = True
    try:
        validate_records([("R100", [PREFIX + "a.md", "outside/b.md"])], label="control-rename")
        controls["rename_destination_rejected"] = False
    except OwnershipError:
        controls["rename_destination_rejected"] = True
    controls["valid_path_accepted"] = in_scope(PREFIX + "README.md")
    # Real Git-object negative controls: build throwaway repositories with
    # actual out-of-scope/symlink/gitlink states and require rejection.
    controls["git_out_of_scope_commit_rejected"] = _git_out_of_scope_control()
    controls["git_symlink_commit_rejected"] = _git_symlink_control()
    if not all(controls.values()):
        raise OwnershipError(f"ownership negative control failed: {controls}")
    return controls


def _temp_repo():
    import tempfile
    root = Path(tempfile.mkdtemp(prefix="a6-own-control-"))
    os.chmod(root, 0o700)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "a6@example.invalid"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "A6 Control"], cwd=root, check=True)
    return root


def _git_out_of_scope_control() -> bool:
    import shutil
    root = _temp_repo()
    try:
        (root / "base.txt").write_text("base", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=root, check=True)
        base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        target = root / "outside" / "api.py"
        target.parent.mkdir()
        target.write_text("x=1", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "out of scope"], cwd=root, check=True)
        try:
            validate_repository(root, base)
            return False
        except OwnershipError:
            return True
    finally:
        shutil.rmtree(root)


def _git_symlink_control() -> bool:
    import shutil
    root = _temp_repo()
    try:
        scope = root / PREFIX
        scope.mkdir(parents=True)
        (scope / ".keep").write_text("", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=root, check=True)
        base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        os.symlink("/etc/passwd", scope / "escape")
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "symlink"], cwd=root, check=True)
        try:
            validate_repository(root, base)
            return False
        except OwnershipError:
            return True
    finally:
        shutil.rmtree(root)
