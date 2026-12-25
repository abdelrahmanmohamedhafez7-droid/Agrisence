/** Render the eight fixed pictures from the built model itself. node stills.mjs <built assets folder> <out folder> */
import { readdirSync, writeFileSync } from "node:fs";
import { ORIGIN, launch } from "./hosts.mjs";
const [, , BUILT, OUT] = process.argv, chunk = readdirSync(BUILT).find((f) => /^FarmScene-.*\.js$/.test(f));
const browser = await launch(), page = await browser.newPage(); await page.goto(`${ORIGIN}/login`);
for (const [view, name, h] of [["hero", "farm", 640], ["house", "house", 640], ["field", "field", 720], ["bench", "bench", 640]]) for (const dusk of [false, true]) {
  const data = await page.evaluate(async ([src, state, height]) => {
    const { FarmScene } = await import(src), canvas = document.createElement("canvas");
    const model = new FarmScene(canvas, state); model.lighten(1); model.resize(1040, height); return canvas.toDataURL("image/webp", 0.86);
  }, [`/assets/${chunk}`, { view, dusk, moisture: null, vents: { a: "closed", b: "closed" }, water: false, selected: false }, h]);
  const bytes = Buffer.from(data.split(",")[1], "base64"); writeFileSync(`${OUT}/${name}-${dusk ? "dusk" : "day"}.webp`, bytes); console.log(name, dusk, bytes.length);
}
await browser.close();
