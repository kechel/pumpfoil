# Media: Video-Overlay und Musik aus dem Lauf

Plan und Stand (Jan, 24.11.2026). Idee: wie „Teilen", aber als **Video statt Bild** — ein durchsichtiges Overlay
(Strecke + Zahlen, ohne Karte), das man über das eigene Video legt; dazu Musik, die aus den Daten des Laufs entsteht
(Strudel). Video und Ton sind getrennte Teile.

## Grundsaetze

- **An der bekannten PWA aendert sich nur ein Knopf:** „Media" links vom Abspielen-Knopf in den Session-Details.
  Alles andere lebt in der eigenen Ansicht `/sessions/<id>/media`: oben Metadaten der Session und Zurueck-Knopf,
  darunter Video- und (spaeter) Audio-Konfiguration.
- **Alles im Browser, nichts auf dem Server.** Das Video wird Bild fuer Bild auf einem Canvas gezeichnet (fester Takt
  `t = frame/fps`, schneller als Echtzeit, keine ausgelassenen Bilder) und mit WebCodecs kodiert; Muxer ist
  `mediabunny` (MPL-2.0, fest 1.65.2, nur in der Media-Ansicht geladen). Der Server liefert nur die Daten, die die
  Session-Ansicht ohnehin holt (Session, `/track-times`, `/carves`). 50 gleichzeitige Nutzer = 50 normale
  Session-Abrufe. Server-seitiges Rendern (ffmpeg) bewusst NICHT: ~1 Kern je Clip, sprengt die 60-%-Grenze.
- **Keine neue Rechnung:** Pumps (`seg.pump_idx`), Gleitphasen (`seg.glides`), Sprints (`analysis.sprints.laeufe_fenster`),
  Carves (`/carves`), Tempo/Puls je Punkt — dieselben Werte wie in der Session-Ansicht.
- **Cliplaenge gedeckelt** (3 min Video), damit kein Handy minutenlang rechnet; ganze Sessions mit hoeherem Tempo.

## Teil A — Video-Overlay

