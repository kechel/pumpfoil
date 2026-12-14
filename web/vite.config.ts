import { execSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

// Build-Stempel: Datum + kurzer Hash des letzten Commits, der die WEB-APP selbst aendert (14.12.2026, Variante A).
// Der Stempel steckt im Bundle -> jede Aenderung loest ein PWA-Update aus. Frueher: Tagesdatum + HEAD des ganzen
// Repos -> jeder Server-/Doku-Commit und jeder neue Kalendertag machte aus dem naechsten Web-Build ein „Update",
// obwohl sich an der App nichts geaendert hatte. Jetzt nur noch die Pfade, die in den Build eingehen; ein Bau aus
// einem Stand mit uncommitteten Aenderungen darin bekommt ein „+" (der Inhalt aendert dann ohnehin die Hashes).
const WEB_DIR = new URL(".", import.meta.url).pathname;
const BUILD_PFADE = "src public index.html vite.config.ts package.json package-lock.json tailwind.config.js postcss.config.js";
function buildStamp(): string {
  try {
    const stempel = execSync(`git log -1 --format=%cs·%h -- ${BUILD_PFADE}`, { cwd: WEB_DIR }).toString().trim();
    const dreckig = execSync(`git status --porcelain -- ${BUILD_PFADE}`, { cwd: WEB_DIR }).toString().trim() !== "";
    if (stempel) return stempel + (dreckig ? "+" : "");
  } catch { /* ohne git: Datum */ }
  return new Date().toISOString().slice(0, 10);
}

// Pflicht-Stufe aus src/lib/appUpdate.ts (Variante E) — per Text gelesen, damit die Vite-Konfiguration kein
// React-Modul laden muss. Steht in version.json; eine offene aeltere Seite vergleicht sie mit ihrer eigenen.
const WEB_PFLICHT = Number(/export const WEB_PFLICHT = (\d+)/.exec(readFileSync(new URL("./src/lib/appUpdate.ts", import.meta.url), "utf8"))?.[1] ?? 0);

// Dev-Server auf 8090 (passt zur Apache-Reverse-Proxy-Config). Im Dev wird /api
// an den lokal laufenden FastAPI-Server (Port 8000) weitergereicht.
const APP_BUILD = buildStamp();

export default defineConfig({
  // im Bundle (Settings-Anzeige) UND als statische /version.json (die laufende PWA
  // fragt sie ab, um im Update-Hinweis die NEUE Version zu nennen).
  define: { __APP_BUILD__: JSON.stringify(APP_BUILD) },
  plugins: [
    { name: "emit-version",
      generateBundle() {
        this.emitFile({ type: "asset", fileName: "version.json", source: JSON.stringify({ build: APP_BUILD, pflicht: WEB_PFLICHT }) });
      } },
    react(),
    VitePWA({
      // registerType "prompt" (Registrierung + Reload-Steuerung in PwaStatus), ABER seit 24.10.2026
      // skipWaiting + clientsClaim: eine neue Fassung wird SOFORT aktiv. Anlass: Jans installierte PWA
      // blieb weiss haengen — eine kaputte alte Huelle zeigt kein Update-Banner, also wartete die
      // neue Fassung ewig, und jedes Neuladen kam wieder aus dem alten Cache. sw.js holt der Browser
      // bei jedem Start ungecacht; das ist der einzige Weg, festgefahrene Apps aus der Ferne zu
      // erreichen. Den Seiten-Reload danach macht PwaStatus erst beim naechsten Seitenwechsel (nie
      // mitten beim Tippen); fehlt einer offenen Seite danach ein alter Chunk, liefert der Server ihn
      // aus dem Asset-Archiv (scripts/assets-archiv.mjs) bzw. app-watchdog.js startet hart neu.
      registerType: "prompt",
      injectRegister: false,        // Registrierung via useRegisterSW (PwaStatus)
      manifest: false,              // wir behalten public/manifest.webmanifest
      workbox: {
        // NUR die App-Shell vorab cachen (JS/CSS/HTML/Fonts/kleine SVGs). Bilder (png/webp:
        // Changelog/Brand/Screenshots) NICHT precachen — das blähte den Precache auf ~10 MB und
        // verzögerte die SW-Installation/-Aktivierung bei jedem Update (langes „Laden"). Bilder
        // kommen bei Bedarf über runtimeCaching (static-img, unten).
        globPatterns: ["**/*.{js,css,html,svg,woff2}"],
        // Flaggen (02.11.2026, ~250 SVG, 2,8 MB) nicht vorab cachen — nur beim Teilen und im Profil gebraucht.
        // media-*: Video-Muxer nur bei Bedarf; strudel-host.*: eigene Seite mit eigener CSP, nie aus dem SW (docs/MEDIA.md)
        globIgnores: ["flags/**", "assets/media-*.js", "strudel-host.*"],
        // Das App-Bundle hat 2026-07-26 die Workbox-Standardgrenze von 2 MiB überschritten →
        // Build brach ab und der SW wäre ohne App-Shell ausgeliefert worden (kein Offline).
        // Grenze hochgezogen; TODO bleibt: das Bundle per Code-Splitting kleiner machen.
        // 23.10.2026: 5 MiB gerissen (5,26 MB, CI-Web-Build rot). Danach Code-Splitting (Seiten per
        // React.lazy in main.tsx, Sprachen per ladeSprache in i18n): index.js 1,85 MB. Grenze bewusst
        // eng als Waechter — reisst sie wieder, gehoert etwas Neues in eine eigene Datei, nicht die
        // Grenze hoch.
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
        skipWaiting: true,
        clientsClaim: true,
        cleanupOutdatedCaches: true,
        // Web-Push-Handler + lesende Kopie (docs/ERSATZ-SERVER.md). kopie-sw.js registriert seinen fetch-Listener VOR den
        // Workbox-Routen und antwortet nur im Kopie-Modus selbst — sonst laeuft jede Anfrage unveraendert durch Workbox.
        importScripts: ["/push-sw.js", "/kopie-sw.js"],
        navigateFallback: "/index.html",
        // /demo + die OAuth-Brücken (…-oauth) liefert der Server selbst aus —
        // ohne Ausnahme zeigt der SW dafür die gecachte SPA-Shell (= 404 im Router).
        //
        // sitemap.xml, robots.txt, .well-known und die Google-Bestätigungsdatei kamen am
        // 06.09.2026 dazu, nachdem `pumpfoil.org/sitemap.xml` im Browser auf der Startseite
        // landete: der SW beantwortet JEDE Navigation aus dem Cache mit `index.html`, der
        // Router sieht dann `/sitemap.xml`, erkennt darin keine Sprache und leitet auf `/`.
        // Googlebot führt keinen Service Worker aus und bekam die Datei — für Menschen (und
        // für die Prüfung in der Search Console) war sie aber unerreichbar.
        navigateFallbackDenylist: [
          // /promo kam am 11.09.2026 dazu: die Endcards zum Verlinken in Foren lagen richtig
          // auf dem Server, der SW beantwortete den Aufruf aber aus dem Cache mit der App-Shell
          // — im Browser stand dann „Unexpected Application Error! 404 Not Found" aus dem
          // Router. Genau der Fall, den der Absatz darueber beschreibt.
          // /landing-vorschau zeigt die Seiten der Zusatz-Domains (foilers.org & Co.)
          // unter pumpfoil.org an, solange der Proxy dort noch umleitet.
          /^\/api/, /^\/fed\//, /^\/media/, /^\/demo/, /^\/promo/, /^\/landing-vorschau/, /-oauth(\?|$)/,
          // Strudel-Wirt der Media-Ansicht: braucht SEINE Server-CSP (mit unsafe-eval), nie die App-Shell.
          /^\/strudel-host/,
          /^\/sitemap\.xml$/, /^\/robots\.txt$/, /^\/\.well-known/,
          // Bilder und Clips per Direktlink (04.11.2026): /icon-512.png, /guide/… usw. liegen NICHT im Precache
          // (globPatterns ohne png/webp). Wer die PWA im Browser hatte und so einen Link oeffnete, bekam sonst die
          // App-Shell und die 404-Seite des Routers statt des Bildes — derselbe Fall wie /promo oben.
          /\.(png|jpe?g|webp|gif|ico|mp4|webm)$/i,
          // Unser eigener MCP-Zugang (25.09.2026). `/mcp` und die vier OAuth-Endpunkte gehoeren
          // dem Server.
          //
          // `/oauth/consent` steht hier MIT, obwohl es eine echte Seite der App ist — und das ist
          // der Grund: Jans erster Verbindungsversuch endete dort mit „Unexpected Application
          // Error! 404 Not Found". Die Route gab es im frisch gebauten Bundle laengst; sein
          // Browser bekam aber die GECACHTE Huelle mitsamt dem ALTEN Bundle, das sie noch nicht
          // kannte (registerType „prompt": die neue Fassung wartet, bis der Nutzer zustimmt).
          // Eine Zustimmungsseite darf nie aus einem alten Cache kommen — sie wird aus einem
          // fremden Programm heraus aufgerufen, genau einmal, und ein 404 dort sieht aus wie ein
          // kaputter Dienst. Mit der Ausnahme holt der Browser die Huelle vom Server, also immer
          // die aktuelle.
          /^\/mcp$/, /^\/oauth\//,
          // Search Console legt eine Datei wie `google1a2b3c4d5e.html` in den Wurzelordner.
          /^\/google[0-9a-f]+\.html$/,
        ],
        runtimeCaching: [
          {
            // Likes offline -> in Background-Sync-Queue, Versand sobald wieder online
            urlPattern: ({ url }) => /^\/api\/community\/sessions\/\d+\/like$/.test(url.pathname),
            handler: "NetworkOnly",
            method: "POST",
            options: {
              backgroundSync: { name: "like-queue", options: { maxRetentionTime: 24 * 60 } },
            },
          },
          // Sessionlisten: SOFORT aus dem Cache zeigen, parallel nachladen (15.09.2026).
          //
          // Vorher stand hier NetworkFirst mit 4 s Timeout — die PWA wartete also erst aufs
          // Netz, bevor ueberhaupt etwas zu sehen war, und lieferte nach dem Timeout trotzdem
          // den alten Stand. Genau umgekehrt ist es richtig (Jan): „die PWA soll moeglichst
          // sofort und ohne Verzoegerung das Gecachte anzeigen und gleichzeitig ein Update
          // requesten … und wenn es keine Aenderung gibt, soll gar nichts passieren."
          //
          // StaleWhileRevalidate liefert den Cache ohne Wartezeit und frischt ihn im
          // Hintergrund auf. Der Haken: DIESELBE Antwort bekommt auch die Nachpruefung der
          // Seite — sie erfuehre also nie von einer Aenderung. Deshalb traegt der
          // Nachpruef-Aufruf `fresh=1` und wird hier ausgenommen: er geht garantiert ans Netz,
          // und `Sessions.tsx` mischt sein Ergebnis ein (gleiche Referenz bei Gleichstand ->
          // kein Render, kein Scroll-Sprung).
          {
            // Community-Feed: letzter geladener Stand offline (Suche = eigene URLs -> offline Miss)
            // `sessions-grouped` MIT aufnehmen: das ist der Endpunkt, den die Sessions- und die
            // Community-Seite wirklich benutzen. Die Regel traf bisher exakt `/api/community/
            // sessions` — der Feed war also ueberhaupt nicht gecacht und lud jedes Mal neu.
            // `/api/community/stats` ist MIT dabei, obwohl er winzig ist (58 Bytes, 2 ms): es
            // geht dort nicht um Tempo, sondern darum, dass die Zeile „Wir sind schon N
            // Pumpfoiler …" sofort dasteht statt nachzuploppen — und offline ueberhaupt.
            // Die uebrigen Bloecke der Community-Seite sind ALLE billig — nachgemessen am
            // 16.09.2026: leaders 10 ms/4 KB, spots 9 ms/4 KB, latest-photos 8 ms/3 KB,
            // top-liked 9 ms/19 KB, layouts 6 ms/10 KB, social/feed 3 ms/15 KB. Sie stehen hier
            // also nicht wegen des Servers, sondern damit die Seite beim Wiederkommen sofort
            // vollstaendig dasteht statt blockweise nachzuploppen — und offline ueberhaupt.
            urlPattern: ({ url }) =>
              (url.pathname === "/api/community/sessions" ||
               url.pathname === "/api/community/sessions-grouped" ||
               url.pathname === "/api/community/stats" ||
               url.pathname === "/api/community/leaders" ||
               url.pathname === "/api/community/spots" ||
               url.pathname === "/api/community/sports" ||
               url.pathname === "/api/community/foil-bands" ||
               url.pathname === "/api/community/latest-photos" ||
               url.pathname === "/api/community/top-liked" ||
               url.pathname === "/api/layouts/community" ||
               url.pathname === "/api/social/feed" ||
               // Spot-Liste fuer das Auswahlfeld auf der Sessions-Seite (39 KB) — oeffentlich.
               url.pathname === "/api/community/spot-map") && !url.searchParams.has("fresh"),
            handler: "StaleWhileRevalidate",
            options: {
              cacheName: "api-community",
              // Je Block mehrere Filterkombinationen (Zeitraum, Genauigkeit, Sportart, Band).
              expiration: { maxEntries: 60, maxAgeSeconds: 7 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            // Meine Sessions: Liste + Monate + Stats
            urlPattern: ({ url }) =>
              (url.pathname === "/api/sessions" ||
               url.pathname === "/api/sessions/months" ||
               url.pathname === "/api/sessions/stats") && !url.searchParams.has("fresh"),
            handler: "StaleWhileRevalidate",
            options: {
              cacheName: "api-my-sessions",
              expiration: { maxEntries: 12, maxAgeSeconds: 7 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            // Community-REKORDE: der mit Abstand teuerste Aufruf der Community-Seite — gemessen
            // am 16.09.2026 lokal 271 ms und 268 KB, ueber die echte Verbindung 1,25 s (Jan).
            // Fuenf Zeitfenster (heute/10d/30d/365d/alle) mit je zwoelf Kategorien, in EINER
            // Antwort. Deshalb sofort aus dem Cache zeigen und im Hintergrund auffrischen; die
            // Seite holt sich die Wahrheit mit `fresh=1` daneben (s. Home.tsx) — solche Aufrufe
            // nimmt die Regel aus, sonst bekaeme auch die Nachpruefung den alten Stand.
            // Kopfzeile der Sessions-Seite: Umschalter „Meine / <Homespot> / Alle" und der
            // Titel mit dem eigenen Namen. Alle drei Aufrufe sind winzig und schnell (3–5 ms,
            // 0,4–1,2 KB), aber ohne sie erscheint der Homespot-Knopf erst nach einer
            // Netz-Runde — genau das, was Jan am 16.09.2026 gemeldet hat.
            // EIGENER Cache-Name: `api-konto` steht in pwaCache.PERSOENLICHE_CACHES und wird
            // beim Abmelden geleert. Nutzerbezogenes gehoert NIE in einen Cache, der das
            // Abmelden ueberlebt.
            urlPattern: ({ url }) =>
              (url.pathname === "/api/settings" ||
               url.pathname === "/api/auth/me" ||
               url.pathname === "/api/sessions/my-spots" ||
               // Verlaufsseite (/verlauf). Gemessen am 16.09.2026 quer durch den Bestand, je
               // beim ZWEITEN Aufruf (der erste fuellt `AnalysisResult.hr_by_min_json` und ist
               // deshalb nicht aussagekraeftig): `hr-progress` 2,5 ms bei 22 Sessions, 22 ms bei
               // 29, 130 ms bei 538, 345 ms bei 855. Fuer Vielfahrer ist das der teuerste Aufruf
               // der Seite; `history` (12 ms, 25 KB) und `spot-tracks` (5 ms, 36 KB) stehen
               // wegen ihrer Groesse mit drin.
               url.pathname === "/api/sessions/history" ||
               url.pathname === "/api/sessions/hr-progress" ||
               url.pathname === "/api/sessions/spot-tracks") && !url.searchParams.has("fresh"),
            handler: "StaleWhileRevalidate",
            options: {
              cacheName: "api-konto",
              // `spot-tracks` hat je Spot eine eigene URL — deshalb reichlich Plaetze.
              expiration: { maxEntries: 40, maxAgeSeconds: 7 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            urlPattern: ({ url }) =>
              url.pathname === "/api/community/records" && !url.searchParams.has("fresh"),
            handler: "StaleWhileRevalidate",
            options: {
              cacheName: "api-community-records",
              // Je Kombination aus Genauigkeit, Sportart, Foil-Band UND Zeitraum eine eigene
              // URL — seit die Seite nur noch den angezeigten Zeitraum holt, sind es fuenfmal
              // mehr Schluessel, dafuer je ein Fuenftel so gross.
              expiration: { maxEntries: 80, maxAgeSeconds: 7 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            // Session-Detail (+ neighbors + social/Fotos): die letzten ~10 Sessions
            // (proaktiv vorgewärmt) bzw. zuletzt angesehene.
            urlPattern: ({ url }) =>
              /^\/api\/sessions\/\d+(\/.*)?$/.test(url.pathname) ||
              /^\/api\/community\/sessions\/\d+\//.test(url.pathname),
            handler: "NetworkFirst",
            options: {
              // v2 (02.09.): Namenswechsel verwirft die alten Eintraege. Noetig, weil die
              // Antwort seit heute `start_attempts` traegt — eine aus dem Cache bediente
              // Session zeigte sonst weiter „4 Laeufe" statt „4/4" (Jans Befund an #3219).
              // MERKE: bei jedem NEUEN FELD in /api/sessions/<id> hier hochzaehlen.
              cacheName: "api-session-detail-v2",
              networkTimeoutSeconds: 4,
              expiration: { maxEntries: 80, maxAgeSeconds: 30 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            // Bilder/Medien (Thumbnails, Fotos, Avatare)
            urlPattern: ({ url }) => url.pathname.startsWith("/media/"),
            handler: "CacheFirst",
            options: {
              cacheName: "media",
              expiration: { maxEntries: 150, maxAgeSeconds: 30 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
          {
            // Statische App-Bilder (Changelog/Brand/Screenshots) — nicht mehr im Precache,
            // dafür bei Bedarf gecacht (CacheFirst). Hält den SW-Update schlank.
            urlPattern: ({ request, sameOrigin }) => sameOrigin && request.destination === "image",
            handler: "CacheFirst",
            options: {
              cacheName: "static-img",
              expiration: { maxEntries: 120, maxAgeSeconds: 30 * 24 * 3600 },
              cacheableResponse: { statuses: [200] },
            },
          },
        ],
      },
    }),
  ],
  server: {
    port: 8090,
    host: true,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    rollupOptions: {
      output: {
        // Media-Ansicht (docs/MEDIA.md): der Video-Muxer bekommt einen festen Namen, damit ihn `globIgnores` aus dem
        // Precache halten kann — ~0,8 MB, die nur braucht, wer ein Video erzeugt.
        manualChunks: (id) => (id.includes("node_modules/mediabunny/") ? "media-mediabunny" : undefined),
      },
    },
  },
});
