/**
 * UX-R8 GUI closure 3: when does the focus mark appear? Read-only: Tab is pressed on five pages, and the
 * outline of the focused element is read in the same moment, one and two frames later, and after 250 ms.
 * The same is done with less motion asked for and without, and once with every transition switched off by
 * the test, to tell a missing mark from one that is only read too early. Text only. Not an acceptance.
 *
 *   node focus_timing.mjs <result file> <name>
 */
import { ORIGIN, UX_OWNER, launch, report, sign, wait } from "./lib.mjs";
const [, , FILE, NAME] = process.argv, { ok, notes, save } = report(FILE, NAME);
const PATHS = ["/settings", "/reports", "/history", "/simulation", "/irrigation"], HOW = { "less motion": ["reduce", false], "normal motion": ["no-preference", false], "less motion, transitions off": ["reduce", true] };
const browser = await launch();
try {
  for (const [lang, size] of [["en", [1366, 900]], ["ar", [390, 844]]]) for (const [how, [reducedMotion, off]] of Object.entries(HOW)) {
    const context = await browser.newContext({ viewport: { width: size[0], height: size[1] }, reducedMotion });
    await context.addInitScript((l) => { localStorage.setItem("agrisense.notebook.locale", l); localStorage.setItem("agrisense.notebook.scope", JSON.stringify({ farm: "farm-a", plot: "plot-1" })); }, lang);
    if ((await sign(context, UX_OWNER)).status() !== 200) throw new Error("sign-in failed");
    const page = await context.newPage(), sum = { stops: 0, at_once: 0, after_one_frame: 0, after_two_frames: 0, after_250_ms: 0, outline_in_transition_when_read_at_once: 0, transition: {}, never: [] };
    for (const to of PATHS) {
      await page.goto(ORIGIN + to); await page.waitForSelector("main h1"); await wait(2500); if (off) await page.evaluate(() => { const sheet = new CSSStyleSheet(); sheet.insertRule("*,*::before,*::after{transition:none!important}"); document.adoptedStyleSheets = [sheet]; }); // the app refuses style tags
      await page.evaluate(() => { document.activeElement?.blur(); scrollTo(0, 0); });
      for (let i = 0; i < 30; i += 1) { await page.keyboard.press("Tab"); const seen = await page.evaluate(async () => {
        const e = document.activeElement; if (!e || e === document.body) return null;
        const mark = () => { const c = getComputedStyle(e); return (c.outlineStyle !== "none" && parseFloat(c.outlineWidth) > 0) || c.boxShadow !== "none"; }, frame = () => new Promise((done) => requestAnimationFrame(done));
        const c = getComputedStyle(e), first = mark(), moving = e.getAnimations().some((a) => /outline/.test(a.transitionProperty ?? "")), how = `${c.transitionProperty} ${c.transitionDuration}`; await frame(); const one = mark(); await frame(); const two = mark(); await new Promise((done) => setTimeout(done, 250));
        return { all: [first, one, two, mark()], moving, how, name: (e.getAttribute("aria-label") || e.textContent).trim().slice(0, 40), tag: e.tagName }; });
        if (!seen) continue; sum.stops += 1; ["at_once", "after_one_frame", "after_two_frames", "after_250_ms"].forEach((key, n) => { if (seen.all[n]) sum[key] += 1; }); if (seen.moving) sum.outline_in_transition_when_read_at_once += 1; sum.transition[seen.how] = (sum.transition[seen.how] ?? 0) + 1; if (!seen.all[3]) sum.never.push([to, seen.tag, seen.name]); }
    }
    const tag = `${lang} ${size[0]}, ${how}`; (notes.counts ??= {})[tag] = sum; console.log(tag, JSON.stringify(sum));
    ok(`${tag}: every stop has a focus mark two frames after Tab, and keeps it`, sum.stops > 60 && sum.after_two_frames === sum.stops && !sum.never.length, sum); await context.close();
  }
} catch (error) { ok("the script came to its end", false, String(error).slice(0, 600)); } finally { await browser.close(); save(); }
