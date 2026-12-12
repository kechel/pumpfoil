// node render-reveal.mjs <zielordner> [woche]  — reveal-<woche>-<titel|p3|p2|p1>-<transparent|weiss>.png (1080x480)
import { chromium } from "/srv/liegeplatz/render/node_modules/playwright-core/index.mjs";
import path from "node:path";
const ziel = process.argv[2] || ".", woche = process.argv[3] || "1";
const hier = path.dirname(new URL(import.meta.url).pathname);
const b = await chromium.launch({ executablePath: "/usr/bin/chromium" });
const p = await b.newPage({ viewport: { width: 1080, height: 480 } });
for (const art of ["titel", "p3", "p2", "p1"]) for (const weiss of [false, true]) {
  await p.goto("file://" + path.join(hier, "reveal.html") + `?art=${art}&woche=${woche}${weiss ? "&weiss=1" : ""}`);
  await p.waitForTimeout(400);
  await p.screenshot({ path: path.join(ziel, `reveal-${woche}-${art}-${weiss ? "weiss" : "transparent"}.png`), omitBackground: !weiss });
}
await b.close();
