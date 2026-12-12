# P3-01 Initial Remote Reference Inventory

Two authenticated reads of `git ls-remote --heads origin` were taken: one at the
entry gate and one immediately before publication. Both returned **29 heads**.
No tag refs exist (`--tags` returned 0 lines).

## 1. Inventory at entry (before any P3 commit)

```
be540d36114e81e8694deead5462d06e382aeabc  refs/heads/arena/0561e9ea-agrisence
e6238be926f1ea35b73d4f76ea0bab2b3039a66e  refs/heads/arena/2992a1da-agrisence
515f0fbefed8ac73712fab764aeb4423a0e54f83  refs/heads/arena/2992a1da-agrisense
73075c2952d1fc4d42a82735e09a883f5443d150  refs/heads/arena/33eb9825-agrisence
a7393fbbf0e1d61daf8b308d69836b8fe2d71b92  refs/heads/arena/38ada4cb-agrisence
41db190a46bd7427c0077035df8d13c0ceb34a22  refs/heads/arena/39adb68d-agrisence
c47f4a9e3c4d49245865c98ec271d55f19ab5062  refs/heads/arena/4b693cfa-agrisence
0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c  refs/heads/arena/797cdd6a-agrisence
40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9  refs/heads/arena/ab4efc72-agrisence
d62fd8313f1ff9d566c381ac1e784a943cdc9d33  refs/heads/arena/b7904c38-agrisence
91ff1cf386e38d273f0c7384ac6c4472c480eabb  refs/heads/arena/b7904c38-agrisense
bca1ad5a580492f15c9b2f5df672aeb0fb3bbe0d  refs/heads/arena/d047b5b9-agrisence
2c3c4775ab28e1618abb72a4ef64d7e4c1db76c4  refs/heads/arena/eb780cb6-agrisence
f27007e37a91555530d006f1c78f50c3e5657d0b  refs/heads/arena/eb780cb6-agrisense
22df2cddf82983da3f7cce19b9931f2ebc56031b  refs/heads/arena/m3-a-audit
ce12feb1718cd3b3f0ff87d8527be7682545a18c  refs/heads/arena/m3-b-ai-integration
687912b4789d5a66ea2ead97ef4d45e2d22942fe  refs/heads/arena/m3-c-soil-nutrition
29defeb7d6d02a73d2b13d209cbf4ec9e5de364f  refs/heads/arena/m3-d-irrigation-simulation
fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd  refs/heads/arena/m3-e-ventilation-simulation
d80f903eb4d980c8e21d64447c31fc904f860a86  refs/heads/main
40e6eb71f4ffa1e720a82bcff31dd6ed13ae07dd  refs/heads/parallel/a5-offline-tooling
d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d  refs/heads/parallel/a6-storage-auth
d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d  refs/heads/parallel/a7-secure-transport
41db190a46bd7427c0077035df8d13c0ceb34a22  refs/heads/parallel/central-integration
d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d  refs/heads/parallel/integration-preparation
ad0ee98dfd76346f7e0e341b0558d8a023cf08d3  refs/heads/parallel/p1-runtime-recovery
ad0ee98dfd76346f7e0e341b0558d8a023cf08d3  refs/heads/parallel/p3-engineering-gui
ad0ee98dfd76346f7e0e341b0558d8a023cf08d3  refs/heads/parallel/p4-embedded-handoff
d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d  refs/heads/parallel/s4-disease-compatibility
```

## 2. Classification of refs

* **Designated publication target** — `refs/heads/parallel/p3-engineering-gui`
  at `ad0ee98…`, exactly `EXPECTED_ENTRY_HEAD`.
* **Immutable base dependency** — the same object, also reachable from
  `parallel/p1-runtime-recovery` and `parallel/p4-embedded-handoff` (both
  pinned to the same SHA; not written to).
* **Protected references** — `main` (`d80f903…`) and the General Central branch
  `arena/b7904c38-agrisence` (`d62fd831…`). Neither was modified.
* **Immutable dependency commits read-only** — `arena/ab4efc72-agrisence`
  (A4 final handoff) and `arena/2992a1da-agrisence` (A7 certified final).
* **Concurrent authorized movement** — none observed. The 29-head count and the
  individual SHAs are identical in both reads; in particular `main` and the
  General Central ref did not move.

## 3. Post-publication readback

Captured after the publication commit. The readback compares the target ref,
its tree, its parent, and the full 29-head inventory.

```
$ git ls-remote --heads origin refs/heads/parallel/p3-engineering-gui
260abc8fd3b4961e8e4580c26a83c7205e7d1341  refs/heads/parallel/p3-engineering-gui

$ git rev-parse 260abc8f^{tree}
8b51a318737d20b6f932d2d80019bfbd26163155

$ git rev-parse 260abc8f^
ad0ee98dfd76346f7e0e341b0558d8a023cf08d3
```

A full `git ls-remote --heads origin` after the push returned **29 heads** —
the same count and the same per-ref SHAs as the entry inventory, except for
the designated target, which moved from `ad0ee98…` to `260abc8f…`. No ref was
added or removed. `main` (`d80f903…`) and
`arena/b7904c38-agrisence` (`d62fd831…`) were unchanged. The push was a
fast-forward (`ad0ee98d..260abc8f`, one commit, no merge commit).

A later full inventory, taken after the metadata commits, returned **30 heads**.
Exactly one ref was added relative to the entry inventory:

```
ad0ee98dfd76346f7e0e341b0558d8a023cf08d3  refs/heads/parallel/p2-flutter-handoff
```

It points at the entry commit, not at any commit produced by this checkpoint,
and was not created or written here; the only ref written by this checkpoint is
`refs/heads/parallel/p3-engineering-gui`. No ref was removed. The addition is
recorded so that a later reader does not attribute an unexplained head-count
change to this lane; the per-ref comparison remains the authoritative check.

This readback was recorded after the publication commit and therefore required
a further metadata-only commit. That follow-up changes no evidence; see
`STATUS.md` §10.2.

## 4. Non-claims

* A same-count inventory is not by itself proof of "no writes to other refs";
  the proof is the per-ref SHA comparison of the two reads plus the absence
  of any push to a non-target ref in this session.
* The inventory is a point-in-time observation. Later authorized movement by
  other lanes is not attributable to this checkpoint.
* A commit's own SHA is never embedded in that commit. `STATUS.md` §8.1 records
  the content-bearing publication commit (`260abc8f…`) and treats the tip of
  the branch as the current location of the document, rather than attempting to
  state its own hash from inside itself.

### 3.1 Revision R1 readback

Recorded after the correction revision was published. The revision is an
additional commit on the same branch; it does not rewrite or amend the accepted
discovery publication.

```
$ git ls-remote --heads origin refs/heads/parallel/p3-engineering-gui
4d8bfc850f33ca751b5b6f274c862b324ee854a6  refs/heads/parallel/p3-engineering-gui

$ git rev-parse 4d8bfc85^{tree}
998004e2476e413b19981471c6ff3ed6be37ab28

$ git rev-parse 4d8bfc85^
2be24d273bd4b9d7448af9357d1fd4e32e80ca46
```

The revision tree equals the local tree (`998004e2…`). Re-hashing every entry
of the regenerated `HANDOFF_MANIFEST.json` directly from the published commit's
blobs produced 0 size mismatches and 0 SHA-256 mismatches across 21 entries.
The head count was unchanged by this revision; the only ref written remains
`refs/heads/parallel/p3-engineering-gui`.
