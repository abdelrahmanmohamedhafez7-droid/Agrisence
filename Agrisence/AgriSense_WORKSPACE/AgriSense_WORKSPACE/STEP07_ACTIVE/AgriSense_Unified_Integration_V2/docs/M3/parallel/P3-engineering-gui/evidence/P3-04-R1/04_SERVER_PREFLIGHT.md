# P3-04-R1 — Browser server preflight

Command (no browser required):

```bash
cd engineering_gui/tests/browser
npm ci
node preflight.mjs
```

Exit code: `0`.

Observed result:

```text
browser server preflight OK on 127.0.0.1:<ephemeral port>
```

What the preflight asserts, in order:

1. `serve.mjs` resolves to `<engineering_gui>/serve.mjs` (the committed
   application server), and that file contains the static-server bootstrap.
2. `playwright.config.mjs` exports `webServer.reuseExistingServer === false`,
   `webServer.command === 'node "<resolved serve.mjs>"'`, `webServer.cwd` equal to
   the application root, and `webServer.url` equal to the configured loopback
   URL.
3. A child process started with the configured command on a free `127.0.0.1`
   port becomes ready; `/` returns 200 and contains `<main id="main-content">`;
   `/src/main.js` and `/assets/tokens.css` return 200; a nonexistent path
   returns 404.
4. A second server started on a port already occupied by another process is
   rejected (non-zero exit or signal) rather than silently sharing the port.

The preflight deliberately does not launch a browser. A successful preflight
therefore proves server identity, startup and static delivery only; it is not
browser-rendering evidence.

The same result is reproducible from the config module alone:

```bash
node -e "import('./playwright.config.mjs').then(m => console.log(m.default.webServer))"
```

which prints `command: node "<…>/engineering_gui/serve.mjs"`,
`cwd: "<…>/engineering_gui"`, `reuseExistingServer: false`.
