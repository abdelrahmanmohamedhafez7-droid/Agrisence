/** One place per distinct layout, only its picture: whole, a press on the water tank and +, nearest, Reset. node zoomed.mjs <folder> */
import { mkdirSync } from "node:fs";
import { HOSTS, launch, open, originOf, wait } from "./hosts.mjs";
const OUT = process.argv[2]; mkdirSync(OUT, { recursive: true }); const browser = await launch();
for (const id of ["sign-in", "today-greenhouse", "today-field", "today-choose", "guide-field", "irrigation-field", "ventilation-greenhouse", "simulation"]) for (const view of [["en", 1366, "light"], ["ar", 390, "dark"]]) {
  const host = HOSTS.find((h) => h.id === id), s = await open(browser, host, view, { origin: originOf(host) }), { page } = s; await page.evaluate(() => document.querySelector(".scene").scrollIntoView({ block: "center" })); await wait(1500);
  const box = await page.locator(".scene").boundingBox(), shot = (n) => page.screenshot({ path: `${OUT}/${id}-${view[1]}-${n}.jpg`, type: "jpeg", quality: 80, clip: box }), press = async (action, times) => { for (let i = 0; i < times; i++) await page.locator(`[data-action="${action}"]`).click({ force: true }); await wait(3500); };
  await shot(1); const b = await page.locator(".scene-box").boundingBox(), field = host.view === "field"; await page.mouse.click(b.x + b.width * (field ? 0.45 : 0.42), b.y + b.height * 0.55); await press("zoom-in", 3); await shot(2); await press("zoom-in", 8); await shot(3); await press("zoom-reset", 1); await shot(4); await s.context.close();
}
await browser.close();
