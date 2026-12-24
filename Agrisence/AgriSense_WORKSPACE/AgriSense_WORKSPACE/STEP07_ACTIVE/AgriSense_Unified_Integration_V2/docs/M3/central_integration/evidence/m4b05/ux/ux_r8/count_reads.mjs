/**
 * UX-R8 follow-up: listens to a published browser script while it runs, without changing it.
 *
 *   COUNTS=<result file> node --import ./count_reads.mjs ../ux_r7/pump_recheck.mjs <result file> open-never
 *
 * For every row the script prints, this writes down how many times the page had asked for the plot's
 * record by then, and how many openings it had sent. A script prints numbers only for a row that fails,
 * so without this the numbers of a run that passes cannot be compared. It also keeps every key press and
 * every such request, with its time and its outcome. It answers, delays and blocks nothing. Text only.
 */
import { createRequire } from "node:module";
import { writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url));
// The same module object the published scripts load, so its browser is the one listened to.
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");

const began = Date.now(), rows = [], events = [], now = () => Date.now() - began;
let reads = 0, openings = 0, steps = 0;
const note = (what, more = {}) => events.push({ ms: now(), what, ...more });
const kind = (q) => { const { pathname } = new URL(q.url());
  if (q.method() === "GET" && pathname.endsWith("/irrigation/status")) return "read";
  if (q.method() === "POST" && pathname.endsWith("/irrigation/simulation")) return "opening";
  return q.method() === "POST" && pathname.endsWith("/irrigation/simulation/transition") ? "step" : null; };

function listen(page) {
  page.on("request", (q) => { const it = kind(q); if (!it) return; if (it === "read") reads += 1; else if (it === "opening") openings += 1; else steps += 1; note(`${it} asked`, { reads }); });
  page.on("requestfailed", (q) => { if (kind(q)) note(`${kind(q)} got no answer`); });
  page.on("response", (r) => { if (kind(r.request())) note(`${kind(r.request())} answered`, { status: r.status() }); });
  const press = page.keyboard.press.bind(page.keyboard);
  page.keyboard.press = (key, ...rest) => { note(`key ${key}`, { reads }); return press(key, ...rest); };
}
const launch = chromium.launch.bind(chromium);
chromium.launch = async (...how) => { const browser = await launch(...how), context = browser.newContext.bind(browser);
  browser.newContext = async (...what) => { const made = await context(...what); made.on("page", listen); return made; }; return browser; };

const say = console.log;
console.log = (...words) => { const text = words.join(" "), row = /^\s*(ok|FAIL)\s+(.*)$/s.exec(text);
  if (row) rows.push({ row: String(words[1]), pass: row[1] === "ok", reads, openings, steps, ms: now(), printed: text }); say(...words); };
process.on("exit", () => writeFileSync(process.env.COUNTS, `${JSON.stringify({ rows, events }, null, 1)}\n`));
