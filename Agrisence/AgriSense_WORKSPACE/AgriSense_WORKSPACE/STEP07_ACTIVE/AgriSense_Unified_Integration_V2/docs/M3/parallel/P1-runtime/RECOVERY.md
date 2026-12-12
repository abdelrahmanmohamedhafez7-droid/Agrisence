# Resume CP03

Preserve `/home/user/p1-runtime/candidate-p102` and its verified archives, build tools and successful native stages. Recheck ownership and space. Preserve failed or partial builds for diagnosis; do not rerun the full native recipe over existing source directories. Use `native_stage.sh` only for the first pending stage. Logs in the private prefix are not portable artifacts.

Next: CP03-E: establish canonical packages using the pinned runtime.sh order, then verify freeze, PTH, imports and same-runtime preflight.
