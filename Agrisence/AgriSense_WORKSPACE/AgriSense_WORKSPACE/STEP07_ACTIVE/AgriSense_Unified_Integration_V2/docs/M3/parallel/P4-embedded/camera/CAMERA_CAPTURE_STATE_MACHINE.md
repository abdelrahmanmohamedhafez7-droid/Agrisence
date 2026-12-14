# Proposed camera lifecycle (INTERNAL_REFERENCE_ONLY)
The paired finite transition table is proposed local vocabulary,not extra wire statuses.
Reserve identity and bounded buffer lease before fake capture. Retain original bytes hash,
length,resource/binding and expiry through upload; a different capture cannot replace it.
Queue and buffers have explicit test-only caps. Journal full refuses; metadata is retained
rather than unsafe eviction/reuse. Real storage retention/erasure requires approved G03.

Synthetic upload handed-off means awaiting receipt,not durable. Definite refusal is not
unknown delivery. Indeterminate upload remains unresolved; never automatic retry. Only
REFUSED with explicit future-contract synthetic retry grant permits a bounded retry,
same original identity/digest and absolute expiry. No retry of unresolved capture/upload.
Capture/network/time/storage failure never creates success. Expiry releases RAM buffer,
keeps immutable identity/outcome metadata and does not claim backend deletion/no delivery.
Restart discards RAM images,marks all nonterminal records uncertain,never recaptures or
uploads; durable claims remain recorded claims but do not re-notify or imply inference.
An empty volatile map does not prove successful upload. Missing/corrupt recovery snapshot
is failclosed; production recovery/provider and physical camera qualification absent.