| Bereich | Inhalt |
|---|---|
| Ausschnitt | Lauf / alle Laeufe; Tempo 1×/2×/4×/8×/16×/32×; frei waehlbarer Teil (von/bis, Knopf „auf 180 s kuerzen“, nicht mit weiteren Fahrern; 27.11.2026 nach Feedback); Vor- und Nachlauf |
| Format | 9:16, 4:5, 1:1, 16:9; 720p/1080p; 30/60 fps |
| Spur | Farbe wie die Karte: Tempo / Puls / Pumpfrequenz / weiss; Ebenen darueber, mit der Zeit animiert (Jan 24.11.): Gleitphasen (cyan Band), Carves (feine Boegen in Kurvenlage-Farbe), Sprints (weisses Band + Magenta-Punkte), Pumps (Punkte). Groesse S = 57 % der kurzen Seite, M = 78 %, L = bildfuellend mit Rand 6 % (~1 cm auf dem Handy, Jan 24.11.) |
| Elemente | Strecke (baut sich auf), Tempo, Pumps, Pumpfrequenz, Puls, G-Kraft (12.12.2026: Last inkl. Schwerkraft je Moment wie die Abspiel-Anzeige — Ski/Snowboard aus `/carves` `last`, sonst sqrt(1 + Quer-g²) aus dem GPS; zwischen den Punkten interpoliert, Vorgabe aus), Strecke, Laufzeit, Gleiten, Sprints, Carves, pumpfoil.org |
| Platz | je Element einer von neun Ankern (3×3) und eine Groesse; gleiche Anker stapeln sich |
| Stil | Schatten (Lesbarkeit auf hellem Hintergrund: Himmel, Wasser) |
| Hintergrund/Ausgabe | WebM VP9 mit Alpha (echt durchsichtig, nur wo der Browser es kodieren kann), MP4 auf Schwarz (Mischmodus „Screen"), MP4 auf Gruen (Chroma-Key) |

Sprints: im Fenster laeuft die Uhr mit und ein Balken fuellt sich, danach bleibt das Ergebnis als Schild stehen.
Carves: Richtung L/R, Grad zaehlen mit, danach Zaehler.

## Teil B — Musik (Strudel)

- `@strudel/web` als npm-Abhaengigkeit, feste Version, eigener Chunk, von unserem Server ausgeliefert. Lizenz AGPL-3.0
  wie unser Repo — keine neue Pflicht. Samples: zuerst nur Synths; spaeter nur Samples mit geklaerter Lizenz, selbst
  gehostet (keine Abrufe fremder CDNs, CSP).
- **Tempo einfach:** fest je Stil (Jan, 24.11.). Pumps rasten auf das naechste 1/16 ein.
- **Zuordnung (Matrix im Mischpult, je Zeile Ziel + Staerke):** Pump → Bass/Kick/Akkord · Tempo → Filter/Lautstaerke/
  Dichte · Gleiten → Flaeche/Pause · Sprint-Fenster → Drop/Lead · Carve → Stereo-Schwenk nach L/R, Effekt nach g,
  Glide nach Grad, Akzent bei 360° · Puls → Hats.
- **Stile:** Techno, Klavier, Gitarre, 8-Bit, Drum & Bass, Ambient, Herzschlag. Tonart fest aus der Session-ID.
- **Live mixen:** Vorschau in Schleife ueber den Lauf, Spuren mit Regler/Stumm/Solo, Springen (z. B. zum Sprint).
- **Link zu strudel.cc** (Jan, 24.11.): erzeugter Code als `https://strudel.cc/#<base64>`. Oben die groben
  Einstellungen kommentiert (Stil, Tonart, Tempo, Staerken), darunter ein Absatz mit der Datenbasis aus dem Lauf
  (Pump-Zeiten, Tempo-Kurve, Gleit-, Sprint-, Carve-Fenster). Der Teil hinter `#` geht beim Laden nicht an deren
  Server — die Daten verlassen den Browser erst, wenn jemand dort selbst teilt.
- Export: Ton im Video (Opus/WebM, AAC/MP4) und einzeln als WAV. Offline-Rendern, falls superdough es hergibt (offen),
  sonst Echtzeit-Mitschnitt.

## Teil C — Kunst (dritter Reiter, gebaut 29.11.2026)

Idee Jan 28.11. (docs/TODO.md, Inbox): die Fahrer sind Pinsel, die Spur malt auf eine Leinwand, die stehen bleibt.
Code: `web/src/lib/media/kunst.ts` (`KunstMaler`), Einstellungen `web/src/components/MediaKunst.tsx`, geraeteweit in
localStorage `pumpfoil_media_kunst`. Lauf, Tempo, Ausschnitt, Format und weitere Fahrer kommen aus der Video-Karte
(gleicher Clip, gleiche Zeitleiste); Musik aus Reiter 2 laeuft mit und kommt mit ins Video.

- **Deterministisch:** feste Schritte (1/60 Video-Sekunde), eigener Zufall aus `seed` („Neuer Zufall"). Vorschau
  (halbe Aufloesung), Video und Endbild rechnen dasselbe Bild; alle Masse relativ zu min(W,H)/1080. Rueckwaerts im
  Regler = von vorn malen. Kein `shadowBlur` und kein `ctx.filter`: in Software-Canvas kostete Neon damit 15 s je
  Bild, mit gestaffelten Strichen 15 ms (gemessen headless, 44-s-Lauf).
- **Pinsel aus den Daten:** Farbe aus Tempo/Puls/Pumpfrequenz (Skalen aus `trackColors`) oder je Fahrer; Breite aus
  dem Tempo; jeder Pump (`clip.pumpPos`) ein Klecks; Carves spritzen zur Kurvenaussenseite (Menge nach g); Puls laesst
  die Breite pulsieren.
- **Farbe:** Deckkraft, Waessrig (Ausbluten in vier Stufen), Tropfen getrennt einstellbar: feine Laeufer gleichmaessig an der ganzen Spur (duenner, kuerzer) und dicke an den Pump-Klecksen (Jan 29.11.), Laeuft schnell (Zaehigkeit), Trocken nach
  (s), Verblasst, Laufrichtung unten/oben/links/rechts/aus.
- **Stile** setzen Startwerte: Aquarell (multipliziert, wird dunkler), Oel (Relief), Neon (addiert, auf Schwarz),
  Tusche (schwarz-weiss), Punkte, Spray. **Grund:** Papier, Leinwand (Textur-Kachel), Weiss, Schwarz. **Form:** normal,
  gespiegelt, Kaleidoskop 4/6 (beim Zusammensetzen, die Simulation bleibt gleich).
- **Ausgabe:** Video vom Entstehen (gleicher Export, immer deckend), Endbild als PNG in Bildschirm- oder
  Druckaufloesung (bis 4x, gedeckelt auf 16 Mio. Pixel wegen iOS Safari; 9:16/1080p -> 2916x5184).
- **Nachtraege 29.11. (Jan):** Laufrichtung zusaetzlich „nach aussen" (Kurvenaussenseite aus geglaetteter Kruemmung,
  auf Geraden nach unten), „mit dem Wind" (`/sessions/{id}/wind`, Open-Meteo-Mittel der Session, „woher"+180°; bei
  verborgenem Ort keiner) und „mit den Wellen" (`richtung_grad` aus `/welle-ozean`, nur Surffoil mit erkannten Wellen);
  jeder Tropfen behaelt seine Richtung. Tropfen-Dicke je Spur/Pumps. Verblassen getrennt fuer Spur und Tropfen (eigene
  Ebene). Eigene Farben je Fahrer (auch allein), zusaetzlich nach Tempo/Puls/Pumpfrequenz/Strecke veraenderbar: zur
  zweiten Farbe (gamma-gemischt) oder als Farbspektrum (Farbton bis n°); Skala 5.–95. Perzentil. Grund „Transparent":
  PNG mit Alpha, Video als durchsichtiges WebM. **Vorlagen** speichern/teilen/laden wie die Musik-Mixe: Tabelle
  `kunst_vorlagen`, `server/app/api/kunstvorlagen.py` (prueft jedes Feld), `web/src/components/MediaKunstVorlagen.tsx`;
  Laden/Export zaehlen nur bei fremden Vorlagen.
  Schwerkraft (bei allen Richtungen ausser unten/aus): je langsamer ein Tropfen, desto mehr dreht er nach unten und
  bremst weniger — Laeufer nach aussen/mit dem Wind knicken im Bogen ab; ein Teil der Carve-Spritzer fliegt als kleiner
  Laeufer nach aussen weiter. „Tropfen verblassen" wahlweise zum Ende hin (je Laeufer mit Abstand/Zeit vom Ursprung,
  gerade Strichenden, sonst deckten die ueberlappenden runden Enden nach) oder als Alterung der ganzen Tropfen-Ebene.
  „Ganze Spur verlaeuft (Flaeche)" (`flaeche`): die Spur wird in Stuecke von ~Pinselbreite geteilt, jedes wandert als
  Kante wie ein Tropfen (Richtung inkl. nach aussen, Schwerkraft, Tropfen-Verblassen) und faerbt die ueberstrichene
  Flaeche als Vorhang auf der Tropfen-Ebene; eigenes Tempo je Stueck gibt die unruhige Vorderkante, getrocknet bleibt
  ein dunklerer Rand. Gezeichnet alle 6 Schritte, max. 1200 Stuecke; kostet ~+30–90 ms je volles Bild.
  „Verschmieren (flaechig)" (`schmieren`, Jan: „Verschmieren, nicht nur Drops, flaechendeckend"): jeder Strich geht
  zusaetzlich auf eine nasse Ebene in kleiner Aufloesung (~360 px kurze Seite). Alle 8 Schritte wandert sie in
  Laufrichtung (nach aussen = strahlenfoermig um die Spurmitte; Schwerkraft zieht nach unten), trocknet mit
  tau = trocknen/4 und legt die ueberstrichene Flaeche in Teilschritten <= 1,2 px auf die Spur-Ebene. Weite bei voller
  Staerke ~die kurze Bildseite (mal Fluss). Fallen: (1) Zwischen- und Hauptkopie muessen sich zu `halt` addieren, sonst
  waechst blasse Farbe statt zu trocknen; (2) Alpha < 28 wird hart abgeschnitten, sonst werden die Reste in 8 Bit grau
  bis schwarz; (3) gearbeitet wird nur im Rahmen der nassen Farbe (1080p, 44 s: +0,3 s statt +4,2 s).
