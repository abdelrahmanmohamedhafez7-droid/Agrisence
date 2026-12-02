# A3 Q1–Q3 and negative-control boundary review

Static review only in CP01-A. The 121-control suite was **not executed**.

## Preserved guarantees

- **Q1 fail-closed post-state:** `a3_run.py` validates the post-state after every
  child. A successful child with missing/malformed/incomplete/failed post-state
  yields overall status 5; a nonzero child status is preserved and never rescued.
  The parent requires matching run/assignment/database/interpreter/version,
  `gate_pass is True`, empty tripwire, complete startup evidence, mandatory safety
  (`gate=PASS`, `tripwire=EMPTY`, `startup=PASS`, `launch=SUPPRESSED_OK`), exact
  app/store/PRAGMA agreement, an assigned database, and no unexpected assignment
  content.
- **Q2 suppressed safe startup:** the wrapper requires `-E -s -S -B`, refuses a
  preloaded site/startup module, launches application-capable pytest/script
  children through `a3_launch.py`, removes startup injection variables, and uses
  the pinned `.pth` byte baseline. The post-state independently rechecks startup
  flags, application tripwire, user site and `.pth` evidence.
- **Q3 canonical private root before allocation:** `prepare_assignment_root()`
  validates literal `A3_ROOT` and assignment-root components, canonical real
  paths, ownership and private modes before `allocate_assignment()` creates a
  unique direct child. The CP01-A Central root itself was validated before its
  initial allocation and is mode 0700, uid 1001, non-symlink and canonical.

## Actual subprocess boundaries — not uniformly suppressed

The suite must not be described as “all children suppressed”:

1. `run_guard()` deliberately invokes `[PY, a3_db_guard.py]` without `-E -s -S
   -B`. These are direct guard controls, not application-capable wrapped runs.
2. The Q2 pre-gate import control invokes `[PY, '-c', code]` and intentionally
   imports an application root before the gate to prove tripwire rejection.
3. Q1 includes `suppressed=False` to prove the wrapper rejects an unsuppressed
   invocation. `raw` mode intentionally has no gate/post-state and must fail the
   enclosing post-state requirement even when its child exits zero.
4. F03 causal comparison children deliberately use ordinary `-B -c` startup,
   direct `site.addsitedir`, direct `exec`, or an unsuppressed shadow import.
   Their writes are synthetic stand-ins below `A3_ROOT/tmp/controls-r1`; the
   corresponding prevention run must show no such write.
5. F03-P2/P6 launch the suppressed launcher directly to reject unlisted/tampered
   `.pth` content. F03-P6 appends to the private runtime’s real
   `distutils-precedence.pth`, then restores the original bytes in `finally`.
   CP01-B must verify the pinned digest both before and after controls and stop
   on interruption or mismatch.
6. F04 TMPDIR probes use suppressed flags. Q3 wrong-owner and F04 foreign-owner
   controls require passwordless sudo; without it they record FAIL, not skip.
   The current host capability query succeeded, but no owner-changing control
   ran in CP01-A.

## CP01-B containment conditions

- Require the exact recovered CPython 3.12.12 runtime and Central root; never use
  Python 3.11 for application-capable execution.
- Preclude caller DB/assignment state. Require both default DB variables absent
  in the parent; only the wrapper allocates each application database.
- Require `/tmp/a3-tmp` and `/tmp/agrisence-a3-control-protected` absent before
  controls. The latter is a synthetic protected-prefix fixture that the suite
  removes; an unexpected pre-existing object is a stop condition, never cleanup
  authorization.
- Preserve every synthetic artifact and diagnostic. Do not weaken exact exit or
  rejection-reason assertions, import-order guards, post-state checks, or DB
  guards.
- Verify default DB/sidecar absence before and after, private `.pth` restoration,
  unique assignments, and exact 121/121 control results. Historical 121/121 is
  not integrated execution evidence.
- The R2 server-attestation controls validate synthetic records and do not start
  a server. No serving command is included in the bounded CP01-B handoff.
