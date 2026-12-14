# General Central TTL-01 bounded supplementary acceptance (owner-relayed)

Published checkpoint: 1089d60a75bcec7e704f4d038b1e6f0ba131ff06. Tree: 7517512eed363cbc1a42f75f9e0c967c423ac3a6.
P4 verified corrected adapter blob 968aeaef7ef133755eb98336bc7d56d58c3695fb: expiry construction/validation failure raises MqttPrePublishRefused instead of silently dropping properties. P4 read the pinned post-TTL continuation record (blob fb477321c28e0041d2d5ab110148a307576e6e2b). General Central reports broker-observed remaining TTL and causal fallback mutation preserved; P4 did not independently reproduce the broker campaign.

TTL-01 supplementary transport scope ACCEPTED per General Central update. Final shared subject/canonical runtime and SC01-SC04 acceptance PENDING. BASE remains immutable and retains the original limitation. Device-side absolute expiry validation remains mandatory. Do not silently adopt the moving Central branch or enable live/physical output. Preserve the earlier TTL-01 disposition as historical evidence. This is an owner-relayed update, not a signed release or production qualification.