- **Offen (nicht gebaut):** Andruck je Pump (Server muesste die Staerke aus dem Roh-Accel liefern), Musik steuert den
  Pinsel, Wind/Wellen, alle Laeufe einer Saison zu einem Bild, Pixel/8-bit, blasse Karte als Grund, Einreichung
  fuers GPS-Kunst-Event.

## Reihenfolge und Stand

1. **Media-MVP** — Knopf, Ansicht, Elemente inkl. Sprints/Carves, Anker, Formate, Export. *Gebaut 24.11.2026, live
   (Web).* Code: `web/src/pages/SessionMedia.tsx`, `web/src/lib/media/{clip,zeichnen,export}.ts`. Einstellungen bisher
   nur im Browser (localStorage `pumpfoil_media_cfg`, ganzes JSON, ohne Laufwahl). Standard-Ausgabe WebM durchsichtig
   (Jan 24.11.: die meisten schneiden am Rechner), ohne VP9-Encoder automatisch MP4 auf Schwarz. Gemessen in Chromium (headless, VM): 50-s-Lauf 720p/30 fps als MP4 in 3,5 s, als
   durchsichtiges WebM in 4,2 s. **Alpha:** mediabunny legt den Alphakanal als eigenen VP9-Strom ab (`alpha_mode=1`,
   Alpha 0..255 geprueft) — ein VP9-Encoder genuegt, `isConfigSupported({alpha:"keep"})` sagt dort faelschlich nein.
   Der Muxer liegt als `assets/media-*.js` ausserhalb des Precache (+35 KiB statt +790 KiB).
