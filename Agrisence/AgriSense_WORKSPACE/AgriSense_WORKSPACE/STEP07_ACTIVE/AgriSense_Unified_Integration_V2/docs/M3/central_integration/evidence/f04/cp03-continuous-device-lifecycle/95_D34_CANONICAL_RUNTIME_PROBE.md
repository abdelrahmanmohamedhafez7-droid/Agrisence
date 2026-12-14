# D34: canonical-runtime readiness probe — blocked

The published consuming-allocation resume manifest at
`post-a7-adoption-entry-readiness/04_runtime/RUNTIME_AND_LINK_ARRANGEMENT.md`
requires the real directory `/home/user/agrisence-a3/runtime`, CPython 3.12.12,
SQLite 3.50.4, OpenSSL 3.0.20, zlib 1.3.1, pinned PTH and freeze digests, and
an A06 probe through the canonical launcher. The actual check
`ls -ld /home/user/agrisence-a3/runtime /home/user/agrisence-a3/runtime/bin/python /home/user/agrisence-a3`
returned exit 2: all three paths absent. Current supplementary Python is 3.11.2,
SQLite 3.40.1 and OpenSSL 3.0.20. It is not the canonical environment. The
manifest says absence requires canonical rebuild; standing constraints prohibit
canonical runtime rebuild here, so no rebuild, fake substitute, or symlink was
attempted.

The actual supplementary A06 attempt (`junit-d34-canonical-runtime-attempt.xml`)
skipped both runtime identity and accepted-source checks: runtime absent and
accepted source commit not reachable in the local object store. Authenticated
`git fetch origin fee52a1a05e843d0cc0a2ca8c5ab42dcc5941d13` recovered only the
accepted source object. The retry (`junit-d34-canonical-runtime-source-retry.xml`)
passed the accepted F02-C source check and **skipped** canonical runtime identity.
The skip is not PASS. No branch switch, runtime rebuild, P1 edit, deployment, or
preflight qualification was performed. Canonical recovery, actual launcher
preflight, runtime fingerprints and final tests remain blocked/open.
