# GC-S17-R1 publication receipt

| key | value |
| --- | --- |
| branch | `arena/92fe256e-agrisence` |
| previous head on this lane | `121bb387` (S17, Central-verified) → fast-forward, no rewrite |
| frozen candidate (tested source) | head `1267b623944d986add150753a918d681b9f6f164`, tree `fd732d1f9fae4ffdbea954afe387747f349235ec` |
| published head | `b59a68fdcb7645c0ab59ee16c94c8e1e64c55860` |
| published tree | `c088b1564bf93b31280f0dca32906b2e487932bc` |

## Authenticated readback

```
$ git ls-remote origin 'refs/heads/arena/92fe256e-agrisence' 'refs/heads/arena/92fe256e-agrisense' \
      'refs/heads/main' 'refs/heads/parallel/central-integration' \
      'refs/heads/arena/b7904c38-agrisence' 'refs/heads/parallel/p1-runtime-recovery' \
      'refs/heads/arena/803721a2-agrisence'
b59a68fdcb7645c0ab59ee16c94c8e1e64c55860    refs/heads/arena/92fe256e-agrisence
3649cc69e16ecd49d80ca08a0bf806738a1f888f    refs/heads/arena/b7904c38-agrisence
d80f903eb4d980c8e21d64447c31fc904f860a86    refs/heads/main
41db190a46bd7427c0077035df8d13c0ceb34a22    refs/heads/parallel/central-integration
ad830a796473485dc0ca9c15db4dd8ba842e5fb4    refs/heads/parallel/p1-runtime-recovery
cf6ec59634987594c0a07ade0611f405cc4826ee    refs/heads/arena/803721a2-agrisence

$ git rev-parse origin/arena/92fe256e-agrisence origin/arena/92fe256e-agrisence^{tree}
b59a68fdcb7645c0ab59ee16c94c8e1e64c55860
c088b1564bf93b31280f0dca32906b2e487932bc
```

The fetched object graph — not a local assumption — produced commit and tree. The
similarly named `arena/92fe256e-agrisense` reference is **absent** from the listing, as
Central independently confirmed.

## Protected references

| ref | observed now | written by this lane |
| --- | --- | --- |
| `refs/heads/main` | `d80f903e` | no |
| `refs/heads/parallel/central-integration` | `41db190a` | no |
| `refs/heads/arena/b7904c38-agrisence` | `3649cc69` | no |
| `refs/heads/parallel/p1-runtime-recovery` | `ad830a79` | no |
| `refs/heads/arena/803721a2-agrisence` | `cf6ec596` | no |

`arena/b7904c38-agrisence` (`3649cc69`) and `parallel/central-integration` (`41db190a`) are
distinct references and are not conflated anywhere in this packet.

## Frozen tree versus published tree

```
$ git diff --stat 1267b623 HEAD      # before this receipt was added
 .../g01/s17-r1/README.md              | 112 ++++++++++++++++++++
 .../g01/s17-r1/fingerprint-after.json |  13 +++
 .../g01/s17-r1/fingerprint-before.json|  13 +++
 .../g01/s17-r1/junit-a06-native.xml   |   1 +
 .../g01/s17-r1/junit-b07-native.xml   |   1 +
 .../g01/s17-r1/junit-f02-native.xml   |   1 +
 .../g01/s17-r1/junit-f04-native.xml   |   1 +
 .../g01/s17-r1/junit-g01-native.xml   |   1 +
```

Eight files, all under `docs/M3/central_integration/evidence/g01/s17-r1/`: the packet, the
two fingerprints and the five JUnit files. **No `*.py`, no `*.sh`, no test, no configuration
differs** between the frozen candidate that executed and the published tree. The frozen tree
`fd732d1f` is therefore *not* the published tree `c088b156`, and this receipt says so rather
than labelling one as the other.
