# P3-03B — Remaining limitations

- **No browser engine.** All DOM evidence is jsdom-level; layout, paint, focus
  order and assistive-technology output are not established.
- **No inference.** Edited inputs never produce a computed recommendation; the
  shell shows `NO_CORRESPONDING_FIXTURE_RESULT` instead.
- **Synthetic data.** Series, readings and scenario records are invented and
  remain labelled as such.
- **No scientific conversion.** The four refused conversions are unchanged; the
  sensor page still shows raw values with native units.
- **Local persistence.** Local overrides live only in the session; reloading
  restores the fixture set.
