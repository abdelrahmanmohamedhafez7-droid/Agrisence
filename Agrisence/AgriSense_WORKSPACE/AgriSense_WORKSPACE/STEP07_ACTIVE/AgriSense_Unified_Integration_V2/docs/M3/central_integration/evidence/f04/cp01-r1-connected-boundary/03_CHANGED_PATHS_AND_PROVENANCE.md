# SOURCE PROVENANCE AND CHANGED PATHS — CP01-R1

Entry HEAD  fcc42192bd6a291032ddeac97f4ae6f3f3d84ae5
Entry TREE  d33baa8e0acad0667e239ba907f72341c34b9e9a

## Changed existing paths (relative to ACTIVE_ROOT)
```
 .../iot/f04_gateway.py                             | 570 ++++++++++++++--
 .../tests/test_f04_causal_controls.py              |  30 +-
 .../tests/test_f04_connected_lifecycle.py          | 749 +++++++++++++++++++++
 3 files changed, 1299 insertions(+), 50 deletions(-)
```

## New paths
```
tests/test_f04_connected_lifecycle.py
```

## Blob SHA-256 of the changed executable files (committed bytes)
  iot/f04_gateway.py                         0ef13d36bbedc22020848cc135f4e4d9845f44925fe899d9e2042604b30608cc
  tests/test_f04_causal_controls.py          9aa123cb86de4f68d891aa8cb51b29533904f081afc341946ef49b142ff630e2
  tests/test_f04_connected_lifecycle.py      f82054c172ff96add9888f77f799f258824e1a557ac6b5ecc55b0fc2e3c13563

## PRESERVED interface — must equal the Central pin
  iot/f04_transport.py                       1a7bb7a5160de9d2f0fa895ab029bd0fd352464f
  Central pin                                1a7bb7a5160de9d2f0fa895ab029bd0fd352464f

## Frozen production blobs — must be unchanged from entry
  iot/f01_contracts.py             33b3d6330de56f6df14e97790a25e30c21a0f45f  MATCH
  iot/f02_ingest.py                8d42790ced6b202bf4705d02aaa2d951c66239d1  MATCH
  iot/f02_b23_executor.py          0e5c803facfc721f442f9ce03438d8a3cf6f5197  MATCH
  iot/f02_b23_validation.py        2b903ade4d8c38eb22248600f7573d428f75543c  MATCH
  iot/f02_sessions.py              bcead1bf72989914e2ec3cb73ac03e0d02223b6f  MATCH
  iot/f03_connected.py             5142eea4fbe6e0f22930fa40a75f48bc0f054faa  MATCH
  iot/f03_schema.py                076f9773d4ff9afdd050f250f118ee499b5c8883  MATCH
  iot/f03_wire.py                  da9f8d5b80257a49d030e06515fb5ffff43e4cb8  MATCH
  iot/f03_ledger.py                c7f87495863fea2d71b0f38de389661c85da1f92  MATCH
  iot/f03_outbox.py                4b8340b90d7ecc807705814898e46f4e46e46a02  MATCH
  rules/common.py                  dd94c67119afe81e68a4250e0d230d76e0312e2d  MATCH
  rules/rule3_dynamic.py           5e898d120da87ed0832246f01cbb16e4533ae8f4  MATCH
  services/vent_controller.py      669ef9dee26f11e69cfa1d8ebf80cf9bb359baae  MATCH
