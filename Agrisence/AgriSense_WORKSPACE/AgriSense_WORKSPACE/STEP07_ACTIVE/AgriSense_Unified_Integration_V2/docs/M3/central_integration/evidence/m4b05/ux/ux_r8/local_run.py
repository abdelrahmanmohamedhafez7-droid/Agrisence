"""UX-R8 GUI closure 3: run LOCAL_RUN.md as it is written.

Every command block is taken from the guide itself and typed into a terminal of its own, with an empty home
folder. Ctrl+C is the real key. Then the pages are opened by local_run_check.mjs. Nothing of the caller's git,
npm or pip settings is used. No password is printed or written to the result.

    python3 local_run.py <result file> <empty folder>              needs UX_CHROMIUM, UX_LIBS, UX_FONTS and
                                                                   the browser package of an installed user_web
"""
import json, os, pathlib, pty, re, shutil, signal, socket, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
RESULT, HOME = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
GUIDE = (HERE / "LOCAL_RUN.md").read_text(encoding="utf-8")
BLOCKS = dict(re.findall(r"```bash (\w+)\n(.*?)```", GUIDE, re.S))
KEEP = ("PATH", "LANG", "TERM", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")
ENV = {k: v for k, v in os.environ.items() if k in KEEP} | {"HOME": str(HOME), "TMPDIR": str(HOME / "tmp")}
HOME.mkdir(parents=True, exist_ok=True); (HOME / "tmp").mkdir(exist_ok=True)
rows = []


def ok(name, passed, detail=None):
    rows.append({"name": name, "pass": bool(passed), **({} if passed else {"detail": detail})})
    print("  ok  " if passed else "  FAIL", name, "" if passed else str(detail)[-900:], flush=True)


class Terminal:
    """One terminal window with one block of the guide in it."""

    def __init__(self, text):
        self.out, self.began = "", time.time()
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(HOME); os.execvpe("bash", ["bash", "-e", "-c", text], ENV)

        # A real window is always read. An unread one fills up, and the program in it then stands still.
        self.over = threading.Event(); threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        while True:
            try: got = os.read(self.fd, 65536)
            except OSError: break
            if not got: break
            self.out += re.sub(r"\x1b\[[0-9;]*m", "", got.decode("utf-8", "replace"))
        self.over.set()

    def until(self, words, seconds):
        end = time.time() + seconds
        while time.time() < end:
            over = self.over.is_set()
            if re.search(words, self.out): return max(1, round(time.time() - self.began))
            if over: return None
            time.sleep(0.2)
        return None

    def end(self, seconds, key=False):
        if key: os.write(self.fd, b"\x03")
        end = time.time() + seconds
        while time.time() < end:
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid: self.over.wait(2); return os.waitstatus_to_exitcode(status)
            time.sleep(0.1)
        os.killpg(self.pid, signal.SIGKILL); return "had to be killed"


def closed(*ports):
    return all(socket.socket().connect_ex(("127.0.0.1", port)) for port in ports)


def browser(name, kind, origin, user, password, **more):
    env = ENV | {k: os.environ[k] for k in ("UX_CHROMIUM", "UX_LIBS", "UX_FONTS")} | {"V2": str(V2), "ORIGIN": origin, "UX_OWNER": user, "UX_PASSWORD": password, "GIT_OPTIONAL_LOCKS": "0", **more}
    done = subprocess.run(["node", str(HERE / "local_run_check.mjs"), str(PAGES), name, kind], env=env, text=True, capture_output=True); print(done.stdout, done.stderr[-600:], flush=True)
    ok(f"in the browser, {name}: every check", done.returncode == 0 and (lambda r: r["passed"] == r["total"] and r["total"] > 0)(json.loads(PAGES.read_text())[name]), done.stdout[-600:])


def boxes(): return sorted(p.name for p in (HOME / "tmp").iterdir() if (p / "authority.sqlite3").exists())


V2 = HOME / "AgriSense/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
PAGES = HOME / "pages.json"; PAGES.unlink(missing_ok=True)
seconds = {}
print("ports free:", closed(8198, 8199, 8000, 5198), flush=True)
for name in ("get", "install"):
    t = Terminal(BLOCKS[name]); code = t.end(1500); seconds[name] = round(time.time() - t.began); ok(f"block '{name}' ends without an error", code == 0, t.out)
git = lambda *a: subprocess.run(["git", "-C", str(HOME / "AgriSense"), *a], env=ENV, text=True, capture_output=True).stdout.strip()
commit = {"commit": git("rev-parse", "HEAD"), "tree": git("rev-parse", "HEAD^{tree}")}

for kind in ("preview", "empty"):
    t = Terminal(BLOCKS["preview"].rstrip("\n") + (" empty\n" if kind == "empty" else "\n")); took = t.until(r"Press Ctrl\+C", 900); seconds[kind] = took
    ok(f"3a, {kind}: the script prints the address of the guide", took and "http://127.0.0.1:8198" in t.out, t.out)
    if took:
        user, password = (re.search(rf"{word}\s+(\S+)", t.out)[1] for word in ("Username", "Password")); ok(f"3a, {kind}: the user name is owner.preview", user == "owner.preview")
        browser(kind, kind, "http://127.0.0.1:8198", user, password); there = len(boxes())
        if kind == "preview":
            twice = Terminal(BLOCKS["preview"]); code = twice.end(30); ok("a second start says that the port is in use", code == 1 and "is already in use" in twice.out, twice.out)
        code = t.end(30, key=True); time.sleep(1); ok(f"3a, {kind}: Ctrl+C stops both services and removes the throwaway farm", closed(8198, 8199) and there == 1 and not boxes(), [code, boxes()])

t = Terminal(BLOCKS["account"]); code = t.end(120); found = re.search(r"user name: (\S+)\s+password: (\S+)", t.out); ok("3b step 1 makes the account and shows it", code == 0 and found, t.out[-300:] if not found else code)
state = HOME / ".local/state/agrisense"; ok("the account file and its folder are private", (state / "account.json").stat().st_mode & 0o077 == 0 and state.stat().st_mode & 0o077 == 0)
revision = ""
for turn in ("own", "again"):
    one = Terminal(BLOCKS["farm"]); took = one.until(r"Uvicorn running on http://127\.0\.0\.1:8000", 240); ok(f"3b step 2, {turn}: the farm service says that it runs", took, one.out)
    # The second time the guide says: only the last line of step 3.
    lines = BLOCKS["notebook"].rstrip("\n").split("\n"); two = Terminal(BLOCKS["notebook"] if turn == "own" else "\n".join([lines[0], lines[-1]])); up = None
    for _ in range(600):
        up = not closed(5198)
        if up or two.over.is_set(): break
        time.sleep(0.5)
    seconds[f"notebook, {turn}"] = round(time.time() - two.began); ok(f"3b step 3, {turn}: the notebook answers at the address of the guide", up, two.out); time.sleep(1)
    browser(turn, turn, "http://127.0.0.1:5198", found[1], found[2], REVISION=str(revision)); revision = json.loads(PAGES.read_text())[turn].get("practice_farm", {}).get("revision", revision)
    two.end(30, key=True); one.end(30, key=True)
    time.sleep(1); ok(f"3b, {turn}: Ctrl+C in both terminals stops both, and the farm's folder stays", closed(8000, 5198) and (state / "allocation/authority.sqlite3").exists())
t = Terminal(f"cd {V2}/user_web && node server/main.mjs"); t.end(20); ok("without NOTEBOOK_UPSTREAM the notebook says what is missing", "NOTEBOOK_UPSTREAM is required" in t.out, t.out)
dirty = git("status", "--porcelain"); ok("the copy of the repository is unchanged by all of it", dirty == "", dirty)
run = lambda *a: subprocess.run(a, env=ENV, text=True, capture_output=True).stdout.strip()
result = {"stage": "UX-R8 GUI closure 3, local run", "status": "not an acceptance", "under_test": commit, "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "method": "every command block of LOCAL_RUN.md, taken from the file and run as written, each in a terminal of its own and with an empty home folder; Ctrl+C is the real key",
          "system": {"kernel": run("uname", "-sr"), "python": run("python3", "--version"), "node": run("node", "--version"), "npm": run("npm", "--version")},
          "addresses": {"3a": "http://127.0.0.1:8198", "3b": "http://127.0.0.1:5198"}, "seconds_here": seconds,
          "synthetic": "throwaway accounts and farms; every reading of the preview is synthetic; the older practice farm on UTC was made for this check", "not_checked": ["Windows, WSL and macOS", "Python 3.12 and 3.13", "a browser other than Chromium 141"],
          "passed": sum(r["pass"] for r in rows), "total": len(rows), "checks": rows, "in_the_browser": json.loads(PAGES.read_text())}
text = json.dumps(result, indent=1, ensure_ascii=False) + "\n"
assert not (found and found[2] in text)
RESULT.write_text(text, encoding="utf-8"); shutil.rmtree(state, ignore_errors=True); print(result["passed"], "of", result["total"], seconds)
