# D06 — Simulation-only authorization and the trusted caller boundary

**Status:** `DESIGN_ONLY`

F03 sits at the most dangerous boundary in the system: it is the first component whose job
is to carry an *intent to act* toward a device. This document states exactly who may cross
that boundary and what they must prove first.

---

## 1. Simulation-only

Every F03 table, function and test is simulation-scoped. This is not a temporary restriction
to be lifted when convenient:

- The ledger records commands whose resource identities are simulation resources. There is
  no production resource, no calibrated threshold and no physical actuator in its scope.
- `PHYSICAL_OPERATION = NOT_AUTHORIZED` in this checkpoint and the next. Nothing in the F03
  design requires or implies physical activation.
- No path exists from the ledger to GPIO, a relay, a pump contactor or a servo. F03 records
  and dispatches *messages*; what a device does with them, and whether that device is
  simulated, is outside its authority.

A simulation command that succeeds proves the ledger works. It proves nothing about a
physical pump, and the design must never let a reader conclude otherwise — hence the
`synthetic`/`provenance` fields in the evidence types (D03 §4).

---

## 2. Trusted caller boundary

**F03 does not authenticate callers. G01 owns public HTTP authentication.**

This is the sharpest boundary in the design and it is stated as a refusal:

| Concern | Owner | F03's position |
|---|---|---|
| Who is the HTTP caller? | **G01** | F03 never sees an HTTP request |
| Is the tenant allowed on this farm/plot? | **G01** (tenant isolation) | F03 receives an already-resolved scope |
| Is this session valid? | **F02-C** (`node_authority`) | F03 *calls* it; does not reimplement it |
| Is this device authorized for this resource? | **F02-C** (`iot_resource_binding`, `iot_resource_grant`) | F03 reuses the accepted binding |
| May this command be issued at all? | **F03** | the domain call + ledger row |

The trusted-caller rule:

> An F03 command-entry function may be called only from within the server process, by a
> caller that has already passed G01 authentication and F02-C authority resolution, and
> that supplies a **resolved scope**, never a raw credential.

Concretely, the entry point must refuse:

- a caller-supplied `tenant_id` that has not been resolved by an authority check;
- any "token", "device secret" or "farm id" presented as authentication;
- a resource key that was not produced by `resource_key` / `vent_resource_key`;
- a window value of `None` on a vent command (D02 §1a).

**F03 does not add a public route.** `PUBLIC_HTTP_ROUTE = DEFERRED_TO_G01` is unchanged by
this design. When G01 builds the route, it will call F03's trusted internal function; that
function's contract is what this document specifies, and the route is not part of it.

---

## 3. Why the boundary is drawn here

The alternative — letting F03 authenticate — fails for a specific reason rather than a
general one: **a command ledger that also authenticates becomes a second authorization
authority**, and the whole point of F02-C's corrections (including A02 and A03 in this same
checkpoint) is that an authoritative-looking answer must be backed by the authority that
actually admitted it. A ledger that resolves its own caller would have to reproduce the
tenant/farm/plot/credential/binding chain that F02-C already owns, and any divergence
between the two would be an authorization bug in the place where the consequences are
physical.

Reuse is not merely tidier here; it is the correctness argument.

---

## 4. Scope propagation

```
G01  authenticated caller
  └─▶ resolved scope  {tenant_id, farm_key, plot_key, may_issue_commands}
        └─▶ F03  command_submit(scope, resource_key, intent, ...)
              ├─▶ F02-C  node_authority / resource binding    (authority)
              ├─▶ domain create_operation / assess_safety     (safety + operation)
              └─▶ f03_command_ledger                          (record)
```

Each arrow is a boundary where the value is **re-derived or re-checked**, never passed
through as a trusted blob. In particular F03 re-reads the resource binding rather than
believing a `resource_key` it was handed: a caller that supplies
`vent_v1:["farm","plot","a"]` for a plot it has no grant on gets a refusal from the binding
lookup, not from a scope string comparison.

---

## 5. Prohibitions

- No new public command route in this checkpoint or the next.
- No physical GPIO, relay, pump, servo or motor activation, direct or indirect.
- No simulation command may be relabelled physical, or vice versa, at any layer.
- No credential, device secret or raw token may be stored in the ledger. The ledger stores
  *authority references* (`authority_session_id`, `authority_boot_id`,
  `authority_binding_revision`), which are audit identifiers, not secrets.
- No F03 code may be reachable from a network listener owned by F02-C or the domain
  services.
