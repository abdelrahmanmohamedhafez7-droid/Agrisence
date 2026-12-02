#!/usr/bin/env python3
"""A4-04 GUI prototype conformance checker — offline, stdlib-only, lane-local.

Run:  python3 check_gui_prototype.py <a4_dir> <backend_root> [--self-test]

Verifies the runnable offline static GUI prototype against the handoff-doc
A4-04 requirements and V4 §7.3 limits:

  1. required files exist (index.html, styles.css, app.js, fixtures bundle +
     manifest, README)
  2. twelve views present consistently in nav, sections, bundle and README
  3. persistent fixture-only indicator in STATIC html (not JS-injected)
  4. zero network constructs in every runtime file (no fetch/XHR/socket/
     remote URL/@import/url(http/remote script)
  5. bundle freshness: deterministic regeneration byte-compares against the
     committed bundle, and every recorded input hash matches disk
  6. every fixture and expected outcome is classified FIXTURE_ONLY
  7. scenario coverage: J1–J6 + fault scenarios, all fixture/view refs resolve
  8. simulation-only controls: all buttons type=button, data-sim previews, no
     forms/file inputs/inline handlers; forbidden physical-authority claim
     phrases absent
  9. accessibility basics: lang, skip link, landmarks, labels, aria-live,
     focus-visible, reduced-motion, viewport meta
 10. bundle manifest self-consistency (output hash/bytes, counts)

Exit: 0 = all pass; 1 = any failure. --self-test corrupts temp copies and
PROVES the checker fails on them (negative control; never shipped as the
default path).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RUNTIME_FILES = ("index.html", "styles.css", "app.js", "fixtures/bundle.js")
FORBIDDEN_NETWORK_TOKENS = (
    "fetch(", "XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon",
    "import(", "http://", "https://", "ws://", "wss://", "@import", "url(http",
)
FORBIDDEN_PHYSICAL_CLAIMS = (
    "pump command delivered water", "lux equals PPFD", "MQ-135 measures CO2",
    "servo command reached position",
)
REQUIRED_VIEWS = (
    "onboarding", "quality-freshness", "history", "journeys", "soil-climate",
    "irrigation-advice", "irrigation-accounting", "windows-ab", "camera-disease",
    "alerts", "registry-lifecycle", "system-health",
)


class Checker:
    def __init__(self):
        self.failures: list[str] = []
        self.checks = 0

    def check(self, ok: bool, msg: str):
        self.checks += 1
        if not ok:
            self.failures.append(msg)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def run_checks(gui: Path, a4: Path, backend: Path, c: Checker, bundle_override: bytes | None = None):
    # ---- 1. files ----
    required_files = RUNTIME_FILES + ("fixtures/bundle-manifest.json", "README.md")
    for rel in required_files:
        c.check((gui / rel).is_file(), f"missing required file: {rel}")
    if c.failures:
        return
    html = (gui / "index.html").read_text(encoding="utf-8")
    css = (gui / "styles.css").read_text(encoding="utf-8")
    app = (gui / "app.js").read_text(encoding="utf-8")
    bundle_bytes = bundle_override if bundle_override is not None else (gui / "fixtures/bundle.js").read_bytes()
    bundle_text = bundle_bytes.decode("utf-8")
    manifest = json.loads((gui / "fixtures/bundle-manifest.json").read_text(encoding="utf-8"))
    readme = (gui / "README.md").read_text(encoding="utf-8")

    # ---- 2. twelve views ----
    nav_views = re.findall(r'class="nav-btn" data-view="([^"]+)"', html)
    c.check(len(nav_views) == 12, f"nav must have exactly 12 view buttons, found {len(nav_views)}")
    c.check(sorted(nav_views) == sorted(REQUIRED_VIEWS), f"nav view ids mismatch: {nav_views}")
    sections = re.findall(r'<section id="view-([^"]+)" class="view" aria-labelledby="([^"]+)"', html)
    c.check(len(sections) == 12, f"must have 12 view sections, found {len(sections)}")
    for sid, hid in sections:
        c.check(f'id="{hid}"' in html, f"section {sid}: aria-labelledby target {hid} missing")
        c.check(sid in REQUIRED_VIEWS, f"unexpected view section id: {sid}")
    # bundle parse (strip the assignment wrapper)
    m = re.match(r"^window\.A4_GUI_BUNDLE = (\{.*\});\n?$", bundle_text, re.S)
    c.check(m is not None, "bundle.js must be a single window.A4_GUI_BUNDLE assignment")
    bundle = None
    if m:
        bundle = json.loads(m.group(1))
    if bundle:
        c.check(sorted(bundle.get("view_order", [])) == sorted(REQUIRED_VIEWS), "bundle view_order mismatch")
        c.check(len(bundle.get("views", {})) == 12, "bundle must define exactly 12 views")
        for vid, v in bundle.get("views", {}).items():
            for field in ("title", "handoff_ref", "summary", "fixture_ids", "endpoint_paths",
                          "semantic_caveats", "planned_refs"):
                c.check(field in v, f"view {vid} missing field {field}")
        for vid in REQUIRED_VIEWS:
            c.check(vid in readme, f"README missing view id: {vid}")

    # ---- 3. persistent fixture-only indicator (static) ----
    c.check('id="fixture-banner"' in html, "static index.html must contain id=fixture-banner")
    c.check("FIXTURE-ONLY" in html.upper(), "banner must carry FIXTURE-ONLY text in static html")
    c.check("NO physical actuation" in html or "NO PHYSICAL ACTUATION" in html.upper(),
            "banner must state no physical actuation")
    banner_pos = html.find('id="fixture-banner"')
    main_pos = html.find("<main")
    c.check(0 <= banner_pos < main_pos, "banner must be static top-level markup before <main>")
    c.check("fixture-banner" not in app or "removeChild" not in app,
            "app.js must not remove the banner")

    # ---- 4. zero network ----
    for rel, text in (("index.html", html), ("styles.css", css), ("app.js", app), ("fixtures/bundle.js", bundle_text)):
        for tok in FORBIDDEN_NETWORK_TOKENS:
            c.check(tok not in text, f"{rel}: forbidden network construct {tok!r}")
    c.check(re.search(r'<script[^>]+src="(?!fixtures/|app\.js)', html) is None,
            "index.html scripts must be local relative files only")
    c.check("<link" not in html or 'href="styles.css"' in html, "no remote stylesheet links allowed")

    # ---- 5. bundle freshness (deterministic regeneration) ----
    with tempfile.TemporaryDirectory() as td:
        tmp_out = Path(td)
        gen = a4 / "conformance" / "tools" / "build_gui_bundle.py"
        c.check(gen.is_file(), "generator missing")
        if gen.is_file():
            proc = subprocess.run(
                [sys.executable, str(gen), str(a4), str(backend), f"--out-dir={tmp_out}"],
                capture_output=True, text=True, timeout=120)
            c.check(proc.returncode == 0, f"generator regeneration failed: {proc.stderr.strip()[:200]}")
            if proc.returncode == 0:
                regen = (tmp_out / "bundle.js").read_bytes()
                c.check(regen == bundle_bytes,
                        "bundle.js is STALE or tampered: deterministic regeneration differs from committed bytes")
                regen_man = (tmp_out / "bundle-manifest.json").read_bytes()
                c.check(regen_man == (gui / "fixtures/bundle-manifest.json").read_bytes(),
                        "bundle-manifest.json differs from deterministic regeneration")
    # input hashes vs disk
    for rel, meta in manifest.get("inputs", {}).items():
        p = a4 / rel if (rel.startswith("packages/") or rel == "interface-inventory.json") else backend / rel
        c.check(p.is_file(), f"manifest input missing on disk: {rel}")
        if p.is_file():
            c.check(sha256_bytes(p.read_bytes()) == meta["sha256"], f"manifest input hash drift: {rel}")

    # ---- 6. FIXTURE_ONLY classification ----
    if bundle:
        for fid, f in bundle.get("fixtures", {}).items():
            c.check(f.get("classification") == "FIXTURE_ONLY", f"fixture {fid} not FIXTURE_ONLY")
        for fid, o in bundle.get("expected_outcomes", {}).items():
            c.check(o.get("classification") == "FIXTURE_ONLY", f"expected-outcome {fid} not FIXTURE_ONLY")

    # ---- 7. scenarios ----
    if bundle:
        sc = bundle.get("scenarios", {})
        so = bundle.get("scenario_order", [])
        for j in ("J1", "J2", "J3", "J4", "J5", "J6"):
            c.check(j in sc, f"scenario missing: {j}")
        faults = [k for k in sc if k.startswith("fault-")]
        c.check(len(faults) >= 5, f"expected >=5 fault scenarios, found {len(faults)}: {faults}")
        for sid, s in sc.items():
            c.check(bool(s.get("label")), f"scenario {sid} missing label")
            for fid in s.get("fixture_ids", []):
                c.check(fid in bundle.get("fixtures", {}), f"scenario {sid}: unknown fixture {fid}")
            for vid in s.get("views", []):
                c.check(vid in bundle.get("views", {}), f"scenario {sid}: unknown view {vid}")
            c.check(len(s.get("fixture_ids", [])) >= 1, f"scenario {sid} references no fixtures")
        c.check(sorted(so) == sorted(sc.keys()), "scenario_order/scenarios key mismatch")

    # ---- 8. simulation-only controls ----
    buttons = re.findall(r"<button([^>]*)>", html)
    c.check(len(buttons) >= 12, f"expected >=12 static buttons, found {len(buttons)}")
    for attrs in buttons:
        c.check('type="button"' in attrs, f"static button missing type=button: {attrs[:60]}")
        c.check("onclick" not in attrs, "inline onclick handler found (use app.js listeners)")
    c.check("<form" not in html, "no <form> allowed (no submissions of any kind)")
    c.check('type="file"' not in html and "type=\"file\"" not in app, "no file inputs (no component upload)")
    c.check("data-sim" in app and "SIMULATION PREVIEW ONLY" in app,
            "app.js must mark controls as simulation previews")
    all_text = html + css + app + bundle_text + readme
    for phrase in FORBIDDEN_PHYSICAL_CLAIMS:
        c.check(phrase not in all_text.lower(), f"forbidden physical-authority claim present: {phrase!r}")

    # ---- 9. accessibility basics ----
    c.check('<html lang="en"' in html, "html must declare lang")
    c.check("skip-link" in html and 'href="#main"' in html and 'id="main"' in html, "skip link -> main required")
    c.check("<nav" in html and 'aria-label' in html, "nav landmark with aria-label required")
    c.check("<main" in html, "main landmark required")
    c.check("<footer" in html, "footer landmark required")
    c.check(re.search(r'<label for="scenario-select"', html) is not None, "scenario select must have a label[for]")
    c.check('aria-live="polite"' in html, "aria-live region required for scenario/log output")
    c.check("<h1" in html, "page must have an h1")
    for sid, hid in re.findall(r'<section id="view-([^"]+)" class="view" aria-labelledby="([^"]+)"', html):
        c.check(re.search(rf'<h2 id="{re.escape(hid)}"', html) is not None, f"view {sid}: h2#{hid} missing")
    c.check(":focus-visible" in css, "CSS must style focus-visible")
    c.check("prefers-reduced-motion" in css, "CSS must honor prefers-reduced-motion")
    c.check('name="viewport"' in html, "viewport meta required (responsive)")

    # ---- 10. manifest self-consistency ----
    out_meta = manifest.get("outputs", {}).get("fixtures/bundle.js", {})
    c.check(out_meta.get("sha256") == sha256_bytes(bundle_bytes), "manifest output sha256 mismatch")
    c.check(out_meta.get("bytes") == len(bundle_bytes), "manifest output bytes mismatch")
    if bundle:
        counts = manifest.get("counts", {})
        c.check(counts.get("views") == len(bundle.get("views", {})), "manifest views count mismatch")
        c.check(counts.get("fixtures") == len(bundle.get("fixtures", {})), "manifest fixtures count mismatch")
        c.check(counts.get("scenarios") == len(bundle.get("scenarios", {})), "manifest scenarios count mismatch")
    c.check("build_gui_bundle.py" in readme and "check_gui_prototype.py" in readme,
            "README must document regeneration + checker commands")


def self_test(gui: Path, a4: Path, backend: Path) -> int:
    """Negative control: corrupt temp copies; the checker MUST fail on them."""
    results = []
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "gui"
        shutil.copytree(gui, base)
        # control 1: pristine copy passes
        c1 = Checker()
        run_checks(base, a4, backend, c1)
        results.append(("pristine copy passes", not c1.failures, c1.failures[:2]))
        # control 2: banner removed -> must fail
        base2 = Path(td) / "gui2"
        shutil.copytree(gui, base2)
        t = (base2 / "index.html").read_text()
        (base2 / "index.html").write_text(t.replace('id="fixture-banner"', 'id="banner-gone"'))
        c2 = Checker()
        run_checks(base2, a4, backend, c2)
        results.append(("banner-removal detected", bool(c2.failures), c2.failures[:2]))
        # control 3: bundle byte tampered -> freshness/hash must fail
        base3 = Path(td) / "gui3"
        shutil.copytree(gui, base3)
        b = (base3 / "fixtures" / "bundle.js").read_bytes()
        (base3 / "fixtures" / "bundle.js").write_bytes(b + b"/*tampered*/")
        c3 = Checker()
        run_checks(base3, a4, backend, c3)
        results.append(("bundle tamper detected", bool(c3.failures), c3.failures[:2]))
        # control 4: nav button removed -> view count must fail
        base4 = Path(td) / "gui4"
        shutil.copytree(gui, base4)
        t = (base4 / "index.html").read_text()
        idx = t.find('<li><button type="button" class="nav-btn" data-view="alerts"')
        if idx != -1:
            end = t.find("</li>", idx) + len("</li>")
            (base4 / "index.html").write_text(t[:idx] + t[end:])
        c4 = Checker()
        run_checks(base4, a4, backend, c4)
        results.append(("nav-view removal detected", bool(c4.failures), c4.failures[:2]))

    ok = True
    print("SELF-TEST (negative controls):")
    for name, passed, sample in results:
        print(f"  {'PASS' if passed else 'FAIL'}: {name}" + ("" if passed else f" -> unexpected: {sample}"))
        ok = ok and passed
    return 0 if ok else 1


def main(argv):
    if len(argv) < 3 or argv[1] in ("-h", "--help"):
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()
    backend = Path(argv[2]).resolve()
    gui = a4 / "gui-prototype"
    if not gui.is_dir():
        print(f"FATAL: {gui} missing", file=sys.stderr)
        return 1
    if "--self-test" in argv:
        return self_test(gui, a4, backend)
    c = Checker()
    run_checks(gui, a4, backend, c)
    print(f"checks_run={c.checks} failures={len(c.failures)}")
    for f_ in c.failures:
        print(f"FAIL: {f_}")
    return 1 if c.failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
