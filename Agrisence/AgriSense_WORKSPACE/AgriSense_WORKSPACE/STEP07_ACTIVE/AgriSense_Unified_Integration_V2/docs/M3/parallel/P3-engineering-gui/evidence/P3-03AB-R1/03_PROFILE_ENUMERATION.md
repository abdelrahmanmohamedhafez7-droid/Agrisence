# P3-03AB-R1 — Profile enumeration

**Recorded:** 2026-12-12

## Defect reproduced

`PROFILES[initial]` and `PROFILES[next]` performed ordinary property lookup, so
`constructor`, `toString` and `__proto__` resolved to inherited members and were
accepted as profile names. `new ProfileController("READ_ONLY_BACKEND")` was also
accepted even though the profile is disabled.

## Correction

`isProfileName()` uses
`Object.prototype.hasOwnProperty.call(PROFILES, value)` plus a string check.
`definitionOf()` is shared by the constructor, `select()`, `is()` and
`describeProfile()`, so the same closed enumeration applies everywhere.
The constructor additionally refuses any profile whose `enabledByDefault` is
false, which keeps the ordinary shell on MOCK. A rejected selection returns a
typed `UNKNOWN_PROFILE` or `PROFILE_DISABLED` error and leaves the active
profile, generation and listener set untouched.

## Executed

```
$ node --test tests/profile.test.mjs
# tests 11   # pass 11   # fail 0
```

The test loop reproduces the exact independent names and asserts that profile,
generation and notifications are unchanged after each rejection.

## Limit

The disabled profile remains disabled. Nothing in this change enables a real
backend; the switch remains a hard error until the separately authorized
prerequisites exist.
