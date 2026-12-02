"""Narrow synthetic ACL preflight development probes; no broker is launched."""
from __future__ import annotations

import pytest
from a7h import harness_support as hs
from a7h.acl_preflight import UnsafeACL, validate_synthetic_acl
from a7h.infra import build_acl_text


def test_acl_preflight_rejects_namespace_grant(registry, recorder):
    kwargs = {"boundary_principal": hs.BOUNDARY_PRINCIPAL, "observer_principal": hs.OBSERVER_PRINCIPAL}
    acl = build_acl_text(registry, **kwargs)
    with recorder.control("A7-C01", family="configuration_preflight",
                          title="synthetic ACL rejects trusted namespace write deviations",
                          expected="baseline accepted; added trusted write, anonymous grant and pattern rule rejected",
                          causal_stage="acl_preflight") as ctl:
        digest = validate_synthetic_acl(acl, registry, **kwargs)
        mutations = [acl + "\nuser synth-principal-dev-a\ntopic write a7/trusted/#\n",
                     "topic write a7/trusted/#\n" + acl,
                     acl + "\npattern write a7/trusted/#\n"]
        for value in mutations:
            with pytest.raises(UnsafeACL):
                validate_synthetic_acl(value, registry, **kwargs)
        ctl.observe(baseline_sha256=digest, rejected_mutations=len(mutations))
        ctl.note("ACL-only preflight; not yet bound to actual broker configuration or process.")
        ctl.finish("PASS")
