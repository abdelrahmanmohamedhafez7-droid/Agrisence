"""Controlled adapter API-failure probes, not actual OOM events."""
from __future__ import annotations

from pathlib import Path
import subprocess


def test_property_construction_failures_are_fail_closed(toolchain, run_root, recorder):
    source = Path(__file__).with_name("property_fault_probe.c")
    executable = run_root.path("fault_probe/property_fault_probe")
    include = toolchain.mosquitto_prefix / "include"
    library = toolchain.mosquitto_prefix / "lib"
    command = ["cc", "-std=c11", "-Wall", "-Wextra", "-ffunction-sections", "-fdata-sections",
               "-I", str(include), str(source), "-L", str(library), "-Wl,--gc-sections",
               "-l:libmosquitto.so.1", "-o", str(executable)]
    with recorder.control("A7-E01", family="adapter_error_handling",
                          title="each controlled property-construction failure leaves original list intact",
                          expected="all six injected failures return error and free only partial replacement",
                          causal_stage="adapter_property_construction") as ctl:
        build = subprocess.run(command, capture_output=True, text=True, timeout=30)
        assert build.returncode == 0, build.stderr
        result = subprocess.run([str(executable)], capture_output=True, text=True,
                                env=toolchain.env(), timeout=30)
        assert result.returncode == 0, result.stderr
        assert "six injected property failures" in result.stdout
        ctl.observe(injected_failures=6, observed_allocation_failure=False,
                    build_exit=build.returncode, probe_exit=result.returncode)
        ctl.evidence(compiler_command=command, probe_stdout=result.stdout)
        ctl.finish("PASS")
