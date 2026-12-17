"""P5 G01 storage/auth CP01 bounded executable harness (isolated, synthetic only).

This package is a development-lane verification harness. It does NOT implement
production authentication, production authorization, a production identity store
or a migration. It exercises the ALREADY ACCEPTED source primitives in disposable
synthetic /tmp sandboxes:

  * F02 managed synthetic registry + boot/session authority
    (``iot.f02_database``, ``iot.f02_managed_database``, ``iot.f02_registry``,
    ``iot.f02_sessions``), and
  * F03 caller-authority admission gate + command ledger
    (``iot.f03_authority.admit``, ``iot.f03_ledger.submit``, ``iot.f03_schema``).

The only principal types reachable here are the accepted synthetic ones
(``SyntheticAdministrator``, ``SyntheticPrincipal``) and the isolated
``FixtureAuthorization``. Results are therefore explicitly classified as
SYNTHETIC BOUNDED AUTHORITY VERIFICATION, never as authenticated-user readiness.
"""
