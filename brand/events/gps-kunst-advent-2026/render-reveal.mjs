// node render-reveal.mjs [woche] [art] [zusatz] [name] [ordner]  — reveal-transparent/ bzw. reveal-weiss/reveal-<woche>-<art>[-name]-<…>.png
// (1080x480). Ohne art (oder art "alle") alle vier; mit zusatz eine schraege Zusatzzeile (reveal.html ?zusatz=).
// Mit ordner landen beide Fassungen dort (transparent/ und weiss/) statt in reveal-transparent/ und reveal-weiss/.
import { chromium } from "/srv/liegeplatz/render/node_modules/playwright-core/index.mjs";
import path from "node:path";
const woche = process.argv[2] || "1";
const nurArt = process.argv[3] && process.argv[3] !== "alle" ? process.argv[3] : null, ordner = process.argv[6], zusatz = process.argv[4], name = process.argv[5] ? `-${process.argv[5]}` : "";
const hier = path.dirname(new URL(import.meta.url).pathname);
const b = await chromium.launch({ executablePath: "/usr/bin/chromium" });
const p = await b.newPage({ viewport: { width: 1080, height: 480 } });
for (const art of nurArt ? [nurArt] : ["titel", "p3", "p2", "p1"]) for (const weiss of [false, true]) {
  const z = zusatz ? `&zusatz=${encodeURIComponent(zusatz)}` : "";
  await p.goto("file://" + path.join(hier, "reveal.html") + `?art=${art}&woche=${woche}${weiss ? "&weiss=1" : ""}${z}`);
  await p.waitForTimeout(400);
  await p.screenshot({ path: path.join(hier, ...(ordner ? [ordner, weiss ? "weiss" : "transparent"] : [`reveal-${weiss ? "weiss" : "transparent"}`]), `reveal-${woche}-${art}${name}-${weiss ? "weiss" : "transparent"}.png`), omitBackground: !weiss });
}
await b.close();
