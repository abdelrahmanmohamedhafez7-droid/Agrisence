# CP02B partial mock — read-only fixture replay

Python 3.11+ standard library. Start: `python mock/server.py --host 127.0.0.1 --port 8765 --scenario fixture-replay`. Stop: Ctrl-C. Smoke: `curl http://127.0.0.1:8765/mock/health` and `curl http://127.0.0.1:8765/api/v1/health`.

The response uses a MOCK_ONLY envelope and preserves the original observed payload in `data`; it is **not** a wire-compatible live backend response. No mutations, scientific computations, owner data, network clients, physical devices or credentials. Future synthetic scenario matrix and full contract mock are not implemented; do not use for Flutter acceptance.
