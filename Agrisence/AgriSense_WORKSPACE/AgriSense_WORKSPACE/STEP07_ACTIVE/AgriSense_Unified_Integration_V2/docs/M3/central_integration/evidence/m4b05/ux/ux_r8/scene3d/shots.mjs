/** One picture of the running application for every host, language, theme and width. node shots.mjs <folder> [host,host] */
import { mkdirSync } from "node:fs";
import { HOSTS, VIEWS, launch, open, originOf, wait } from "./hosts.mjs";
const [, , OUT, ONLY] = process.argv; mkdirSync(OUT, { recursive: true });
const browser = await launch();
for (const host of HOSTS.filter((h) => !ONLY || ONLY.split(",").includes(h.id))) for (const view of VIEWS) {
  const s = await open(browser, host, view, { origin: originOf(host) }); await wait(1800);
  await s.page.evaluate(() => document.querySelector(".scene").scrollIntoView({ block: "nearest" })); await wait(200);
  await s.page.screenshot({ path: `${OUT}/${host.id}-${view[0]}-${view[1]}-${view[2]}.jpg`, type: "jpeg", quality: 72 });
  const box = await s.page.evaluate(() => { const b = document.querySelector(".scene-box").getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; });
  console.log(host.id, view.join(" "), s.live ? "live" : "still", box.join("x")); await s.context.close();
}
await browser.close();
