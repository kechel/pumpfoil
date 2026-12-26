// Lesende Kopie (docs/ERSATZ-SERVER.md, „Lesende Kopie (Web und Handy-Apps)", 01.12.2026).
// Wird vom Workbox-SW per importScripts geladen (vite.config.ts), wie push-sw.js.
//
// Ist der Hauptserver nicht erreichbar, holt dieser Service Worker die Lese-Anfragen (`/api/…` GET, `/media/…`) bei
// einer lesenden Kopie `<r>` mit demselben Pfad; schreibende Aufrufe beantwortet er selbst mit 503 `{"nur_lesen": true}`
// (nur die Anmeldung mit Passwort geht an die Kopie). Der Loadbalancer weiss davon nichts.
//
// ZUSAMMENSPIEL MIT WORKBOX: importScripts steht im erzeugten sw.js VOR precacheAndRoute/registerRoute, unser
// fetch-Listener laeuft also als erster. Er ruft respondWith NUR im Kopie-Modus auf und haelt dann mit
// stopImmediatePropagation die Workbox-Listener an (sonst riefe Workbox respondWith ein zweites Mal und startete
// nebenbei seine Strategie, z. B. die Like-Warteschlange). Ausserhalb des Kopie-Modus kehrt er ohne Zutun zurueck —
// Workbox sieht jede Anfrage genau wie vorher.
//
// ZUSTAND in der Cache Storage (`localStorage` fehlt im Service Worker): Liste der Kopien, aktive Kopie, Datenstand,
// erster Fehlschlag. Der Cache-Name gehoert nicht Workbox (cleanupOutdatedCaches raeumt nur den Precache).
//
// KALTSTART: Der Browser beendet einen ruhenden Service Worker nach ~30 s; beim Aufwachen ist der Zustand erst nach
// einem Cache-Zugriff bekannt, respondWith muss aber sofort fallen. Bis dahin fasst der Listener nur Anfragen an, die
// den Hinweis `X-Foil-Kopie: 1` der Seite tragen (die Seite setzt ihn nur, solange sie im Kopie-Modus ist) — alles
// andere bleibt bei Workbox. Bilder in genau diesem Augenblick kommen also aus dem Workbox-Cache oder fehlen kurz.
(function () {
  "use strict";
  var CACHE = "pumpfoil-kopie";
  var SCHLUESSEL = "/__kopie/zustand";
  var ABSTAND_MS = 10 * 1000;          // zwei Fehlschlaege mindestens so weit auseinander
  var VERFALL_MS = 10 * 60 * 1000;     // ein einzelner alter Fehlschlag zaehlt nicht mehr
  var ZURUECK_MS = 60 * 1000;          // Hauptserver jede Minute fragen
  var WARTEN_MS = 5 * 1000;            // /api/health-Wartezeit
  var HAUPT_PROBE = "/api/health?db=1"; // Hauptserver samt Datenbank (503, wenn sie weg ist)
  var SUCHE_MS = 10 * 1000;            // Kopien hoechstens so oft durchprobieren
  var SCHREIBEND = { POST: 1, PUT: 1, PATCH: 1, DELETE: 1 };
  var HINWEIS = "X-Foil-Kopie";

  var zustand = null;                  // { liste: [], aktiv: "" | "https://…", stand: "", ersterFehler: 0 }
  var laden = null;
  var letzteRueckfrage = 0;
  var letzteSuche = 0;
  var suche = null;
  var rueckfrage = null;

  function jetzt() { return Date.now(); }

  function sauber(liste) {
    var aus = [];
    (Array.isArray(liste) ? liste : []).forEach(function (u) {
      if (typeof u === "string" && u.indexOf("https://") === 0 && aus.length < 3) aus.push(u.replace(/\/+$/, ""));
    });
    return aus;
  }

  function zustandLaden() {
    if (!laden) {
      laden = self.caches.open(CACHE)
        .then(function (c) { return c.match(SCHLUESSEL); })
        .then(function (r) { return r ? r.json() : null; })
        .catch(function () { return null; })
        .then(function (z) {
          z = z || {};
          var liste = sauber(z.liste);
          zustand = {
            liste: liste,
            aktiv: typeof z.aktiv === "string" && liste.indexOf(z.aktiv) >= 0 ? z.aktiv : "",
            stand: typeof z.stand === "string" ? z.stand : "",
            ersterFehler: typeof z.ersterFehler === "number" ? z.ersterFehler : 0,
          };
          return zustand;
        });
    }
    return laden;
  }

  function speichern() {
    var text = JSON.stringify(zustand);
    return self.caches.open(CACHE)
      .then(function (c) {
        return c.put(SCHLUESSEL, new Response(text, { headers: { "Content-Type": "application/json" } }));
      })
      .catch(function () { /* ohne Cache Storage: nur im Speicher */ });
  }

  function nachricht() {
    return { typ: "kopie-zustand", kopie: !!(zustand && zustand.aktiv), stand: zustand ? zustand.stand : "",
             liste: zustand ? zustand.liste.length : 0 };
  }

  function melden() {
    var n = nachricht();
    return self.clients.matchAll({ type: "window", includeUncontrolled: true })
      .then(function (alle) { alle.forEach(function (c) { try { c.postMessage(n); } catch (e) { /* weg */ } }); })
      .catch(function () {});
  }

  function holenMitFrist(url) {
    var ac = typeof AbortController !== "undefined" ? new AbortController() : null;
    var uhr = setTimeout(function () { if (ac) ac.abort(); }, WARTEN_MS);
    return fetch(url, { mode: "cors", credentials: "omit", cache: "no-store", signal: ac ? ac.signal : undefined })
      .then(function (r) { clearTimeout(uhr); return r.status === 200; },
            function () { clearTimeout(uhr); return false; });
  }

  // Erste Kopie, die auf /api/health mit 200 antwortet — oder "" (dann fehlt das Netz: nichts umschalten).
  function kopieSuchen() {
    var liste = zustand.liste.slice();
    var i = 0;
    function naechste() {
      if (i >= liste.length) return Promise.resolve("");
      var r = liste[i++];
      return holenMitFrist(r + "/api/health").then(function (ok) { return ok ? r : naechste(); });
    }
    return naechste();
  }

  function hauptDa() { return holenMitFrist(self.location.origin + HAUPT_PROBE); }

  function fehlschlag() {
    var z = zustand, t = jetzt();
    if (!z.liste.length || z.aktiv) return Promise.resolve();
    if (!z.ersterFehler || t - z.ersterFehler > VERFALL_MS || t < z.ersterFehler) {
      z.ersterFehler = t;
      return speichern();
    }
    if (t - z.ersterFehler < ABSTAND_MS) return Promise.resolve();
    if (suche) return suche;
    if (t - letzteSuche < SUCHE_MS) return Promise.resolve();
    letzteSuche = t;
    // Erst den Hauptserver selbst fragen: Holt das Handy die App nach einer Pause aus dem Hintergrund, scheitern die
    // eingefrorenen Anfragen, obwohl er laeuft (Fehlalarm 26.12.2026). Antwortet er, war es das Netz des Geraets.
    suche = hauptDa().then(function (da) {
      if (!da) return kopieSuchen();
      zustand.ersterFehler = 0;
      return speichern().then(function () { return ""; });
    }).then(function (r) {
      suche = null;
      if (!r || zustand.aktiv) return;
      zustand.aktiv = r;
      zustand.ersterFehler = 0;
      zustand.stand = "";
      letzteRueckfrage = jetzt();
      return speichern().then(melden);
    }, function () { suche = null; });
    return suche;
  }

  function erfolg() {
    if (!zustand.ersterFehler) return Promise.resolve();
    zustand.ersterFehler = 0;
    return speichern();
  }

  // Im Kopie-Modus: antwortet der Hauptserver wieder (200 auf /api/health), sofort zurueck.
  function zurueckPruefen(sofort) {
    if (!zustand || !zustand.aktiv) return Promise.resolve();
    if (rueckfrage) return rueckfrage;
    if (!sofort && jetzt() - letzteRueckfrage < ZURUECK_MS) return Promise.resolve();
    letzteRueckfrage = jetzt();
    rueckfrage = hauptDa().then(function (ok) {
      rueckfrage = null;
      if (!ok || !zustand.aktiv) return;
      zustand.aktiv = "";
      zustand.stand = "";
      zustand.ersterFehler = 0;
      return speichern().then(melden);
    }, function () { rueckfrage = null; });
    return rueckfrage;
  }

  function listeSetzen(liste) {
    var neu = sauber(liste);
    var z = zustand;
    // Im Kopie-Modus aendert eine leere Liste nichts: sie kaeme von der Kopie selbst (die kennt keine Kopien).
    if (z.aktiv && !neu.length) return Promise.resolve();
    if (JSON.stringify(neu) === JSON.stringify(z.liste)) return Promise.resolve();
    z.liste = neu;
    if (z.aktiv && neu.indexOf(z.aktiv) < 0) z.aktiv = neu[0] || "";
    if (!neu.length) z.ersterFehler = 0;
    return speichern();
  }

  function gesperrt() {
    return new Response(JSON.stringify({ nur_lesen: true }), {
      status: 503,
      headers: { "Content-Type": "application/json", "X-Nur-Lesen": zustand.stand || "1" },
    });
  }

  function kopieAntwort(event, req) {
    var url = new URL(req.url);
    var pfad = url.pathname + url.search;
    var methode = req.method.toUpperCase();
    var anmelden = methode === "POST" && url.pathname === "/api/auth/login";
    if (SCHREIBEND[methode] && !anmelden) return Promise.resolve(gesperrt());
    var kopf = new Headers(req.headers);
    kopf.delete(HINWEIS);
    var koerper = methode === "GET" || methode === "HEAD" ? Promise.resolve(undefined) : req.clone().arrayBuffer();
    var ziel = zustand.aktiv;
    return koerper.then(function (body) {
      return fetch(ziel + pfad, { method: methode, headers: kopf, body: body, mode: "cors", credentials: "omit",
                                  redirect: "follow" });
    }).then(function (res) {
      var stand = res.headers.get("X-Nur-Lesen");
      if (stand && stand !== "1" && stand !== zustand.stand) {
        zustand.stand = stand;
        event.waitUntil(speichern().then(melden));
      }
      event.waitUntil(zurueckPruefen(false));
      // Neu verpackt: die Seite bekommt eine gewoehnliche Antwort (gleiche Herkunft), samt der freigegebenen Kopfzeilen.
      var h = new Headers(res.headers);
      // Inzwischen zurueck auf dem Hauptserver: ohne Kopfzeile, sonst schaltet die Seite ihre Leiste wieder ein.
      if (!zustand.aktiv) h.delete("X-Nur-Lesen");
      else if (!h.has("X-Nur-Lesen")) h.set("X-Nur-Lesen", zustand.stand || "1");
      var leer = res.status === 204 || res.status === 304 || methode === "HEAD";
      return new Response(leer ? null : res.body, { status: res.status, statusText: res.statusText, headers: h });
    }).catch(function () {
      // Kopie auch weg: vielleicht ist der Hauptserver zurueck — gleich fragen; bis dahin, was Workbox gecacht hat.
      event.waitUntil(zurueckPruefen(true));
      return (methode === "GET" ? self.caches.match(req) : Promise.resolve(undefined))
        .then(function (r) { return r || Response.error(); });
    });
  }

  self.addEventListener("fetch", function (event) {
    var req = event.request;
    if (req.mode === "navigate") return;
    var url;
    try { url = new URL(req.url); } catch (e) { return; }
    if (url.origin !== self.location.origin) return;
    if (url.pathname.indexOf("/api/") !== 0 && url.pathname.indexOf("/media/") !== 0) return;
    if (zustand) {
      if (!zustand.aktiv) return;              // Normalfall: Workbox wie bisher
    } else if (req.headers.get(HINWEIS) !== "1") {
      return;                                  // Kaltstart ohne Hinweis der Seite: Workbox wie bisher
    }
    event.respondWith(zustandLaden().then(function (z) {
      if (z.aktiv) return kopieAntwort(event, req);
      var kopf = new Headers(req.headers);
      kopf.delete(HINWEIS);
      return fetch(new Request(req, { headers: kopf }));
    }));
    event.stopImmediatePropagation();
  });

  self.addEventListener("message", function (event) {
    var d = event.data;
    if (!d || typeof d.typ !== "string" || d.typ.indexOf("kopie-") !== 0) return;
    var quelle = event.source;
    event.waitUntil(zustandLaden().then(function () {
      if (d.typ === "kopie-liste") return listeSetzen(d.liste);
      if (d.typ === "kopie-fehler") return fehlschlag();
      if (d.typ === "kopie-ok") return erfolg();
      if (d.typ === "kopie-pruefen") return zurueckPruefen(false);
    }).then(function () {
      // Fragt eine Seite nach dem Rueckweg, obwohl wir laengst zurueck sind, haengt ihre Leiste: Zustand mitteilen.
      var haengt = d.typ === "kopie-pruefen" && !zustand.aktiv;
      if ((d.typ === "kopie-status" || haengt) && quelle) { try { quelle.postMessage(nachricht()); } catch (e) { /* weg */ } }
    }).catch(function () {}));
  });

  zustandLaden();
})();
