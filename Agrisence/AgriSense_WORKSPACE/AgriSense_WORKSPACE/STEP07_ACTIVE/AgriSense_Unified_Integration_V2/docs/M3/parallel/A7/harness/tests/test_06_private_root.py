"""Negative probes against assigned disposable root validation only."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import uuid

import pytest
from a7h.private_root import UnsafeRoot, validate_root


def test_root_validation_rejects_unsafe_targets(toolchain, recorder):
    with recorder.control("A7-I01", family="infrastructure", title="reject unsafe private root aliases and existing data",
                          expected="only literal owned empty mode-0700 assigned run directories pass",
                          causal_stage="root_validation") as ctl:
        with tempfile.TemporaryDirectory(prefix="a7cp01-run.", dir="/tmp") as d:
            root = Path(d)
            assert validate_root(str(root), "run") == root
            with pytest.raises(UnsafeRoot):
                validate_root(str(root) + "/..", "run")
            with pytest.raises(UnsafeRoot):
                validate_root("/tmp", "run")
            root.chmod(0o755)
            with pytest.raises(UnsafeRoot):
                validate_root(str(root), "run")
            root.chmod(0o700)
            marker = root / "do-not-overwrite.txt"
            marker.write_text("synthetic sentinel", encoding="utf-8")
            with pytest.raises(UnsafeRoot):
                validate_root(str(root), "run")
            assert marker.read_text(encoding="utf-8") == "synthetic sentinel"
            alias = Path("/tmp") / ("a7cp01-run." + uuid.uuid4().hex)
            try:
                alias.symlink_to(root, target_is_directory=True)
                with pytest.raises(UnsafeRoot):
                    validate_root(str(alias), "run")
            finally:
                alias.unlink(missing_ok=True)
        runner = Path(__file__).resolve().parent.parent / "run_a7_cp01.sh"
        env = dict(os.environ, A7_RUN_ROOT="/tmp",
                   A7_TOOLCHAIN_ROOT=str(toolchain.mosquitto_prefix.parent.parent))
        result = subprocess.run([str(runner), "--dev"], env=env, capture_output=True, text=True, timeout=10)
        assert result.returncode == 65, (result.returncode, result.stderr)
        ctl.observe(valid_root=True, traversal_rejected=True, world_readable_rejected=True,
                    nonempty_rejected_without_overwrite=True, symlink_rejected=True,
                    unsafe_runner_exit=result.returncode)
        ctl.note("Only controlled synthetic paths were used; this is a root-level gate, not full isolation proof.")
        ctl.finish("PASS")
