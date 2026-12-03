# CP01-B R4-R3-R4-R2 — durable runtime recovery

CHECKPOINT=`CENTRAL_CP01_B_R4_R3_R4_R2_DURABLE_RUNTIME_RECOVERY_AND_REGRESSION`

This directory is additive. It does not rewrite any historical record.

## Why the durable package exists

The previous attempt root (`/home/user/cp01b-r4r3-attempt-25224b0`) lived outside
the repository and was destroyed by workspace re-provisioning. It held the only
usable copies of `issue_authority.py` and `run-bounded-r4-case.sh`. Every stage of
this lane therefore now runs from committed source via `recover.py`, which needs
no historical path to exist.

## Contents

| File | Purpose |
|---|---|
| `recover.py` | The single executable entrypoint. Validates identity, allocates a private attempt root, verifies recipes and the frozen guard, acquires and verifies the eleven pinned archives, builds and qualifies the runtime, issues fresh measured authority, dispatches bounded cases / full S3 / full regression through the committed A3 wrapper. |
| `publish-guarded.sh` | The only publication path. Binds `refs/heads/arena/b7904c38-agrisence` as an exact literal, refuses the unauthorized spelling, refuses force-requiring histories, and re-verifies the remote by string equality after pushing. |
| `F04-CORRECTION.md` | What the F04 correction changes and why, with the host-only controls actually executed. |
| `PUBLICATION-INCIDENT.md` | The additive incident record for the 2026-12-02 mis-publication. |

## Usage

```bash
export A3_REPO=/home/user/Agrisence
export A3_ATTEMPT_ROOT=/home/user/cp01b-r4r3-r4r2-attempt
python3 -B .../recover.py check-recipes --repo "$A3_REPO"
python3 -B .../recover.py bootstrap --repo "$A3_REPO" --attempt-root "$A3_ATTEMPT_ROOT" --check-frozen
python3 -B .../recover.py fetch --repo "$A3_REPO" --attempt-root "$A3_ATTEMPT_ROOT"
python3 -B .../recover.py build --repo "$A3_REPO" --attempt-root "$A3_ATTEMPT_ROOT"
python3 -B .../recover.py qualify --repo "$A3_REPO" --attempt-root "$A3_ATTEMPT_ROOT"
python3 -B .../recover.py authority --repo "$A3_REPO" --attempt-root "$A3_ATTEMPT_ROOT"
```

`recover.py status` prints which stages are already complete, so an interrupted run
resumes instead of restarting. A stage that cannot measure raises `Blocker` and
exits 3; nothing is fabricated to fill a gap.
