# S10-CP00 — actual environment survival

## What was found

| subject | state |
|---|---|
| repository checkout | **present**, at `cf6ec596` (F05 base) with 77 dirty paths |
| working-tree content | **byte-identical to the published S09 tree** `65065b16…` (staged diff against `origin/arena/92fe256e-agrisence`: 0 files) |
| `origin/arena/92fe256e-agrisence` | `5711ff15a8960334999325c7b516cd37855af524` (S09 final) |
| `/home/user/p1s04-runtime` | **absent** |
| `/home/user/p1s04-broker` | **absent** |
| `/home/user/p1s04-evidence` | **absent** |

The checkout was not restarted from `main`, from `arena/803721a2`, or from any P5
branch: the local branch pointer was moved to the published execution ref after the
content comparison proved nothing unique was lost. Head is now the published S09
final commit.

## Runtime decision, stated exactly

`PREVIOUS_RUNTIME_SURVIVAL=ABSENT`. No timestamp was used as identity: the payload
is gone from this allocation, so `C13_FINGERPRINT` cannot be recomputed and the
previous identity is **not claimed preserved** by measurement here.

A replacement was **not** started. The accepted P1 recovery controller requires its
locked archives and wheels plus a CPython 3.12.12 base; this allocation has a system
CPython 3.11.2, no locked archive set, and no surviving cache. Starting a target that
could not reproduce the accepted tuple would consume the single conditional
replacement authorization (`GC_S10_SINGLE_REPLACEMENT_IF_CONFIRMED_LOST_01`) for no
qualification. `REPLACEMENT_TARGETS_STARTED=0`, authorization intact.

Consequently: **no native qualification is claimed anywhere in this checkpoint.** All
results below are labelled `HOST_TESTED` on CPython 3.11.2 / SQLite 3.40.1.

## Host test environment

A new, isolated host venv (`/home/user/s10-hostenv`) was provisioned from PyPI with
pytest 9.2.0, fastapi, httpx, python-multipart, rfc8785 0.1.4, Pillow, numpy,
jsonschema. It is **not** the scientific venv (which does not exist here) and no
package was installed into any qualified environment. Paho is absent and was not
installed. All execution used `-B`, `PYTHONDONTWRITEBYTECODE=1` and
`-p no:cacheprovider`.