2. Freie Anordnung (Ziehen in der Vorschau), Sync-Versatz, PNG-Folge als ZIP. Einstellungen bleiben im localStorage —
   kein Profil (Jan 24.11.2026: „local storage ist doch prima").
3. **Musik** — *gebaut 24.11.2026.* Reiter Video | Musik in der rechten Spalte, Export darunter gilt fuer beides
   (Jan). Stile Techno, Klavier, Gitarre, 8-Bit, Ambient; Regler je Datenquelle (Pump, Tempo, Gleiten, Sprint, Carve,
   Puls) und je Spur (Bass, Schlagzeug, Melodie, Flaeche); Live-Vorschau mit dem Video, Aenderungen sofort hoerbar;
   Code ansehen + Link zu strudel.cc; Export: Ton im Video (WebM Opus / MP4 AAC) + WAV. Code:
   `web/src/lib/media/{musik,strudel}.ts`.
   - **CSP:** Strudel wertet den Musik-Code zur Laufzeit als JavaScript aus (`unsafe-eval`) — die App-CSP erlaubt das
     NICHT und bleibt so. Strudel laeuft deshalb auf eigener Seite `web/public/strudel-host.html` (+ `.js`) mit
     eigener CSP (`_csp_strudel` in `server/app/main.py`, inkl. `unsafe-eval`, nur fuer diese Seite) als iframe mit
     `sandbox="allow-scripts"` (undurchsichtige Herkunft: kein Zugriff auf App, Cookies, Login), gesteuert per
     postMessage. Dafuer App-CSP `frame-src 'self'`, die `.mjs`-Datei mit `Access-Control-Allow-Origin: *`, Wirt nicht
     im Precache und in der SW-navigateFallbackDenylist. Erster Live-Versuch scheiterte genau daran (Jan 24.11.).
   - Strudel `@strudel/web` 1.3.0 (fest) als fertiges Buendel per `?url` (eigene .mjs-Datei, nicht im Precache).
     Live-Vorschau: ein dauerhafter Wirt. Export-Ton: je Export ein FRISCHER Wirt, `renderPatternAudio` offline —
     Strudel schliesst dabei den Audiokontext und poolt Audio-Knoten ohne Kontext-Trennung (gemessen: zweites Rendern
     in derselben Instanz -> „different audio context"). Den erzwungenen WAV-Download faengt der Wirt ab.
   - Gesamttest 24.11. (headless Chromium, Session-Daten nur gelesen): 51-s-Lauf, Techno, 720p -> WebM VP9 mit Alpha
     + Opus 48 kHz stereo in 40 s, WAV separat.
   - **Safari** (Jan 24.11., mit WebKit nachgestellt): Ton im abgeschotteten iframe erst nach einem Klick IN diesem
     iframe; `resume()` bleibt sonst ewig offen („Loading" ohne Ende). Startet man Strudel trotzdem, haengt seine Uhr
     an der stehenden `currentTime` und blockiert die Seite. Jetzt: Wirt meldet `zustand`, startet nur bei
     „running"; sonst legt die Seite den Wirt kurz sichtbar ueber den Abspielen-Knopf, darin ein Knopf „Musik
     einschalten" -> Klick entsperrt fuer die Sitzung, danach live. Bleibt es gesperrt: Rueckfall auf offline
     gerenderten Ton, den die Seite selbst abspielt (ihr AudioContext wird synchron im Klick entsperrt) — geht,
     dauert aber (Jans Safari: Musik kam „nach langem warten"). Headless-WebKit stuerzt beim AudioContext der Seite
     ab (kein Audiogeraet) — den Knopf-Weg muss ein echtes Safari pruefen.
   - Nur eingebaute Klaenge (Synths, Rauschen, `sbd`), keine Samples — strudel.cc klingt gleich, keine fremden Abrufe.
   - Stille Spuren per `.mask()` statt Lautstaerke 0 (halbiert die Renderzeit); Gesamtpegel je Stil (`PEGEL`),
     gemessen auf aehnliche Spitze 0,6-0,8.
   - **Pump-Zeiten nur sekundengenau:** `pump_idx` ist der GPS-Punkt (1 Hz), zwei Pumps einer Sekunde haben denselben
     Index. Sie werden gleichmaessig ueber ihre Sekunde verteilt (Musik + Zaehler). Exakte Zeiten gaebe es nur aus den
     Rohdaten auf dem Server (offen).
   - **Pump = Bassdrum** (Jan 24.11.: der Beat kam auch in einem Lauf mit kaum erkannten Pumps): jeder Pump schlaegt
     die Kick, das gleichmaessige Raster ist nur noch Regler „Grundbeat" (Standard 0,3). Pump-Zeitpunkt: pg-1 legt den
     Pump auf den ersten GPS-Punkt AB seiner Zeit -> Verteilung ueber die Sekunde DAVOR (bis 24.11. abends danach,
     also ~1 s zu spaet).
   - **Effekte** (einzeln schaltbar): Sprint doppeltes Tempo, Anlauf-Rauschen vor dem Sprint, Carve-Melodie (je 45°
     eine Stufe hoeher), Carve-Rauschen, Einschlag beim Hoechsttempo, Glocke alle 50 m, Trommelwirbel bei
     Pumpfrequenz > 1,25 x Median („Kampf"), Wirbel vor dem Start, fallender Ton am Laufende.
   - **Datenschutz:** Vorschau und Export laufen nur im Browser (Strudel kommt von pumpfoil.org, keine Anfrage an
     strudel.cc). Nur „In Strudel oeffnen" gibt den Code weiter (hinter `#`): abgeleitete Werte, keine GPS-Position,
     kein Name, seit 24.11. auch keine Session-Nummer. Hinweis steht in der Ansicht.
   - **Echte Instrumente** (Jan 24.11.): Strudels Standard-Klaenge mischen Quellen mit unklarer Lizenz
     (tidal-drum-machines, Dirt-Samples, mehrere Soundfonts in `gm_*`, z. B. SBAWE32/JCLive) — nicht uebernommen.
     Stattdessen `scripts/media-klaenge.py`: rendert mit fluidsynth aus FluidR3_GM (MIT, Debian
     `fluid-soundfont-gm`) 16 Instrumente (Toene im Kleinterz-Abstand) + 9 Schlagzeugteile als MP3 nach
     `web/public/klaenge/` (+ `strudel.json`, `LICENSE.txt`), Spitze je Datei auf -5 dBFS. ~18 MB, NICHT im Repo
     (Jan: „repo schlank halten", `.gitignore`), laeuft im `prebuild` und erzeugt nur Fehlendes; ohne fluidsynth
     (CI) nur ein Hinweis. Server: `/klaenge/*` mit CORS + 30 Tage Cache, Strudel-Seite `connect-src` eigene
     Herkunft. Je Spur waehlbar (Bass, Melodie, Flaeche, Schlagzeug synth/akustisch), Stil gibt die Vorgabe
     (Klavier: Klavier + Streicher, Gitarre: Konzertgitarre + E-Bass + akustisch, Ambient: E-Piano + warme Flaeche).
     Im Code: `samples('<origin>/klaenge/strudel.json', '<origin>/klaenge/')` — Basis ausdruecklich, Strudel setzt
     sie sonst ohne Schraegstrich zusammen. Die Media-Ansicht bietet die Auswahl nur, wenn `strudel.json` da ist.
   - Vorschau in Dauerschleife, Musik setzt am Anfang neu auf (Jan 24.11.).
   - **Mixe speichern/teilen/laden** (Jan 24.11.: „unter einer freien bezeichnung … shareable in der community … auf
     knopfdruck laden"): Tabelle `musik_mixe` (Modell `MusikMix`), API `server/app/api/mixe.py` (`/api/media/mixe`:
     eigene, `/community` sortiert nach „von anderen geladen", speichern, aendern, teilen, `geladen`-Zaehler,
     loeschen; max. 50 je Nutzer, 24 Stimmen je Mix). Ein Mix = Vorlage + Stimmen + Effekte, KEINE Laufdaten.
     `pruefe_cfg` laesst nur bekannte Felder/Werte durch und befreit Namen von Zeilenumbruechen — aus einem geteilten
     Mix wird bei anderen Strudel-Code (Tests `tests/test_mixe.py`, auch gegen Code-Einschleusung). Der Generator
     saeubert Namen zusaetzlich. UI: `web/src/components/MediaMixe.tsx` oben im Musik-Reiter.
     **Export-Zaehler** (Jan 24.11.: „wie oft wirklich ein video … exportiert wurde als indikator"): Spalte
     `exportiert`; die Seite merkt sich `basisMix` beim Laden (Vorlage wechseln setzt ihn zurueck) und meldet nach
     einem fertigen Export MIT Musik `POST /{id}/exportiert`. Zaehlt nur fremde Mixe, reiner Zaehler ohne Protokoll
     (kein Analytics). Community-Liste sortiert nach exportiert, dann geladen. Moderation wie bei den Uhr-Layouts:
     kein Melden (Jan 24.11.).
   - **Stimmen statt fester Stile** (Jan 24.11.: „melody ohne flying sprints … mehr freiheiten welche daten was sind,
     auch mehrmals das gleiche"): je Stimme Instrument (Synths, pf-Samples, Schlagzeug elektronisch/akustisch),
     Muster (Ton je Ereignis, Akkord anschlagen, Melodie, Arpeggio, Akkord halten, Bass-Linie, Beat), „spielt wenn"
     (im Lauf, bei jedem Pump, Gleiten, Sprint, Carve, alle 50 m, immer), Tonhoehe aus (feste Akkordfolge, Tempo,
     Pumpfrequenz, Puls, Carve-Grad, Beschleunigung, Verlauf des Laufs — verschiebt um bis zu eine Oktave),
     Lautstaerke/Klangfarbe/Dichte (1/2/4 Noten je Schlag) aus Daten, links/rechts nach Carve, Oktave, Pegel,
     Stumm/Solo/Duplizieren/Loeschen/+Stimme. Melodie = Motiv fest je Session+Stimme (kleine Schritte), Daten
     verschieben es. Die fuenf Stile sind Vorlagen (`vorlage()` in musik.ts). localStorage-Schluessel
     `pumpfoil_media_musik2` (neues Format). UI: `web/src/components/MediaStimmen.tsx`. Getestet: alle Vorlagen +
     Stress mit 49 Stimmen (jedes Muster x jede Zeitquelle) werten aus und rendern.
   - Renderzeit auf der VM (headless, ohne GPU) fuer 50 s Ton: Techno ~30 s, andere 8-11 s.
   - **Klang und Aufbau** (28.11.2026, Jan: „mehr zum rumspielen/experimentieren"; Anregung aus zwei Live-Coding-
     Bildschirmfotos, nichts uebernommen): je Stimme aufklappbar „Klang" — Hall, Echo (punktierte Achtel), Filter-
     Sweep (Sinus), Resonanz, Filter-Huellkurve, Auto-Pan, Verzerrung, Bitcrusher, Phaser, Zufall (Oktav-/Quintsprung
     und Ratschen, Strudel-Zufall je Takt fest -> gleicher Lauf klingt gleich), zweite Schicht (zweites Instrument per
     `stack` + `velocity`), Zerhacken (`chop`, nur pf_*). Neue Muster: euklidisch (3/8 … 7/16), Hi-Hat offen/zu (`cut`),
     Klatschen auf 2 und 4. Global: Tonart, Tonleiter (Strudel-Namen mit „:" statt Leerzeichen, z. B.
     `minor:pentatonic`), BPM 60–180, Akkordfolge (standard = bisher, pop, melancholisch, jazz, reggae, drone),
     **Intensitaet** aus Tempo/Pumpfrequenz/Puls/Verlauf: je Stimme „setzt ein ab 25/50/75 %" (Masken D.int25/50/75) —
     der Track baut sich mit dem Lauf auf. Neue Vorlage „Live-Coding" (124 BPM, Moll-Pentatonik). 12 weitere
     FluidR3-Instrumente (Vibraphon, Glocken, Cello, Harfe, Blaesersatz, Synth-Blaeser, Saxophon, Panfloete, Saw-Lead,
     Sitar, Kalimba, Steeldrum; ~31 MB gesamt, laden erst bei Nutzung). **Abwaertskompatibel:** alle neuen Felder
     optional; die fuenf alten Vorlagen erzeugen Zeichen fuer Zeichen denselben Code (Kommentare ausgenommen, geprueft
     gegen den alten Generator). Server `pruefe_cfg` laesst nur bekannte Werte durch (`tests/test_mixe.py`).
     Geprueft im Headless-Chromium mit Strudel 1.3.0: alle Vorlagen + Stress (jedes Muster x alle Regler x jede
     Akkordfolge) werten fehlerfrei aus, Rendern 20 s „Live-Coding" in 4,5 s, Spitze 0,66. Texte: en/de/de-AT/gsw/da/
     sv/hu/hr wie der Rest der Media-Ansicht.
4. Weitere Stile, Code-Editor in der Ansicht.
6. **Mehrere Fahrer** (Jan 25.11.2026) — *gebaut 25.11.2026, live (Web).* Knopf „+ Fahrer" in der Video-Kachel, bis zu 3
   weitere. Popup mit Quellen: gleichzeitig an meinem Spot, gleicher Spot + Tag, Event (Top 10 einer Bestenliste mit dem
   gewerteten Lauf), Freunde (90 Tage, Spot zuerst), Vergleichsliste, eigene Sessions. Server nur fuer die Suche:
   `GET /api/sessions/{id}/mitfahrer?quelle=gleichzeitig|tag|freunde|eigene` (`server/app/api/mitfahrer.py`), Event
   und Vergleichsliste aus vorhandenen Endpunkten; gezeichnet wird mit den normalen Session-Abrufen.
   - **Modi** (`web/src/lib/media/mehrfach.ts`): *Echtzeit* = gemeinsame Uhr (`started_at` + Session-ms), Laeufe der
     anderen, die einen eigenen Lauf beruehren, verlaengern die Zeitleiste; *Gleicher Start* = alle Laeufe ab t=0 am
     eigenen Startpunkt (Hauptfahrer braucht einen einzelnen Lauf), wahlweise auf dieselbe Anfangsrichtung gedreht;
     *Sprint-Start* = beste Fenster einer Sprint-Kennzahl gleichzeitig, 5 s Vorlauf, 3 s Nachlauf, Rang im Ziel. Die
     Zeitleiste ersetzt die `spans` des Hauptclips — Vorschau, Export und Musik laufen unveraendert darueber.
   - **Gemerkt (Jan 25.11.):** je Session auf dem Geraet (`localStorage` `pumpfoil_media_sitzung`, die letzten 30):
     Lauf, Reiter, weitere Fahrer samt Lauf/Feldern, Modus, Sprint-Kennzahl, Drehen — ueberlebt Reload und
     PWA-Update. `?lauf=` aus der Session geht vor. Darstellung und Musik gelten wie bisher fuer alle Sessions.
     Das Popup schlaegt Quelle, Event und Kategorie der letzten Wahl vor (geraeteweit, `pumpfoil_media_wahl`); bei
     „Event" geht das zeitgleiche Event der eigenen Session vor (Sportart, global zuerst), Kategorie: zuletzt gewaehlt
     \> eine mit der eigenen Session > eigene Sportart.
   - **Aus dem Vergleich (Jan 25.11.):** Knopf „Media" in `/vergleich`, sobald eine eigene Session drin ist: sie wird
     Hauptfahrer, bis zu drei weitere Eintraege fahren mit (`?mit=<id>:<lauf|s>,…`, Modus „gleicher Start"). `mit=`
     wird nach dem Einlesen aus der URL entfernt, danach gilt der gemerkte Stand.
   - **Lage:** Echtzeit in einer Projektion; liegen Fahrer > 5 km auseinander (anderer Spot, „Ort verbergen" = Point
     Nemo), wird ihr Start auf den eigenen gelegt (Hinweis in der Ansicht).
   - **Unterscheidbar:** feste Fahrerfarben (weiss, pink, gelb, violett — ausserhalb der Tempo-Skala bzw. deutlich
     andere Helligkeit), Spur mit Rand in Fahrerfarbe + dunkler Fuge, innen Tempo (oder ganz Fahrerfarbe), Startring
     und Kopf in Fahrerfarbe mit Nummer, Kasten je Fahrer (Element „Fahrer-Kaesten") mit Rahmen in Fahrerfarbe und
     waehlbaren Feldern (Tempo, Strecke, Zeit, Pumps, Puls) je Fahrer. Eine Tempo-Skala fuer alle.
   - **Datenschutz (Jan 25.11.):** KEINE Namen im Video, nur in der Legende unter der Vorschau. „Uhrzeit verbergen"
     sperrt Echtzeit — auch unter Freunden, denn der Schalter verbirgt die Uhrzeit vor allen anderen; fremde
     zeitverborgene Sessions fehlen bei „gleichzeitig" ganz und tragen kein `ueberlappt`. „Ort verbergen" faellt aus
     dem Spot-Filter (`_spot_cond`). Tests: `server/tests/test_mitfahrer.py`.
   - Nicht gespeichert (gilt nur fuer die offene Ansicht). Gleitphasen, Carves, Sprints, Pump-Punkte nur fuer den
     Hauptfahrer; Musik ebenso.
7. **Event-Video** (Jan 26.11.2026) — *gebaut 26.11.2026, live (Web).* Knopf „Media" auf der Event-Seite neben der
   Kategorie-Auswahl, nur fuer Admins und Team-Leitung/Moderatoren. Er oeffnet die normale Media-Ansicht mit Platz 1 der
   angezeigten Kategorie (samt Wertungsklasse) als Hauptfahrer und Platz 2/3 als weitere Fahrer:
   `/sessions/<p1>/media?lauf=<r>&mit=<sid>:<r>,…&modus=sprint|start&sprint=<kennzahl>&event=<slug>:<id>:<kategorie>[:<klasse>]`.
   Sprint-Kategorien starten im Modus Sprint-Start mit ihrer Kennzahl, andere im gleichen Start. Nur Kategorien aus
   einem Lauf (`run_idx`), Session-Summen haben keine Spur. **Eigene Darstellung fuer Event-Videos** (Jan 26.11.: „als
   default-template bei events"): Vorlage `CFG_EVENT` (9:16, Event-Kopf oben Mitte, Spur mittig mit Sprint-Ebene und
   blasser Reststrecke, Fahrer-Kaesten unten rechts ueber pumpfoil.org, Laufzeit unten links, keine Einzelwerte),
   gemerkt unter `pumpfoil_media_cfg_event` — die normalen Session-Einstellungen bleiben unberuehrt. Musik wie gemerkt.
   - **Namen IM Video** — bewusste Ausnahme von Schritt 6: die Bestenliste ist veroeffentlicht, und das Video machen
     Betreiber bzw. Event-Leitung. Kachel „Event-Video" mit drei Schaltern (geraeteweit, `pumpfoil_media_event`):
     Namen in den Fahrer-Kaesten, im Ziel Event-Platz (Medaillenfarbe) + Wert der Bestenliste statt der im Video
     gerechneten Zahl (die kann um eine Zehntel abweichen), Endtafel 4 s am Schluss (`ENDTAFEL_S`, verlaengert das
     Video; Musik endet davor).
   - Element „Event-Kopf" (`el.event`, Anker wie alle Datenfelder, Standard oben Mitte): Event-Titel, Cyan-Schild mit
     der Kategorie, Tage des Events; schrumpft auf Bildbreite. Endtafel im Stil von
     `brand/events/flying-sprint-2026-11/ergebnis.html`: Titel, Schild + „Endstand"/„Vorlaeufig" (nach `status`),
     Zeilen mit Platz, Name, Wert. Waehrend sie einblendet, verschwinden die Fahrer-Kaesten.
   - Code: `EventOverlay` + `eventKopf`/`endTafel` in `zeichnen.ts`, Laden/Schalter in `SessionMedia.tsx`, Knopf in
     `TeamEventSeite.tsx`. Endtafel mit Team-Wappen (Logo oder Initialen auf Teamfarbe, `wappenVon`) und Flagge wie im
     Teilen-Bild, vorab als Blob geladen (`bildLaden`); Platz buendig, sobald eine Zeile sie hat; lange Namen erst kleiner.
   - Laufzeit im Sprint-Start = Stoppuhr ab Sprintbeginn (0.0 im Vorlauf). Die Platzierung im Kasten am Sprint-Ende
     bleibt als Aufloesung (Jan 26.11.: „gutes reveal").
   - Fliegende Minute: Kaesten zeigen Strecke statt Zeit; fliegende 100/200/300 m bis zum Ziel die aktuelle Strecke
     (Zeit ist bis dahin fuer alle gleich), im Ziel die Endzeit ohne Strecke (Jan 26.11.). Im Vorlauf vor dem Sprintbeginn nur die Namen.
     Mit Namen keine Nummern mehr, weder im Kasten noch am Kopf der Spur — die Farbe ordnet zu. **Live-Reihenfolge** im Sprint-Start (Jan 26.11.): die Kaesten
     ordnen sich laufend nach der Strecke seit Sprintbeginn (wer im Ziel ist, davor), gleitend (Mittel der Reihenfolge
     ueber ~0,4 s Video, reine Funktion der Zeit). Die Live-Strecke ist je Fahrer auf die GEWERTETE geeicht
     (`sprintStrecke`): die GPS-Spur mass im Fenster bis 12 m mehr als die Auswertung, sonst laege live einer vorn,
     der in der Wertung hinten landet.

5. Native Apps: vorerst auf die Web-Ansicht verweisen.

Offen: welche Schnitt-Apps WebM mit Alpha wirklich lesen (CapCut mobil? iMovie nein) — Standard-Ausgabe danach waehlen.
Uebersetzungen: neue Texte zuerst de/en/de-AT/gsw, die uebrigen Sprachen vor der Freigabe.

**@strudel/web auf 1.3.0 festgenagelt (18.12.2026).** 1.4.0 liefert im Wirt-iframe einen Audiokontext, der direkt nach
`initStrudel` schon `closed` ist: Live-Vorschau stumm (Seite zeigt „Turn on music"), Rendern bricht mit „Cannot close a
closed AudioContext" ab (nachgestellt im Headless-Chromium). Vor einem Update auf ≥1.4 erst Wirt `spiele` + `rendere`
im Browser prüfen.
