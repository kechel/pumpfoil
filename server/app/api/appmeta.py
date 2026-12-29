"""App-Meta: neueste Store-Version der Phone-Apps (fuer den In-App-Update-Hinweis).

WICHTIG (Jan): der Server kennt die Store-Version NICHT automatisch. Nach jedem
Store-Release, der durch den Review ist, die Werte hier von Hand aktualisieren.
Solange `latest` leer ist, zeigt die App KEINEN Hinweis (kein Fehlalarm auf eine
noch nicht verfuegbare Version).

- latest:        neueste im Store verfuegbare Version (z. B. "1.1.8"); leer = kein Hinweis
- min_supported: erzwingt ein Update (App zeigt Hard-Gate), leer = kein Zwang
- store_url:     Ziel des "Aktualisieren"-Buttons
"""
import json
import os
import re

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db

router = APIRouter(prefix="/api/app", tags=["app"])


@router.get("/news")
def news_banner(db: Session = Depends(get_db)) -> dict:
    """Öffentlicher News-Banner-Inhalt für die PWA (kein Auth nötig). Die PWA vergleicht
    `version` mit ihrem localStorage-Wert und zeigt/versteckt den Banner. Inhalt wird im
    Admin gepflegt — kein PWA-Rebuild nötig."""
    row = db.query(models.NewsBanner).first()
    if row is None:
        return {"version": 0, "enabled": False, "texts": {}}
    return {
        "version": int(row.version or 0),
        "enabled": bool(row.enabled),
        "texts": json.loads(row.text_json) if row.text_json else {},
    }

# ---- MANUELL PFLEGEN nach jedem Store-Release (siehe Modul-Docstring) ----
#
# WICHTIG — die Schluessel sind die Plattform-Strings, mit denen die Clients anfragen:
#   Handy-Apps: GET /api/app/latest?platform=ios|android
#   Uhr-Apps:   GET /api/devices/config?p=garmin|wear|apple|zepp  -> devices.py:190 liest
#               _APP_META[p]["latest"] und schickt es als "latestVersion" mit.
# Fehlt ein Schluessel, liefert der Server "" = KEIN Hinweis. Genau das war bis 2026-07-29 der
# Fall fuer wear, apple und zepp: die drei Uhren fragten an, bekamen aber immer leer zurueck.
#
# REGEL: `latest` NUR auf eine im jeweiligen Store WIRKLICH FREIGEGEBENE Version setzen. Sonst
# schickt der Hinweis Nutzer auf eine Store-Seite, die die Version noch nicht ausliefert.
_APP_META: dict[str, dict[str, str]] = {
    # --- Handy-Apps ---
    "ios": {
        "latest": "1.1.76",   # FREIGEGEBEN 2026-12-29 (Apple-Mail eligible for distribution, Jans Meldung 29.12.), Build 88, Submission 9c4d4e70; Store-Lookup 1.1.76 (released 2026-12-29T15:04:50Z)
        # ALT: "latest": "1.1.75",   # FREIGEGEBEN 2026-12-28 (Apple-Mail eligible for distribution, Jans Meldung 28.12.), Build 87, Submission e22a4ed1; Store-Lookup de/us/gb 1.1.75 (released 2026-12-28T00:39:46Z)
        # ALT: "latest": "1.1.74",   # FREIGEGEBEN 2026-12-26 (Apple-Mail eligible for distribution, Jans Meldung 26.12.), Build 86, Submission e50222af; Store-Lookup de/us 1.1.74 (released 2026-12-26T16:28:15Z)
        # ALT: "latest": "1.1.73",   # FREIGEGEBEN 2026-12-22 (Apple-Mail eligible for distribution, Jans Meldung 23.12.), Build 85, Submission 2cb9a637; Store-Lookup de/us 1.1.73 (released 2026-12-22T21:30:38Z)
        # ALT: "latest": "1.1.72",   # FREIGEGEBEN 2026-12-19 (Apple-Mail eligible for distribution, Jans Meldung 19.12.), Build 84, Submission 03cb3c0c; Store-Lookup de/us 1.1.72 (released 2026-12-19T20:11:00Z)
        # ALT: "latest": "1.1.71",   # FREIGEGEBEN 2026-12-08 (Apple-Mail eligible for distribution, Jans Meldung 08.12.), Build 83, Submission 2b9bdf9e
        # ALT: "latest": "1.1.70",   # FREIGEGEBEN 2026-12-02 23:57 (Apple-Mail eligible for distribution, Jans Meldung 07.12.), Build 81, Submission e532955f
        # ALT: "latest": "1.1.69",   # FREIGEGEBEN 2026-11-26 (Jans Meldung 27.11.), Apple-Mail eligible for distribution, 1.1.69 for iOS
        # (Submission f71e535d-4766-4cce-93cf-b36732428357, Build 80); Store-Lookup de/us 1.1.69 (released 2026-11-26T22:04:38Z).
        # ALT: "latest": "1.1.68",   # FREIGEGEBEN 2026-11-20 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.68 for iOS
        # (Submission b5e04778-cd93-48f1-bf17-15f96d39fb83, Build 79); Store-Lookup de/us/nl/no 1.1.68 (released 2026-11-20T00:13:52Z).
        # ALT: "latest": "1.1.67",   # FREIGEGEBEN 2026-11-17 (Jans Meldung 18.11.), Apple-Mail eligible for distribution, 1.1.67 for iOS
        # (Submission 640546f6-64a8-4eae-bf30-5a937970dfeb, Build 78); Store-Lookup de/us/nl/no 1.1.67 (2026-11-17T22:29:12Z).
        # ALT: "latest": "1.1.66",   # FREIGEGEBEN 2026-11-12 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.66 for iOS
        # (Submission 4151a892-5045-49ff-ba41-57e9369963ae, Build 77 mit GPS-Luecken-Fix).
        # ALT: "latest": "1.1.65",   # FREIGEGEBEN 2026-11-11 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.65 for iOS
        # (Submission ffa9a803-b55d-4e6a-ba16-7f56f6bfbd15, Build 75); Store-Lookup de/us/nl zweimal hintereinander 1.1.65
        # (currentVersionReleaseDate 2026-11-11T18:55:07Z) erst gegen 22 Uhr — der de-Store hing laenger auf 1.1.64.
        # Inhalt: Wertungsklasse, Bestenlisten-Zeile antippbar mit Sprint-Hervorhebung, primaeres Team, Event-Seite.
        # ALT: "latest": "1.1.64",   # FREIGEGEBEN 2026-11-11 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.64 for iOS
        # (Submission 39a85ee1-84c4-4cad-b03f-2e8a6107a2a6, eingereicht 10.11. 02:47 PST = 11:47, Build 74; 1.1.63 nie eingereicht).
        # Inhalt: Event-Port (Sprints, gemischte Bestenlisten, primaeres Team, Siegertreppchen, Teilenbild, Kalender-Abo,
        # Abzeichen), einheitliche Event-Kachel, V-max wie der Server. Changelog 983-990 + Ereignis 991.
        # ALT: "latest": "1.1.62",   # FREIGEGEBEN 2026-11-07 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.62 for iOS
        # (Submission d86afb2f-97ec-4304-8dcc-45349194ba14, eingereicht 06.11. 16:26 PST = 07.11. 01:26, Build 72, aus 651002c6).
        # Inhalt: Pausen-Fix Apple Watch, Watch-Sprache, globale Events, Events auf Home, Foil-Vorlage, dreistellige Plaetze,
        # Watch-Start scrollt. Changelog 954-960 + Ereignis 961.
        # ALT: "latest": "1.1.61",   # FREIGEGEBEN 2026-11-07 (Jans Meldung; US-Store seit 06.11. 20:59 UTC), Apple-Mail eligible for
        # distribution (Submission 5f29b31b-bf11-4b4e-a0ba-21bcbcd84224, eingereicht 05.11. 23:33 PST = 06.11. 08:33, Build 71).
        # ACHTUNG: die Mail und der App Store nennen „1.0.61" — Tippfehler im ASC-Versionseintrag; der Build ist 1.1.61 (71)
        # (ASC-Meldung bei der Einreichung, project.yml). Die App vergleicht mit ihrer Bundle-Version, also gilt hier 1.1.61.
        # Inhalt: Garmin Connect in der App, Garmin-Hinweise, Weiterleitung zusammengefuehrter Sessions. Changelog 945-951 + Ereignis 952.
        # ALT: "latest": "1.1.60",   # FREIGEGEBEN 2026-11-06 (Jans Meldung; App Store seit 05.11. 21:36 UTC), Apple-Mail eligible for
        # distribution, 1.1.60 for iOS (Submission 315275cf-5e6f-4a23-bd3c-9c4fe92b4d41, eingereicht 05.11. 04:00 PST = 13:00, Build 70).
        # Inhalt: Uhr-Bereich wie die Website, Ranglisten mit Region/Nationalitaet, Profil mit Flagge + Teams. Changelog 930-939 + Ereignis 941.
        # ALT: "latest": "1.1.59",   # FREIGEGEBEN 2026-11-05 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.59 for iOS
        # (Submission cf8fd14e-4ab7-4c60-9401-3393e0dc4ca9, eingereicht 04.11. 07:16 PST = 16:16, Build 69; 67/68 verbraucht).
        # Inhalt: App-Port auf den Web-Stand, Teams/Events nativ, Kommentare, Nationalitaet, Lage des Bretts; Watch: Wassersperre.
        # Changelog: 39 Punkte am 05.11. mit ios 1.1.59 + Ereignis 05.11.
        # ALT: "latest": "1.1.58",   # FREIGEGEBEN 2026-10-29 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.58 for iOS
        # (Submission 10651bd1-1405-4973-903a-290de82a2f8b, eingereicht 28.10. 15:17 PDT = 23:17, Build 66).
        # Inhalt: Spot-Seite (Sport-Knoepfe, Rekorde je Sportart, Suche unter der Karte, Heatmap), Filterzeile, Feedback n/2000.
        # Changelog 771/772/789/790/794/795/796 (+ios), 4 neue Punkte am 29.10., Ereignis 29.10.
        # ALT: "latest": "1.1.57",   # FREIGEGEBEN 2026-10-26 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.57 for iOS
        # (Submission daa3f3a9-93d2-4c10-bd04-17bf11de32cc, eingereicht 26.10. 08:09 PDT = 16:09, Build 65).
        # Inhalt: Sportarten ohne Foil, Handy-Recorder, GPS-Verlust-Anzeige. Changelog 751/752/754/757/759/765 + 774/775 (+ios/apple), Ereignis 776.
        # ALT: "latest": "1.1.56",   # FREIGEGEBEN 2026-10-24 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.56 for iOS
        # (Submission d64c961d-815f-431d-97b6-142880a6be8c, eingereicht 24.10. 03:30 PDT = 12:30, Build 64).
        # Inhalt: Supporter-Badge am Profilbild + Profilseite. Changelog 737 (+ios/apple), Ereignis 744.
        # ALT: "latest": "1.1.55",   # FREIGEGEBEN 2026-10-23 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.55 for iOS
        # (Submission 38a4b866-75ff-4c78-b946-aa143280596a, eingereicht 22.10. 23:04 PDT = 23.10. 08:04, Build 63).
        # Inhalt: Pause-Upload der Watch (meta.json), Rueckfrage an der Bewertung, Abzeichen „Bitte neu bewerten".
        # ALT: "latest": "1.1.54",   # FREIGEGEBEN 2026-10-23 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.54 for iOS
        # (Submission 70e1f479-5f57-4878-9846-51f81d1d0685, eingereicht 22.10. 08:56 PDT, Build 62). Inhalt: Auswertung
        # bewerten, Meine Foils & Sportarten, Zweitnamen-Suche, Gleit-Fix, Pause-Erinnerung (Watch). Changelog 713-716
        # (+ios/apple), 730, Ereignis 731.
        # ALT: "latest": "1.1.53",   # FREIGEGEBEN 2026-10-22 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.53 for iOS
        # (Submission fcc5031b-bc3b-4e05-8a7c-a62827451ff7, eingereicht 21.10. 05:59, Build 61; Store-API de/us/ch
        # 1.1.53, currentVersionReleaseDate 2026-10-21T20:01:27Z, gegengeprueft 22.10.).
        # Inhalt: Wind-/Wellen-/Downwind-Kennzahlen, Jahreszahlen je Sportart, SUP/Wake-Thief-Auswertung,
        # Kartenschalter, Fahrten-Tabelle, Rekorde und Verlauf je Sportart. Changelog ids 669-707 (+ios/apple), 709.
        # ALT: "latest": "1.1.52",   # FREIGEGEBEN 2026-10-20 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.52 for iOS
        # (Submission 48f47157-a1f1-4e62-a19e-1e2669daa38d, eingereicht 19.10. 13:10, Build 60; Store-API de/us/ch
        # 1.1.52, currentVersionReleaseDate 2026-10-19T22:02:14Z, gegengeprueft 20.10.).
        # Inhalt: Sportarten-Umbau (Wind-Sessions, Wenden/Halsen, Fahrten, Rekorde/Ausruestung je Sportart,
        # Sportart auf der Watch), Feedback-Knopf, „zaehlt als" je Modus, Ablauf-Hinweis verknuepfter Konten.
        # ALT: "latest": "1.1.51",   # FREIGEGEBEN 2026-10-19 (Jans Meldung), Apple-Mail eligible for distribution, 1.1.51 for iOS
        # (Submission 8f57a373-d157-42b2-91db-51355d3b9b97, eingereicht 18.10. 09:32, Build 58).
        # Inhalt: Heatmap & Routen, Schutzgebiete, Freundschaftsanfragen auf Home, Boards bearbeiten,
        # durchgehende Laeufe, Warten auf die Uhr, Push Freunde, Suunto-Hinweis + Suunto-Bruecke (Beta).
        # ALT: "latest": "1.1.50",   # FREIGEGEBEN 2026-10-16, Apple-Mail eligible for distribution, 1.1.50 for iOS
        # (Jans Meldung, Submission 3612e127-51da-4d5e-9704-934972265f99, eingereicht 16.10. 00:04, Build 56).
        # Inhalt: Freunde, Freunde-Ansicht, Spot-Heatmap, Brett-Automatik-Hinweis, Watch meldet den Spot.
        # ALT: "latest": "1.1.49",   # FREIGEGEBEN 2026-10-15, Apple-Mail eligible for distribution, 1.1.49 for iOS
        # (Jans Meldung, Submission 1804c36e-6a63-4118-9b6a-e0bc0448778c, eingereicht 15.10. 00:17, Build 55).
        # Inhalt: Handy-Recorder laedt live, gerade-am-Pumpen + Live-Anzeigen, Pulsabfall, gruene Spots.
        # ALT: "latest": "1.1.48",   # FREIGEGEBEN 2026-10-14, Apple-Mail eligible for distribution, 1.1.48 for iOS
        # (Jans Meldung, Submission 3ab8a758-10f8-4e9b-8788-425b17ec30d3, eingereicht 13.10. 20:54, Build 54).
        # Inhalt: native Changelog-Seite, Lage je Lauf mit Phasen, Gleitphasen auf den Karten, POB-Taste, Chat-Antworten.
        # ALT: "latest": "1.1.47",   # FREIGEGEBEN 2026-10-13, Apple-Mail eligible for distribution, 1.1.47 for iOS
        # (Jans Meldung, Submission ea0118e4-9f5b-417b-97dd-9037056d629e, eingereicht 12.10. 17:41, Build 53).
        # Inhalt: Aufnahme-Startseite scrollt (START auf kleinen iPhones erreichbar).
        # ALT: "latest": "1.1.46",   # FREIGEGEBEN 2026-10-12, Apple-Mail eligible for distribution, 1.1.46 for iOS
        # (Jans Meldung, Submission fbfc5ecf-015e-4bc2-a6d1-d1087803e076, eingereicht 12.10. 06:24, Build 52).
        # Inhalt: Handgelenk/Stance im Profil, sortierbare Lauf-Tabelle, Begriffe cs/nl/id/nb.
        # ALT: "latest": "1.1.45",   # FREIGEGEBEN 2026-10-09 abends, Apple-Mail eligible for distribution, 1.1.45 for iOS
        # (Jans Meldung, Submission 4f8b90a9-35d5-4b8b-91e1-ae255905c4e0, eingereicht 09.10. 18:51, Build 51;
        # Store-API de/us/ch 1.1.45, currentVersionReleaseDate 2026-10-09T20:42:37Z). Inhalt: Portierung
        # vom 09.10. (Speicher sparen, Uhrbild, Laufdauer h:mm:ss, Community-Layouts, Standardseiten).
        # ALT: "latest": "1.1.44",   # FREIGEGEBEN 2026-10-09, Apple-Mail eligible for distribution, 1.1.44 for iOS
        # (Jans Meldung, Submission 16003997-2233-4714-bbae-28c9fd33482f, eingereicht 08.10. 20:07, Build 50).
        # Inhalt: Karte langer Sessions friert nicht mehr ein, kein falscher Rate-Hinweis am Brett,
        # aussortierte Session ohne Laeufe stuerzt nicht mehr ab.
        # ALT: "latest": "1.1.43",   # FREIGEGEBEN 2026-10-08, Apple-Mail „eligible for distribution · 1.1.43 for iOS"
        # (Jans Meldung, Submission 96c09ad7-294a-46e1-b38b-d30d285d9d8e, eingereicht 07.10. 08:37, Build 49).
        # Inhalt: Online-Punkt, Lesehaken, Profil mit „Nachricht", Suche ohne Akzente, Foil-Knoepfe mit
        # Modell+Groesse, Upload-Leiste im Handy-Recorder, Rekord in km, Setup-Zeile + Popup.
        # ALT: "latest": "1.1.41",   # FREIGEGEBEN 2026-10-01, Apple-Mail „ready for distribution · 1.1.41 · iOS"
        # (Jans Meldung), Store-API de zeigt 1.1.41. Eingereicht 01.10. 13:18 (Build 46). Inhalt:
        # Sammel-Upload der Uhr, Pause 2 s halten, Kacheln/Zeilen, Spot-Rekorde je Sportart,
        # Chat-Bilder, „–" ohne Accel, v3-Texte, Claude-1:1-Link.
        # ALT: "latest": "1.1.40",   # FREIGEGEBEN 2026-09-29 nachmittags, Apple-Mail „ready for distribution ·
        # 1.1.40 · iOS" (Jans Meldung). Eingereicht 29.09. 11:13 (Build 45). Store-API zeigte beim
        # Eintragen noch 1.1.39 (haengt erfahrungsgemaess nach). Inhalt: Datenfelder 22/23,
        # Datenschutz mit Facebook-/KI-Block, Impressum im Profil.
        # ALT: "latest": "1.1.39",   # FREIGEGEBEN 2026-09-29, zweite Apple-Mail „ready for distribution ·
        # 1.1.39 · iOS"; Store-API de/us/gb 1.1.39, currentVersionReleaseDate 2026-09-29T03:28:54Z.
        # Eingereicht 28.09. 07:42 (Build 44) — rund 22 Stunden Pruefung. Inhalt: Kompass im
        # Handy-Recorder, Sportart-Filter, Puls je Lauf, „gespeichert" je Uhr, Richtungs-Hinweis,
        # Merge-Hinweis.
        # ALT: "latest": "1.1.38",   # FREIGEGEBEN 2026-09-26, Apple-Mail „The following app is ready for
        # distribution · App Version Number: 1.1.38 · Platform: iOS"; GEGENGEPRUEFT an der Store-API:
        # de/us/gb/ch/at melden 1.1.38, currentVersionReleaseDate 2026-09-26T17:02:09Z (19:02 Berlin).
        # EINGEREICHT 26.09. um 08:42 — rund ZEHN Stunden Pruefung. Inhalt: der Nachzug der PWA
        # (Brettlage, Privatsphaere, Einstellungen je Uhr, MCP-Karte …) und auf der Watch Pause neben
        # Verwerfen, Pausen-Seiten und die Seiten je Zustand wie Garmin.
        # ALT: "latest": "1.1.37",   # FREIGEGEBEN 2026-09-25, ZWEITE Apple-Mail („The following app is
        # ready for distribution · App Version Number: 1.1.37 · Platform: iOS").
        # GEGENGEPRUEFT an der Store-API: de/gb/ch melden 1.1.37 mit currentVersionReleaseDate
        # 2026-09-24T22:42:13Z (25.09. 00:42 Berlin), us hing noch auf 1.1.36 — der bekannte
        # Cache-Nachhang einer einzelnen Storefront, kein Grund zu warten (so schon bei 1.1.35).
        # EINGEREICHT 24.09. um 11:32, Freigabe 25.09. 00:42 — rund DREIZEHN Stunden Pruefung.
        # Inhalt: Foil Scoot als Sportart, die Upload-Leiste des Handy-Recorders auf jedem
        # Bildschirm, ein abgebrochener Upload macht beim naechsten Start selbst weiter, Pause
        # mit Teil-Upload auf der Apple Watch, Profil-Abgleich direkt nach dem Upload und der
        # Meilenstein-Puls auf den Community-Zahlen.
        # ALT: "latest": "1.1.36",   # FREIGEGEBEN 2026-09-21, ZWEITE Apple-Mail („The following app is
        # ready for distribution · App Version Number: 1.1.36 · Platform: iOS").
        # GEGENGEPRUEFT an der Store-API in de/us/gb/ch: alle vier melden 1.1.36 mit
        # currentVersionReleaseDate 2026-09-21T02:28:55Z (04:28 Berlin) — diesmal ohne
        # Cache-Nachhang, die Produktseite war sofort auf dem neuen Stand.
        # Inhalt: der Handy-Recorder zeichnet zusaetzlich das Gyroskop auf, falls vorhanden.
        # EINGEREICHT am Abend des 20.09., gebaut aus Commit b8ec06f1 (19:02:40, trug
        # MARKETING_VERSION 1.1.36 / Build 40); davor 99df0974 um 18:55:44 „iOS auf 1.1.36 /
        # Build 40 gebumpt". Der Upload ist auf gut zwei Minuten eingegrenzt: NACH dem Commit
        # (19:02:40) und VOR 19:05 — denn um 19:05 kam Apples Mail „The following build has
        # completed processing · Build Number: 40 · Version Number: 1.1.36", und die meldet das
        # ENDE der Verarbeitung, nicht den Upload. Der Build war damit um 19:05 fuer TestFlight
        # verfuegbar. Freigabe 21.09. 04:28:55 — macht rund NEUN EINHALB STUNDEN, passend zu
        # 1.1.33 (11 h). Dass der Upload-Zeitpunkt zugleich der Einreichungszeitpunkt ist, gilt
        # hier, weil Jan beides in einem Zug macht (seine Ansage 21.09.); grundsaetzlich sind es
        # zwei Schritte, die auseinanderliegen koennen.
        # ALT: "latest": "1.1.35",   # FREIGEGEBEN 2026-09-20, ZWEITE Apple-Mail („The following app
        # is ready for distribution · App Version Number: 1.1.35 · Platform: iOS"). Eingereicht am
        # SELBEN Tag um 08:50, Uebermittlung 833dcb6b-cff7-41ba-b860-1137d0121939 — also nur
        # wenige Stunden Pruefung. Gebaut aus Commit b0060b66.
        # Inhalt: die beiden neuen On-Foil-Marken (Strecke/Zeit im Lauf) im Profil der iPhone-App
        # und ihre Auswertung auf der Apple Watch.
        # ⚠️ Die PRODUKTSEITE zeigte beim Setzen noch 1.1.34 („vor 22 Std."). Das ist die bekannte
        # Store-Propagation und KEIN Grund zu warten: ausschlaggebend ist die zweite Mail, so steht
        # es in [[submission-log]] (bei 1.1.31 war es genauso).
        # ALT: "latest": "1.1.34",   # FREIGEGEBEN 2026-09-19, ZWEITE Apple-Mail („The following app
        # is ready for distribution · App Version Number: 1.1.34 · Platform: iOS"). Eingereicht
        # 18.09. 13:32, also gut einen Tag Pruefung. Vorher 1.1.33, s. unten.
        # ALT: "latest": "1.1.33",   # FREIGEGEBEN 2026-09-12, ZWEITE Apple-Mail („ready for
        # distribution", ueber Nacht; die erste „eligible for distribution" kam kurz davor).
        # GEGENGEPRUEFT an der Store-API in de/us/ch: alle drei melden 1.1.32 mit
        # currentVersionReleaseDate 2026-09-12T00:06:41Z — diesmal ohne Cache-Nachhang.
        # Eingereicht 11.09. 13:16, also gut 11 Stunden Pruefung.
        # Inhalt: Einrichtungs-Assistent, Puls-Alarm mit Wiederholabstand, richtige Lauf-Uhrzeiten,
        # Wetterkarte mit Pegel/Wassertemperatur/Boeen, Datei-Import (FIT/TCX/GPX), Portugiesisch
        # (Portugal), uebersetzte Status-Anzeigen + selbst nachladende Liste.
        # Vorher 1.1.31, live seit 2026-09-08 abends, ZWEITE Apple-Mail
        # („The following app is ready for distribution: App Version Number: 1.1.31“). Hinweis von
        # Jan an diesem Abend: von Apple kommen NORMALERWEISE ZWEI Mails — erst „Review of your
        # submission has been completed. It is now eligible for distribution“ (nur das Ende der
        # Pruefung), danach diese hier. Nach der ERSTEN Mail stand die Produktseite noch auf 1.1.30,
        # `itunes/lookup` in de/us/cz/nl/no ebenfalls — deshalb wurde `latest` erst mit der zweiten
        # gesetzt. Die Store-Propagation laeuft danach noch (bekannte Verzoegerung, s. Notiz unten).
        # Eingereicht 07.09. 15:12 aus Commit `189564c6`, Uebermittlung `bbd630be-…`, gut 28 h Pruefung.
        # Inhalt: Absturz beim Start in pt/ja/zh/ru/id behoben, COROS ueberhaupt verbindbar,
        # Sportart-Auswahl je Konto, Hinweis bei Aufnahme ohne Position, Spot-Seite mit Rekorden/
        # Wetter/Pegel/Beschreibungen, Foil-Detailseite, Fortschritt beim Konto-Import,
        # Apple-Watch-Modellmeldung, Uhren-Vergleich, Xiaomi-Weg, COROS-Modus-Empfehlung.
        # Vorher 1.1.30, live seit 05.09., GEGENGEPRUEFT an der STORE-SEITE
        # (Produktseite apps.apple.com/de zeigt "Version 1.1.30", erschienen vor gut drei Stunden).
        # Freigabe-Mail "ready for distribution" am 05.09., eingereicht 04.09. 08:51.
        # Inhalt: gemerkte Kartenansicht, misslungene Startversuche auf der Karte, Rueckfall bei
        # nicht verfuegbarem Farbmodus, Karte auch ohne erkannte Laeufe, "Auswahl leeren" im
        # Vergleich, haengengebliebene Uploads mit `ueberholt`, Hinweis bei eingefrorener Ortung,
        # fehlender Puls weiss, Handy-Recorder 2 s statt 3 s, Foil-Rechner mit Trefferliste erst
        # bei Suche.
        # Vorher 1.1.29, live seit 03.09., GEGENGEPRUEFT an der STORE-SEITE
        # (Produktseite zeigt "Version 1.1.29"). Freigabe-Mail "ready for distribution" am 03.09.,
        # eingereicht 02.09. 17:55 — keine 24 Stunden Pruefung.
        # Inhalt: der Community-Feed spielt wieder (YouTube lehnte den Player mit Error 153 ab,
        # weil als Elternseite `youtube-nocookie.com` selbst eingetragen war), die Vorschaubilder
        # treffen wieder die richtige Kachel, und Wischen wechselt das Video.
        # Vorher 1.1.28, live seit 02.09.:
        # (apps.apple.com/de/app/…/id6783975714 zeigt "Version 1.1.28"). Freigabe-Mail
        # "eligible for distribution" am 02.09. gegen 16 Uhr Berlin, eingereicht 01.09. 22:24.
        # Inhalt siehe docs/TODO.md (12 Aenderungen seit 1.1.27).
        # NICHT drin: der Error-153-Fix am Feed-Player vom 02.09. — der faehrt in 1.1.29 mit.
        # Vorher 1.1.27, live seit 31.08.
        #
        # ⚠️ WICHTIG FUER DAS NAECHSTE MAL — `itunes.apple.com/lookup` taugt fuer eine FRISCHE
        # Freigabe NICHT: die API ist stark gecacht. Nach der Mail lieferte sie 50 Minuten lang
        # weiter 1.1.26 (de/us/nl/no/fi, einmal kippte us kurz auf 1.1.27 und zurueck), einzig die
        # cz-Storefront zeigte 1.1.27 mit currentVersionReleaseDate 16:44:36Z — also VOR der Mail.
        # Die Store-SEITE (apps.apple.com) hatte da langst 1.1.27. Also: Produktseite pruefen, die
        # lookup-API nur zur Bestaetigung an Tagen danach.
        # Inhalt: Kennzahlen und Rekorde je Foil auf der Startseite (Zeitfenster startet auf
        # 10 Tagen), Satellitenansicht auf allen fuenf Karten, Community-Video-Feed samt Vollbild
        # und Melden, Dateianhaenge im Feedback, ALLE 17 Sprachen vollstaendig (vorher fielen je
        # Sprache 45 bis 183 Texte auf Englisch zurueck), Karten-Absatz in der
        # Datenschutzerklaerung. Dazu vier Fehler aus Jans Simulator-Runde: Spot-Karte zoomt
        # wieder und ein Tipp ins Leere oeffnet keinen Spot, das Feed-Vollbild bleibt beim ersten
        # Antippen stehen, Vorschaubilder verschwinden nicht mehr beim Tab-Wechsel.
        # Vorher 1.1.26, live seit 30.08.
        # Inhalt: der Startabsturz ist weg (ungueltige Karten-Region, s. docs/TODO.md), Tabs
        # entstehen erst beim Oeffnen, Spot-Karte buendelt Pins, Polnisch, Uhr-Anleitung,
        # Geschwindigkeits-Zonen, laengster Lauf je Foil.
        # DASSELBE Bundle wie die Watch-App ("apple" unten) — eine Einreichung, eine
        # MARKETING_VERSION (project.yml), also immer BEIDE Schluessel zusammen setzen.
        # Vorher 1.1.24, live seit 18.08.
        "min_supported": "",
        "store_url": "https://apps.apple.com/app/pumpfoil/id6783975714",
    },
    "android": {
        # LIVE im Play Store 2026-07-31: Play-Mail "is live in the store" + Track-Zusammenfassung
        # (Smartphones/Tablets/Chrome OS/Android XR) "Aktiv, neuester Release 31 (1.1.17), 177
        # Laender" — kein Staffelungs-Prozentsatz, also vollstaendiger Roll-out.
        # MERKE: vom 29.07. bis 31.07. stand hier verfrueht schon 1.1.17, waehrend Play noch pruefte.
        # Ein Nutzer mit 1.1.14 bekam dadurch einen Update-Hinweis, den Play nicht einloesen konnte
        # ("update button just opens google play and does not offer nor start update"). Deshalb: erst
        # eintragen, wenn Freigabe DA und Roll-out bei 100 % — "eingereicht" genuegt nie.
        "latest": "1.1.58",   # LIVE 2026-12-29: Play-Mail „Your update to Pumpfoil, created on Dec 25, 2026 at 5:57 AM GMT, is live in the store" (Jans Meldung), Code 73. 1.1.57 nie bei Play veroeffentlicht.
        # ALT: "latest": "1.1.56",   # LIVE 2026-12-24: Play-Mail „Your update to Pumpfoil, created on Dec 22, 2026 at 3:39 PM GMT,
        # is live in the store" (Jans Meldung), Code 71. Performance-Board 2027: Einladung, Frist-Hinweis, Kasten „Netz ruht".
        # ALT: "latest": "1.1.55",   # LIVE 2026-12-22: Play-Mail „Your update to Pumpfoil, created on Dec 19, 2026 at 6:50 AM GMT,
        # is live in the store" (Jans Meldung), Code 70. Paddle-up-Versuche in SUP-Rekorden, Bestenlisten Jahr/Vorjahr, Performance Saisons, Verlauf je Sportart, Liker am Herz, Aufnahmen-Hinweis.
        # ALT: "latest": "1.1.54",   # LIVE 2026-12-18: Play-Mail „Your update to Pumpfoil, created on Dec 16, 2026 at 8:13 AM GMT,
        # is live in the store" (Jans Meldung), Code 69. SUP Max. Tempo ganze Fahrt, Paddle-up-Marken abschaltbar, Tempo-Verteilung ganze Fahrt, Downwind schnellster km / 10 km.
        # ALT: "latest": "1.1.53",   # LIVE 2026-12-12: Play-Mail „Your update to Pumpfoil, created on Dec 8, 2026 at 11:09 AM GMT,
        # is live in the store" (Jans Meldung), Code 68. Performance-Reiter, Wellen, Ski/Snowboard, Ausruestung, 4 Sprachen, runde Wear-Uhren.
        # ALT: "latest": "1.1.49",   # LIVE 2026-11-26: Play-Mail „Your update to Pumpfoil, created on Nov 19, 2026 at 10:00 AM GMT,
        # is live in the store" (Jans Meldung), 7 Tage Pruefung. GPS-Kunst, Mein Team einzeilig, „angetreten fuer",
        # Sprint-Lauf vom Podest, GPS-Luecke am Lauf-Ende, Gleiten-Karte, Bruecke fuer Pumpfoil GT.
        # ALT: "latest": "1.1.48",   # LIVE 2026-11-15 09:53, VOLLER Roll-out: Einreichung 62 enthielt „Vollstaendigen Roll-out starten"
        # fuer beide Spuren, freigegeben mit dem Release (Jans Meldung 18.11.; die Zeile ist die eingereichte Aenderung, kein
        # offener Knopf). Play Console „Zuletzt veroeffentlicht am 15. November 2026", verwaltete
        # Veroeffentlichung aus, Uebersicht leer (Jans Meldung 18.11. — die Freigabe ging an uns vorbei). Teams/Events-Port,
        # Sprints, gemischte Bestenlisten, primaeres Team, Siegertreppchen, Uebersichtsbild, V-max wie der Server.
        # ALT: "latest": "1.1.46",   # LIVE 2026-11-05: Play-Mail „Your update to Pumpfoil, created on Oct 28, 2026
        # at 9:59 PM GMT, is live in the store" (Jans Meldung), gut 7 Tage Pruefung. Spot-Haenger-Fix, Sportart-Knoepfe
        # der Spot-Seite, Supporter-Abzeichen, Sportarten ohne Foil, Feedback n/2000, GPS-verloren-Hinweis.
        # ALT: "latest": "1.1.44",   # LIVE 2026-10-28: Play-Mail „Your update to Pumpfoil, created on Oct 22, 2026
        # at 9:04 PM GMT, is live in the store" (Jans Meldung), knapp 6 Tage Pruefung. Feedback-Knopf, Sportarten
        # (Wind/SUP/Wake thief/Downwind), Rekorde je Sportart, Bewertung, Setup-Editor-Fix.
        # ALT: "latest": "1.1.43",   # LIVE 2026-10-22: Play-Mail „Your update to Pumpfoil, created on Oct 18, 2026
        # at 7:34 AM GMT, is live in the store" (Jans Meldung), gut 4 Tage Pruefung. Live-Upload des
        # Handy-Recorders, gerade am Pumpen, Freunde, Heatmap & Routen, Schutzgebiete, Suunto-Bruecke (Beta).
        # ALT: "latest": "1.1.42",   # LIVE 2026-10-17: Play-Mail „Your update to Pumpfoil, created on Oct 13, 2026
        # at 5:58 PM GMT, is live in the store" (Jans Meldung), gut 3 Tage Pruefung. Changelog-Seite in der App,
        # START wieder erreichbar, Handgelenk/Stance, Lage-Phasen, POB-Taste, Chat-Antworten, Gleitphasen.
        # ALT: "latest": "1.1.41",   # LIVE 2026-10-13: Play-Mail „Your update to Pumpfoil, created on Oct 9, 2026
        # at 3:44 PM GMT, is live in the store" (Jans Meldung), gut 3 Tage Pruefung. Ersetzt die abgelehnte
        # 1.1.40: Foil-Knoepfe, Rekord in km, Session-Seite aufgeraeumt, Portierung vom 09.10.
        # ALT: "latest": "1.1.37",   # LIVE 2026-10-02: Play-Mail „Your update to Pumpfoil, created on Oct 1, 2026
        # at 11:17 AM GMT, is live in the store" (Jans Meldung). Kacheln/Zeilen, Spot-Rekorde je Sportart,
        # Chat-Bilder, „–" ohne Accel, Speichern im Teilen-Dialog, v3-Texte, Claude-1:1-Link.
        # ALT: "latest": "1.1.36",   # LIVE 2026-09-30: Play-Mail „Your update to Pumpfoil, created on Sep 29,
        # 2026 at 9:14 AM GMT, is live in the store." (Jans Meldung) — passt auf die Einreichung 29.09.
        # 11:14 Berlin, gut ein Tag Pruefung. Phone: Editor-Felder 21-23, Datenschutz-Texte.
        # ALT: "latest": "1.1.35",   # LIVE 2026-09-29: Play-Mail „Your update to Pumpfoil, created on
        # Sep 28, 2026 at 5:37 AM GMT, is live in the store." Passt auf die Einreichung vom 28.09.
        # ~07:37 Berlin (Phone 1.1.35/49 + Wear 1.2.35/1045). ⏱️ Gut EINEN Tag Pruefung. Inhalt:
        # Kompass beim Handy am Brett, Sportart-Filter, Puls je Lauf, Speichern-Rueckmeldung je Uhr,
        # Hinweis in der Brett-Ansicht, Hinweis auf verlorene Teilen-Links nach dem Zusammenfuehren.
        # ALT: "latest": "1.1.33",   # LIVE 2026-09-27 (abends, Jans Meldung kurz vor Mitternacht): Play-Mail
        # „Your update to Pumpfoil, created on Sep 26, 2026 at 6:32 AM GMT, is live in the store."
        # Passt auf unsere Einreichung vom 26.09. ~08:30 Berlin (Phone 1.1.33/47 + Wear 1.2.33/1043).
        # ⏱️ Gut ZWEI Tage Pruefung. Inhalt: die PWA-Portierung vom 25.09. (Lage des Bretts,
        # Ort verbergen, Einstellungen je Uhr, KI-Zugang u. a.).
        # ALT: "latest": "1.1.32",   # LIVE 2026-09-25: Play-Mail „Your update to Pumpfoil, created on
        # Sep 24, 2026 at 9:05 AM GMT, is live in the store." Der Zeitstempel passt auf unsere
        # Einreichung vom 24.09. 11:05 Berlin (Phone 1.1.32 + Wear 1.2.32) — Jans Meldung an dem
        # Tag lautete „android ist schon hochgeladen und zur pruefung eingereicht".
        # ⏱️ EINEN TAG Pruefung, wie schon bei 1.1.31; die drei davor brauchten je drei Tage.
        # Inhalt: Pause mit Teil-Upload, Profil-Abgleich direkt nach dem Upload, Foil Scoot als
        # Sportart, die Upload-Leiste des Handy-Recorders, Fortsetzen eines abgebrochenen
        # Uploads beim naechsten Start und der Meilenstein-Puls auf den Community-Zahlen.
        # ALT: "latest": "1.1.31",   # LIVE 2026-09-22: Play-Mail „Your update to Pumpfoil, created on
        # Sep 21, 2026 at 4:00 AM GMT, is live in the store." Der Zeitstempel passt EXAKT auf
        # unsere Einreichung vom 21.09. 06:00 Berlin (Phone 1.1.31/45 + Wear 1.2.31/1041).
        # ⏱️ EINEN TAG Pruefung — die schnellste Play-Runde bisher; 1.1.28, 1.1.29 und 1.1.30
        # brauchten je drei. Woran es lag, ist von aussen nicht zu sehen; erwaehnenswert ist es,
        # weil „drei Tage" bis eben der Normalfall war und die Planung darauf stand.
        # Noch NICHT im Feld belegt: kein Geraet meldet bisher 1.1.31 oder 1.2.31 (die drei
        # Sessions mit „1.1.31" sind Jans eigene Pixel-Builds, die iPhones mit derselben Nummer
        # sind iOS — beide Plattformen nutzen 1.1.x, s. Notiz vom 07.09.). Wie bei 1.1.30 stuetzt
        # sich die Zeile auf die Play-Mail, die fuer Play die massgebliche Quelle ist.
        # ALT: "latest": "1.1.30",   # LIVE 2026-09-21, 04:28: Play-Mail „Your update to Pumpfoil,
        # created on Sep 18, 2026 at 5:38 AM GMT, is live in the store." Passt auf unsere
        # Einreichung vom 18.09. 07:38 Berlin (Phone 1.1.30/44 + Wear 1.2.30/1040), also
        # DREI TAGE Pruefung — wie bei 1.1.29 und 1.1.28, das ist inzwischen der Normalfall.
        # Zufall am Rande: die Apple-Freigabe fuer iOS 1.1.36 kam am selben Morgen um 04:28:55.
        # ⚠️ ANDERS ALS SONST NOCH NICHT IM FELD BELEGT: `app_version 1.2.30` melden bisher genau
        # zwei Geraete, und beide sind KEINE Nutzer — der Play-Pruefer (Store-Testkonto „Google Tester",
        # Pixel Watch 3, zuletzt 21.09. 04:05, also 23 Minuten VOR der Mail) und Jans eigener
        # Wear-Emulator vom 18.09. Der Roll-out beginnt also gerade erst. Die Zeile stuetzt sich
        # hier allein auf die Play-Mail; die ist fuer Play die massgebliche Quelle (die
        # oeffentliche Store-Seite nennt keine Version, s. Notiz vom 10.09.).
        # ALT: "latest": "1.1.29",   # LIVE 2026-09-16: Play-Mail „Your update to Pumpfoil, created on
        # Sep 13, 2026 at 6:55 AM GMT, is live in the store." Passt auf unsere Einreichung vom
        # 13.09. 08:56 Berlin (Phone 1.1.29/43 + Wear 1.2.29/1039). DREI Tage Pruefung.
        # Im Feld belegt, nicht nur die Mail: zwei Geraete-Tokens melden `app_version 1.2.29`,
        # zuletzt am 16.09. um 05:56 — also echte Nutzer, der Roll-out laeuft wirklich.
        # Vorher 1.1.28, LIVE 2026-09-13: Play-Mail „Your update to Pumpfoil, created on
        # Sep 10, 2026 at 8:09 AM GMT, is live in the store." Der Zeitstempel passt auf unsere
        # Einreichung vom 10.09. 10:09 Berlin (Phone 1.1.28/42 + Wear 1.2.28/1038). Wie immer
        # deckt EINE Mail beide Tracks ab (gleiche applicationId).
        # BELEG AUS UNSEREN DATEN, nicht nur die Mail: drei Geraete-Tokens melden `app_version
        # 1.2.28`, das letzte am 13.09. um 07:13 — also echte Nutzer, nicht der Pruefer (der lief
        # am 10.09. mit 1.2.27, dem abgelehnten Stand, genau ein Token).
        # Vorher 1.1.25, LIVE 2026-09-07: Play-Mail „is live in the store", Release
        # erstellt 02.09. 15:53 GMT (= 17:53 Berlin, genau diese Einreichung). Wie am
        # 09.08. und 25.08. deckt EINE Mail beide Tracks ab (gleiche applicationId).
        # created on Aug 26, 2026 at 7:26 PM GMT, is live in the store"). Der Zeitstempel passt auf
        # die Minute auf unsere Einreichung vom 26.08. 21:26 Berlin = Phone 1.1.24 (38) + Wear
        # 1.2.24 (1034), beide Tracks auf vollstaendigen Roll-out.
        # PRUEFUNG: die Play-Seite nennt die Version nicht mehr oeffentlich, dort ist also nichts
        # gegenzupruefen. Der harte Beleg kommt aus UNSEREN Daten: `device_tokens` zeigt am 02.09.
        # bereits Wear-Uhren mit `app_version = 1.2.24` — die Auslieferung laeuft also wirklich,
        # nicht nur die Freigabe. (Am 29.07. stand hier verfrueht eine Version, die Play noch gar
        # nicht auslieferte, und ein Nutzer bekam einen Hinweis ins Leere.)
        # Inhalt: Wert-Grafiken in der Layout-Vorschau + Puls-Zonen im Profil, GPX-/FIT-Download,
        # Spot-Beschreibungen, Spot-Label mit Gewaesser, AR-Badges, Katalog-Suche, Trainingskurve.
        # Vorher 1.1.23, live seit 25.08.
        "min_supported": "",
        "store_url": "https://play.google.com/store/apps/details?id=org.pumpfoil.app",
    },
    # --- Uhr-Apps (fragen ueber /api/devices/config an, s. oben) ---
    "garmin": {
        # NUR auf eine im Connect-IQ-Store FREIGEGEBENE Version setzen (Pruefung durch)!
        # Die Garmin-App vergleicht das selbst mit Config.VERSION (SessionRecorder.mc:638).
        "latest": "1.0.107",   # LIVE 2026-12-27: am Tag der Einreichung freigegeben (Jans Meldung, aus dem IQ Store auf die echte fenix 7X Pro
        # geholt; Aufnahmen #26437 Pumpfoil und #26439 Tanzen mit 1.0.107 ohne Testkennung). Inhalt: Datenfelder fuer Garmin Connect +
        # Lauf-Strecke wie der Server (nur VOLL), Instinct-2-Nebendisplay, Vorgabe-Seite ohne Verbindung, Speicher-Fix 128 KB, Tanzen (nur
        # Admins). .iq aus 270d05ced. Changelog-Punkte + Ereignis.
        # ALT: "latest": "1.0.106",   # LIVE 2026-12-02: am Tag der Einreichung freigegeben (Jans Meldung, aus dem IQ Store auf die echte
        # fenix 7X Pro geholt, Session #23825 mit 1.0.106 ohne Testkennung, zeit_v=2; Store-Webseite zeigte da noch 1.0.105).
        # Inhalt: Zeitachse in ms + Accel-t0 auf erste Probe (eb110d68), Ersatz-Server fuer Uploads (fe21cf76, inaktiv bis `fb`).
        # .iq aus b449964d. Tests #23818-#23822. Changelog-Punkt + Ereignis.
        # ALT: "latest": "1.0.105",   # LIVE 2026-11-21: am Tag der Einreichung freigegeben (Jans Meldung, Store-Seite „Latest Release
        # November 21, 2026, 1.0.105"). Inhalt: GPS + Beschleunigungs-Listener in onStop selbst abschalten (Anlass: Uhr-Neustart
        # nach der Session, Fahrer A Instinct 3). .iq aus 000fd37c, Test 1.0.105-ta im Simulator (#22956-#22958). Changelog-Punkt + Ereignis. (Fall 2026-11-21-c)
        # ALT: "latest": "1.0.104",   # LIVE 2026-11-17: am Tag der Einreichung freigegeben (Jans Meldung, aus dem IQ Store auf die
        # echte Uhr geholt). Inhalt: Menuepunkt „Aufnahmen loeschen" (eigene Rueckfrage, START 2 s halten; nicht im Lite-Build),
        # kein Auto-Start unter Menues. .iq aus af8a563b. Dazu Server: wartende Uhr-Aufnahme gilt als erledigt, wenn sie ueber
        # Garmin Connect/FIT schon da ist (abaf287c).
        # ALT: "latest": "1.0.103",   # LIVE 2026-11-12: am Tag der Einreichung freigegeben (Jans Meldung, aus dem Store auf beiden Uhren
        # installiert, Testsessions #21457-#21459; Store-Seite zweimal 1.0.103). Inhalt: GPS-Luecke am Lauf-Ende (LaufLuecke.mc).
        # .iq aus ba53bfcb, 222 Varianten. Changelog-Punkt mit den Simulator-Screenshots + Ereignis.
        # ALT: "latest": "1.0.102",   # LIVE 2026-11-10: am Tag der Einreichung freigegeben (Jans Meldung, aus dem Store auf fenix 7X Pro
        # und FR55 installiert, Testsessions #21096 -> #21098 (in der Garmin-Connect-Session aufgegangen) und #21097). Inhalt:
        # Fortsetzen vorausgewaehlt, V-max wie der Server. .iq aus 7b71999b, 222 Varianten. Changelog 979/980 + Ereignis 981.
        # ALT: "latest": "1.0.101",   # LIVE 2026-11-06: am Tag der Einreichung freigegeben (Jans Meldung, Store-Seite „November 6, 2026",
        # per curl latestExternalVersion 1.0.101). Inhalt: Aufnahme startet bei vollem Speicher immer. .iq aus 9bd83fd1, 222
        # Varianten; watch/bin aus a25d6218 (133 Builds). Changelog 940 + Ereignis 942.
        # ALT: "latest": "1.0.100",   # LIVE 2026-11-05: am Tag der Einreichung freigegeben (Jans Meldung ~19:00, aus dem Store installiert,
        # Testsession #20208 meldet v=1.0.100, Store-Seite zeigt 1.0.100). Inhalt: Garmin-Connect-Datenwege, Pausen-Fix. .iq aus
        # 290f4478, 222 Varianten.
        # ALT: "latest": "1.0.99",   # LIVE 2026-11-03: am Tag der Einreichung freigegeben (Jans Meldung ~16:20, echte fenix 7X Pro
        # Token 1577 meldet v=1.0.99, Testsession #19851; Store-Seite zeigte um 16:22 noch 1.0.98). Inhalt: Enduro 4, MARQ (Gen 3),
        # Approach S72 43/47 mm neu, erster Build mit SDK 9.3.0. .iq aus 38bcd559, 222 Varianten.
        # ALT: "latest": "1.0.98",   # LIVE 2026-10-27: am Tag der Einreichung freigegeben (Jans Meldung, aus dem Store installiert,
        # fenix 7X Pro Token 1577 + Testsession #19286 melden v=1.0.98; Store-Seite zeigte um 20:58 noch 1.0.97). Inhalt: Lite
        # (96 KB) = Minimal-Recorder mit festen Seiten, GPS-Fix nicht mehr klebrig, Absturzmeldung bis zur Bestaetigung. .iq aus aea5cb58, 218 Varianten.
        # ALT: "latest": "1.0.97",   # LIVE 2026-10-24: am Tag der Einreichung freigegeben (Jans Meldung, aus dem Store installiert,
        # Testsession #18928 meldet v=1.0.97). Inhalt: Einstellungsmenue per Display halten (vívoactive 6, Venu 4, Venu X1
        # ohne MENU-Taste). .iq aus 8bb0030c, 218 Varianten.
        # ALT: "latest": "1.0.96",   # LIVE 2026-10-22: am Tag der Einreichung freigegeben (Jans Meldung, Uhr aus dem Store aktualisiert,
        # meldet v=1.0.96). Inhalt: Pause-Erinnerung alle 10 min (nur Voll-Build). .iq aus 5c11417d, 218 Varianten.
        # ALT: "latest": "1.0.95",   # LIVE 2026-10-19: am Tag der Einreichung freigegeben; Jan hat sie aus dem Store auf seine
        # fenix installiert (Token 1577, Testsession #17564). Store-API zeigte um 14:20 noch 1.0.94 — Jan: „der store hat
        # jetzt sicher schon nachgezogen starte den build". Inhalt: Sportart-Wahl (Vollbuild), Foil ohne „Foil:", mem/memtot.
        # ALT: "latest": "1.0.94",   # LIVE 2026-10-16: am Tag der Einreichung freigegeben; Store-API latestExternalVersion
        # 1.0.94 / intern 49, Jan hat sie aus dem Store auf seine fenix installiert (Token 1577). Inhalt: Spot-Meldung
        # beim ersten GPS-Fix im Startbildschirm. watch/bin neu gebaut.
        # ALT: "latest": "1.0.93",   # LIVE 2026-10-14: am Tag der Einreichung freigegeben; Jan hat sie aus dem Store auf
        # seine fenix installiert (Token 1575). Inhalt: Reserve 2 h GPS, Konto-Wechsel mit old_token, Zeile
        # „Handy nimmt auf", Abmelden beim Verlassen. watch/bin neu gebaut (129/129).
        # ALT: "latest": "1.0.92",   # LIVE 2026-10-09: Store-Seite + Store-API latestExternalVersion 1.0.92 / intern 47,
        # Jan hat sie aus dem Store auf seine Uhr installiert (Token 1471, Session #14094). Inhalt:
        # Speicher sparen GPS + Accel, nur GPS unter 100 KB frei, Speicher-Schaetzung, FR55-Kappung weg, S62-Absturz.
        # ALT: "latest": "1.0.91",   # LIVE 2026-09-29: Store-API latestExternalVersion 1.0.91 / intern 45,
        # Jans echte fenix 7X Pro (Token 297) meldet 1.0.91, Testsession #10844 — am selben Tag
        # eingereicht und freigegeben. Inhalt: Datenfelder 22/23 „alle Laeufe: Strecke/Zeit".
        # ALT: "latest": "1.0.90",   # LIVE im CIQ-Store 2026-09-26, belegt am STORE, nicht nur gemeldet:
        # Produktseite und Store-API `latestExternalVersion` 1.0.90 / `latestInternalVersion` 44
        # (um ~07:50 UTC noch 1.0.89/43 — der Store brauchte eine Weile). Jans Geraet (Token 297,
        # fenix 7X Pro) meldet 1.0.90, Session #10131. Die Session ALLEIN belegte nichts: dieselbe
        # Uhr hatte am Morgen die Test-.prg 1.0.90. Jans Wortlaut: „die 1090 ist ja freigegeben.
        # ich habe die ja schon echt … aus dem store auf meiner echten uhr geupdatet".
        # Inhalt: Seiten-Saetze + „alle Seiten" fuer die 128-KB-Klasse, Schwarz-Weiss-Uhren weiss,
        # Instinct-3-Seiten unter dem Nebendisplay.
        # ALT: "latest": "1.0.89",   # LIVE im CIQ-Store 2026-09-24, DREIFACH belegt — Store-Seite
        # (`latestExternalVersion` 1.0.89, `latestInternalVersion` 43), Jans PHYSISCHES Geraet
        # (Token 297, part_number 006-B4376-00, fenix 7X Pro) und ein zweites (Token 1154,
        # 006-B3888-00), dazu Sessions ab 11:10 mit `app_version 1.0.89`. Eine echte Uhr
        # bekommt eine neue Version nur ueber den Store. Jans Wortlaut: „garmin 1.0.89 ist im
        # store verfuegbar, habe meine echte uhr ueber den iq store geupdated und eine
        # testsession schon hochgeladen"; die Store-Seite nennt „Latest Release September 24,
        # 2026 · Version 1.0.89 · Size 77 KB".
        # Inhalt: Aenderungen im Profil erreichen die Uhr direkt nach einem Upload
        # (`_profilNachziehen()` in Uploader.mc), nicht erst beim naechsten App-Start.
        # `watch/bin` traegt 1.0.89 seit 07:13 (129 von 129) — Direktdownload und Store
        # zeigen damit dieselbe Version.
        # ALT: "latest": "1.0.88",   # LIVE im CIQ-Store 2026-09-20, wenige Minuten nach dem Upload —
        # bei Garmin der NORMALFALL, nicht die Ausnahme (Jan: „garmin geht immer sehr schnell").
        # BELEG AUS UNSEREN DATEN, nicht nur Jans Meldung: sein PHYSISCHES Geraet (Token 297,
        # part_number 006-B4376-00, fenix 7X Pro) meldete um 08:14:43 noch `1.0.87` und um
        # 08:21:52 dann `1.0.88`, dazu Session 9371 mit GPS UND Accel um 08:21:49. Eine echte Uhr
        # bekommt eine neue Version nur ueber den Store. Jans Wortlaut: „1.0.88 auf meiner echten
        # uhr ueber iq store installiert, ist schon verfuegbar, und echte session hochgeladen".
        # GEGENGEPRUEFT an der Store-Seite: latestExternalVersion 1.0.88, latestInternalVersion 42.
        # ACHTUNG, der REST-Pfad der Store-API ist weg: `apps.garmin.com/api/appsLibraryExternal/
        # rest/apps/<id>` liefert 404 mit einer HTML-Seite (ebenso `/versions`). Die Werte stehen
        # jetzt in der Produktseite selbst (Next.js, `__NEXT_DATA__`):
        #   curl -s https://apps.garmin.com/apps/<uuid> | grep -o '"latestExternalVersion":"[^"]*"'
        # Inhalt: On-Foil-Marken nach Strecke und Zeit im Lauf, Pairing-Code frei vom Teildisplay
        # der Instinct-Klasse, Puffer-Schaetzung zaehlt nicht mehr einen Chunk je wartender
        # Session zu viel. `watch/bin` ist auf 1.0.88 gebaut (129 von 129, 0 Fehler).
        # ALT: "latest": "1.0.87",   # LIVE im CIQ-Store 2026-09-17, ZWEIFACH belegt (nicht nur Jans
        # Meldung): die Store-API liefert `latestExternalVersion = 1.0.87`,
        # `latestInternalVersion = 41`; und im Feld steht Session #8700 von Jans fenix 7X Pro mit
        # `app_version 1.0.87`, hochgeladen am 17.09. um 18:11 — also von einer Uhr, die das
        # Update wirklich aus dem Store gezogen hat.
        # INHALT, ein einziger Punkt: auf Uhren mit wenig Speicher (Instinct 2 / 2S / 2X,
        # fenix 5, Forerunner 55 und 935) beendete sich die App mitten in der Aufzeichnung, und
        # alles danach war verloren. Ursache war eine ~5-KB-Einzelanforderung beim Schreiben
        # eines GPS-Blocks, die in einem zerstueckelten Heap nicht mehr unterkam — NICHT zu wenig
        # Speicher: 1.0.80 stuerzte mit 14,3 kB frei ab. Fix: `_gpsChunkTarget()`, 30 statt 120
        # Samples auf diesen Uhren. Gefunden, weil Jan nach Auffaelligkeiten in den Zahlen
        # gefragt hat — keiner der sechs Betroffenen hatte sich je gemeldet.
        # VORHER 1.0.86, live seit 2026-09-11, SELBST GEPRUEFT (nicht nur gemeldet):
        # `curl https://apps.garmin.com/api/appsLibraryExternalServices/api/asw/apps/9a2a753e-…`
        # liefert `latestExternalVersion = 1.0.86`, `latestInternalVersion = 40`. Jans Store-Seite
        # nennt "Latest Release September 10, 2026 · Version 1.0.86 · Size 72 KB" — das Datum ist
        # UTC (eingereicht 11.09. 00:50 CEST = 10.09. 22:50 UTC), kein Widerspruch.
        # Inhalt: Teil-Upload in der Pause (Laeufe schon auf dem Handy sichtbar), richtige
        # Lauf-Uhrzeiten (Zuschnitt + Pausen), Puls-Alarm mit einstellbarem Wiederholabstand,
        # Standard-Foil auch bei festen Alarm-Schwellen vorgewaehlt.
        # `watch/bin` neu gebaut NACH der Freigabe: 129 von 129 Geraeten ok, catalog.json 129
        # Eintraege, partmap.json 218 Part-Numbers.
        # VORHER 1.0.85, live seit 02.09.: Profil-Einstellung "halten oder druecken".
        # Inhalt: die Profil-Einstellung "halten oder druecken" (settings_json.stop_mode). Im
        # press-Modus loest schon ein kurzer Druck auf START aus — das Halten funktioniert
        # unveraendert weiter, es kommt also ein Weg dazu. Anlass war ein Nutzer, auf dessen Uhr
        # der lange Druck mit "Mann ueber Bord" belegt ist; unser Menue war damit unerreichbar.
        # ZWISCHENVERSION 1.0.84 (live seit 01.09.) steht hier bewusst NIE: reine
        # Geraete-Erweiterung (fenix 9 + fenix 8 43 mm), fuer vorhandene Uhren ohne Nutzen —
        # Jan wollte dafuer keinen Update-Hinweis. Sie wurde uebersprungen, nicht vergessen.
        # Vorher 1.0.83 (falscher "Speicher voll"-Countdown), live seit 31.08.
        "store_url": "https://apps.garmin.com/apps/9a2a753e-b52f-4587-aee4-900caf5cb351",
    },
    "wear": {
        # EIGENE Zaehlung: Wear = 1.2.x, Phone = 1.1.x (gleiches x, s. android/wear/build.gradle.kts).
        # Vorher fehlte dieser Schluessel -> die Wear-Uhr bekam nie einen Hinweis.
        # LIVE im Play Store 2026-08-09 (Play-Mail "is live in the store"; Release erstellt
        # 05.08. 15:06 GMT). Eingereicht war 1.2.20/1030 zusammen mit Phone 1.1.20/34.
        # Der gebaute Nachzug 1.2.21/1031 (Token-Heilung bei Config-401) ist NOCH NICHT
        # eingereicht — hier also nicht eintragen. Vorher: 1.2.18/1028, live seit 04.08.
        "latest": "1.2.58",   # LIVE 2026-12-29, dieselbe Play-Mail wie android (1.1.58), Code 1069. Bildschirm-Wecken ab Aufnahmestart (OPPO Watch X2, OnePlus Watch 3).
        # ALT: "latest": "1.2.56",   # LIVE 2026-12-24, dieselbe Play-Mail wie android (1.1.56), Code 1067. Uhr ohne Aenderung gegenueber 1.2.55.
        # ALT: "latest": "1.2.55",   # LIVE 2026-12-22, dieselbe Play-Mail wie android (1.1.55), Code 1066. Uhr: Accel gebuendelt + flush, Ambient-Messweg, Rueckfall wecken (OPPO Watch X2).
        # ALT: "latest": "1.2.54",   # LIVE 2026-12-18, dieselbe Play-Mail wie android (1.1.54), Code 1065. Uhr: Accel-Waechter + Display anlassen (OPPO X2 / OnePlus Watch 3).
        # ALT: "latest": "1.2.53",   # LIVE 2026-12-12, dieselbe Play-Mail wie android (1.1.53), Code 1064. Uhr: runde Uhren (Aktionsseite, Seitenpunkte, Menue).
        # ALT: "latest": "1.2.49",   # LIVE 2026-11-26, dieselbe Play-Mail wie android (1.1.49). Uhr: GPS-Luecke am Lauf-Ende.
        # ALT: "latest": "1.2.48",   # LIVE 2026-11-15, voller Roll-out mit android 1.1.48 (s. dort). Uhr: V-max wie der Server.
        # ALT: "latest": "1.2.46",   # LIVE 2026-11-05, dieselbe Play-Mail wie android (1.1.46). Uhr: Hinweis, wenn das
        # GPS-Signal verloren ist (aus 1.2.45, die vor der Freigabe ersetzt wurde).
        # ALT: "latest": "1.2.44",   # LIVE 2026-10-28, dieselbe Play-Mail wie android (1.1.44). Uhr: Sportart-Wahl,
        # WakeLock fuer den normalen Accel (Samsung ohne Wake-up-Variante), Pause-Erinnerung alle 10 min.
        # ALT: "latest": "1.2.43",   # LIVE 2026-10-22, dieselbe Play-Mail wie android (1.1.43). Uhr: Handy-Recorder-Zeile,
        # Puls/GPS nach Unterwasser (Waechter), Spot-Meldung beim ersten GPS-Fix.
        # ALT: "latest": "1.2.42",   # LIVE 2026-10-17, dieselbe Play-Mail wie android (1.1.42).
        # ALT: "latest": "1.2.41",   # LIVE 2026-10-13, dieselbe Play-Mail wie android. Uhr: GPS aus Health
        # Services nach Google-Doku + GPS-Waechter, ACTIVITY_RECOGNITION, R8-Keep-Regel fuer protobuf-lite.
        # ALT: "latest": "1.2.37",   # LIVE 2026-10-02, dieselbe Play-Mail wie android. Uhr: Sammel-Upload,
        # GPS-Messzeit statt Zustellzeit (SM-L715F), Pause/Fortsetzen 2 s halten.
        # ALT: "latest": "1.2.36",   # LIVE 2026-09-30, dieselbe Play-Mail wie android (eine Einreichung,
        # beide Spuren). Uhr: Platzhalter-GPS-Genauigkeit sperrt nicht mehr, Datenfelder 22/23.
        # ALT: "latest": "1.2.35",   # LIVE 2026-09-29, dieselbe Play-Mail wie android (eine Einreichung,
        # beide Spuren). Fuer die UHR ohne eigene Aenderung, nur mitgebumpt.
        # ALT: "latest": "1.2.33",   # LIVE 2026-09-27, dieselbe Play-Mail wie android (eine Einreichung,
        # beide Spuren). Fuer die UHR: Seiten je Zustand wie Garmin, Pause neben Verwerfen, und der
        # Wake-up-Bewegungssensor als Tester-Option.
        # ALT: "latest": "1.2.32",   # LIVE 2026-09-25, dieselbe Play-Mail wie android (ein Release,
        # zwei Spuren). Fuer die UHR bringt 1.2.32: eine Aufnahme laesst sich pausieren, das schon
        # Aufgezeichnete geht dabei hoch, und Profil-Aenderungen kommen direkt nach dem Upload an
        # statt erst beim naechsten Start.
        # ALT: "latest": "1.2.31",   # LIVE 2026-09-22, dieselbe Play-Mail wie android (ein Release,
        # eine applicationId, beide Spuren). Begruendung und Belege stehen bei "android".
        # ALT: "latest": "1.2.30",   # LIVE 2026-09-21, dieselbe Play-Mail wie android (Release erstellt
        # 18.09. 05:38 GMT) — eine Mail deckt immer beide Spuren ab. Beleg und der Hinweis, dass
        # der Roll-out noch nicht im Feld sichtbar ist, stehen bei "android".
        # ALT: "latest": "1.2.29",   # LIVE 2026-09-16, dieselbe Play-Mail wie android (Release erstellt
        # 13.09. 06:55 GMT). Im Feld belegt: zwei Tokens mit `app_version 1.2.29`, zuletzt am
        # 16.09. um 05:56. Inhalt u. a. der Puls-Alarm und — von einem Nutzer gemeldet — das (Fall 2026-08-09-a)
        # deutsche „laeuft" in der Sessionliste, das nun endlich uebersetzt drausssen ist.
        # Vorher 1.2.28, LIVE 2026-09-13, dieselbe Play-Mail wie android (Release erstellt
        # 10.09. 08:09 GMT). Im Feld belegt: drei Tokens mit `app_version 1.2.28`, zuletzt am
        # 13.09. 07:13. 1.2.27 war der ABGELEHNTE Stand und existiert im Feld nur einmal — das
        # war der Play-Pruefer am 10.09.
        # Vorher 1.2.25, LIVE 2026-09-07, dieselbe Play-Mail wie android. Zusaetzlich
        # im Feld belegt, nicht nur geglaubt: Fahrer B wechselte am 05.09. von 1.2.24 auf
        # `app_version 1.2.25` — Pixel Watch 2, fremdes Geraet, nicht Jans Emulator. Also war
        # der Wear-Track schon VOR der Mail draussen (er hat eine eigene Pruefung, s. TODO).
        # ACHTUNG bei solchen Belegen: fuer PHONE geht das nicht, weil iOS und Android-Handy
        # BEIDE `1.1.x` zaehlen — `sessions.app_version` unterscheidet sie nicht. 1.2.x ist
        # dagegen eindeutig Wear. Die Play-Store-Seite nennt die Version nicht mehr, ein
        # itunes-artiges Nachschlagen gibt es fuer Play nicht.
        # hier sogar direkt belegt: zwei Uhren im Feld melden am 02.09. schon `app_version 1.2.24`.
        # Zusaetzlich zur Phone-Liste bringt die Uhr: Always-on-Ansicht, BACK wird waehrend der
        # Aufnahme verschluckt, `expected_chunks`, Live-Distanz ohne Zuwachs im Stand, gesaeuberter
        # Max-Speed, Lauf-Zusammenfuehrung. Vorher 1.2.23, live seit 25.08.
        "min_supported": "",
        "store_url": "https://play.google.com/store/apps/details?id=org.pumpfoil.app",
    },
    "apple": {
        # Die Watch-App steckt IM iOS-Bundle und traegt dieselbe MARKETING_VERSION (project.yml).
        "latest": "1.1.76",   # FREIGEGEBEN 2026-12-29 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.75",   # FREIGEGEBEN 2026-12-28 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.74",   # FREIGEGEBEN 2026-12-26 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.73",   # FREIGEGEBEN 2026-12-22 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.72",   # FREIGEGEBEN 2026-12-19 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.71",   # FREIGEGEBEN 2026-12-08 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.70",   # FREIGEGEBEN 2026-12-02 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.69",   # FREIGEGEBEN 2026-11-26 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.68",   # FREIGEGEBEN 2026-11-20 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.67",   # FREIGEGEBEN 2026-11-17 — dieselbe Einreichung wie "ios" (ein Bundle; Watch unveraendert).
        # ALT: "latest": "1.1.66",   # FREIGEGEBEN 2026-11-12 — dieselbe Einreichung wie "ios" (ein Bundle; GPS-Luecke am Lauf-Ende).
        # ALT: "latest": "1.1.65",   # FREIGEGEBEN 2026-11-11 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.64",   # FREIGEGEBEN 2026-11-11 — dieselbe Einreichung wie "ios" (ein Bundle; V-max wie der Server).
        # ALT: "latest": "1.1.62",   # FREIGEGEBEN 2026-11-07 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.61",   # FREIGEGEBEN 2026-11-07 — dieselbe Einreichung wie "ios" (ein Bundle; Store nennt sie 1.0.61).
        # ALT: "latest": "1.1.60",   # FREIGEGEBEN 2026-11-06 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.59",   # FREIGEGEBEN 2026-11-05 — dieselbe Einreichung wie "ios" (ein Bundle; Watch: Wassersperre edbd65ca).
        # ALT: "latest": "1.1.58",   # FREIGEGEBEN 2026-10-29 — dieselbe Einreichung wie "ios" (ein Bundle; Watch-Code unveraendert seit 1.1.57).
        # ALT: "latest": "1.1.57",   # FREIGEGEBEN 2026-10-26 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.56",   # FREIGEGEBEN 2026-10-24 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.55",   # FREIGEGEBEN 2026-10-23 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.54",   # FREIGEGEBEN 2026-10-23 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.53",   # FREIGEGEBEN 2026-10-22 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.52",   # FREIGEGEBEN 2026-10-20 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.51",   # FREIGEGEBEN 2026-10-19 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.50",   # FREIGEGEBEN 2026-10-16 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.49",   # FREIGEGEBEN 2026-10-15 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.48",   # FREIGEGEBEN 2026-10-14 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.47",   # FREIGEGEBEN 2026-10-13 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.46",   # FREIGEGEBEN 2026-10-12 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.45",   # FREIGEGEBEN 2026-10-09 abends — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.44",   # FREIGEGEBEN 2026-10-09 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.43",   # FREIGEGEBEN 2026-10-08 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.41",   # FREIGEGEBEN 2026-10-01 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.40",   # FREIGEGEBEN 2026-09-29 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.39",   # FREIGEGEBEN 2026-09-29 — dieselbe Einreichung wie "ios" (ein Bundle).
        # ALT: "latest": "1.1.38",   # FREIGEGEBEN 2026-09-26 — dieselbe Einreichung wie "ios" (ein Bundle,
        # dieselbe MARKETING_VERSION), Beleg s. dort. Fuer die WATCH-App bringt 1.1.38: Pause neben
        # Verwerfen, Stop allein; Pausen-Seiten mit „Pausiert" auf jeder Seite; zwischen den Laeufen
        # der ganze Off-Foil-Satz statt der alten Uebersicht.
        # ALT: "latest": "1.1.37",   # FREIGEGEBEN 2026-09-25 — dieselbe Einreichung wie "ios" (ein Bundle,
        # dieselbe MARKETING_VERSION in project.yml). Beleg s. dort. Fuer die WATCH-App bringt
        # 1.1.37: eine Aufnahme laesst sich pausieren, das schon Aufgezeichnete geht dabei hoch,
        # und Profil-Aenderungen kommen direkt nach dem Upload an statt erst beim naechsten Start.
        # ALT: "latest": "1.1.36",   # FREIGEGEBEN 2026-09-21 — dieselbe Einreichung wie "ios" (ein Bundle,
        # dieselbe MARKETING_VERSION in project.yml). Beleg s. dort.
        # ALT: "latest": "1.1.35",   # FREIGEGEBEN 2026-09-20 — dieselbe Einreichung wie "ios" (ein Bundle,
        # eine MARKETING_VERSION). Fuer die WATCH-App bringt 1.1.35: die Apple Watch vibriert bei
        # den neuen Marken nach Strecke und Zeit im Lauf, die im Profil eingestellt werden.
        # ALT: "latest": "1.1.34",   # FREIGEGEBEN 2026-09-19 — dieselbe Einreichung wie "ios" (ein Bundle,
        # eine MARKETING_VERSION). Fuer die WATCH-App bringt 1.1.34: Foil und Alarm-Schwellen sind
        # entkoppelt — feste Grenzen im Profil liessen die Uhr „kein Foil" anzeigen.
        # ALT: "latest": "1.1.33",   # FREIGEGEBEN 2026-09-12 — dieselbe Einreichung wie "ios" (ein Bundle,
        # eine MARKETING_VERSION), zweite Apple-Mail, an der Store-API gegengeprueft.
        # Fuer die WATCH-App bringt 1.1.32 den PULS-ALARM: die Uhr vibriert oberhalb eines selbst
        # gesetzten Pulses, mit eigenem Muster und einstellbarem Wiederholabstand.
        # Vorher 1.1.31, freigegeben 2026-09-08 — dieselbe Einreichung wie "ios" (ein Bundle,
        # eine MARKETING_VERSION), zweite Apple-Mail. Fuer die WATCH-App bringt 1.1.31 die
        # Modellmeldung: bis dahin sah jede Apple Watch fuer uns gleich aus, jetzt steht in
        # `sessions.device_model`, welches Modell aufgenommen hat (Simulator-Aufnahmen melden sich
        # als „Simulator“). Vorher 1.1.30, live seit 05.09. — dieselbe Einreichung wie "ios",
        # gegengeprueft an der Produktseite ("Version 1.1.30", Apple Watch in der Kompatibilitaet).
        # Fuer die WATCH-App bringt 1.1.30: kein veralteter Puls mehr in den Messpunkten (die Uhr
        # schrieb bisher den letzten bekannten Wert in JEDEN GPS-Punkt, was Laeufe faelschlich als
        # "nicht aus eigener Kraft" aussortieren liess).
        # Vorher 1.1.29, live seit 03.09. — dieselbe Einreichung wie "ios",
        # die Watch-App steckt ja im selben Bundle. NICHT auf die Freigabe-Mail allein verlassen
        # ("ready for distribution" heisst freigegeben, nicht zwingend schon ausgeliefert):
        # gegengeprueft an der STORE-SEITE (apps.apple.com/de + /us zeigen "Version 1.1.27").
        # Die lookup-API hing hier 50 Minuten nach — s. die ausfuehrliche Notiz bei "ios".
        # Fuer die WATCH-App bringt 1.1.27: nl/fi/cs neu, alle 17 Sprachen vollstaendig.
        # (Bis 31.08. stand hier noch der Pruefbericht zu 1.1.25 — der Kommentar widersprach
        # damit dem eigenen Wert. Beim Bump IMMER beide Zeilen mitziehen.)
        # Inhalt: Lauf-Tabelle waagerecht scrollbar mit allen 13 Spalten, Vergleich je LAUF mit 15
        # Kennzahlen, Vollbild-Karte im Session-Detail, Schalter fuer Chat-Benachrichtigungen
        # (der zuvor beim Speichern still die Web-Einstellung geloescht hat), Trainingskurve.
        # Vorher 1.1.22, live seit 13.08.
        "min_supported": "",
        "store_url": "https://apps.apple.com/app/pumpfoil/id6783975714",
    },
    "zepp": {
        # FREIGEGEBEN 2026-08-24 (Mail: "The application Pumpfoil (1.0.6) you submitted has been
        # approved and added to the ZEPP app store"). Die Nummer kommt AUS DER MAIL, nicht aus dem
        # Repo — bei 1.0.3 am 31.07. nannte die Mail die Version VOR dem Release-Bump. 1.0.5 gab es
        # nie im Store: abgelehnt am 18.08. (Nickname „zepp" + eckige Vorschaubilder), 1.0.6 ist
        # der Nachfolger. Vorher 1.0.4, live seit 06.08.
        # store_url bleibt LEER, und das aendert sich nicht mehr: fuer die Pumpfoil-App im
        # Zepp-Store existiert keine Web-Adresse (Jan, 07.08.) — man kommt nur ueber die
        # Zepp-Handy-App dran, die auf /uhr verlinkt ist (ZeppAppBadges -> App Store / Play).
        "latest": "1.0.19",  # FREIGEGEBEN 2026-12-25 (Zepp-Mail „The application Pumpfoil (1.0.19) you submitted has been approved and added to the ZEPP app store", Jans Meldung; eingereicht 23.12., zwei Tage). Changelog: drei Punkte zepp 1.0.19 + Ereignis.
        # ALT: "latest": "1.0.18",  # FREIGEGEBEN 2026-11-25 (Zepp-Mail „The application Pumpfoil (1.0.18) you submitted has been approved and added to the ZEPP app store", Jans Meldung; eingereicht 24.11., ein Tag). Changelog: Sammel-Upload-Punkt zepp 1.0.18 + Ereignis.
        # ALT: "latest": "1.0.17",  # FREIGEGEBEN 2026-11-23 (Zepp-Mail „The application Pumpfoil (1.0.17) you submitted has been approved and added to the ZEPP app store", Jans Meldung; eingereicht 20.11., drei Tage). Changelog: GPS-Neustart-Punkt zepp 1.0.17 + Ereignis.
        # ALT: "latest": "1.0.16",  # FREIGEGEBEN 2026-11-20 (Zepp-Mail „The application Pumpfoil (1.0.16) you submitted has been approved and added to the ZEPP app store", Jans Meldung; eingereicht 13.11., sieben Tage). Changelog: 1028 (GPS-Luecke) um zepp 1.0.16 ergaenzt, Ereignis.
        # ALT: "latest": "1.0.15",  # FREIGEGEBEN 2026-11-11 (Zepp-Mail „The application Pumpfoil (1.0.15) you submitted has been approved and added to the ZEPP app store", Jans Meldung; eingereicht 10.11., ein Tag). Changelog: 2 neue Punkte zepp 1.0.15 + 990 (V-max) um zepp ergaenzt, Ereignis.
        # ALT: "latest": "1.0.14",  # FREIGEGEBEN 2026-10-22 (Zepp-Mail „The application Pumpfoil (1.0.14) you submitted has been approved", Jans Meldung; eingereicht 18.10., vier Tage). Changelog: 596/597/598/628 + zepp, Ereignis.
        # ALT: "latest": "1.0.13",  # FREIGEGEBEN 2026-10-10 (Zepp-Mail „The application Pumpfoil (1.0.13) you submitted has been approved", Jans Meldung; eingereicht 01.10., neun Tage).
        # ALT: "latest": "1.0.12",  # FREIGEGEBEN 2026-09-30 (Zepp-Mail: „The application Pumpfoil
        # (1.0.12) you submitted has been approved and added to the ZEPP app store", Jans Meldung).
        # Eingereicht 24.09. — sechs Tage. Inhalt: Vibration an Strecken-/Zeitmarken, Bildschirm
        # bleibt an, Pause mit Teil-Upload, Verwerfen, viel vollstaendigere Spur, Einstellungen
        # ohne Handy, Grund bei ausgegrautem Start / fehlgeschlagenem Pairing-Code.
        # ALT: "latest": "1.0.11",  # FREIGEGEBEN 2026-09-21 (Zepp-Mail: „The application Pumpfoil
        # (1.0.11) you submitted has been approved and added to the ZEPP app store"). Nummer AUS
        # DER MAIL, wie es die Regel verlangt. Eingereicht 19.09. — also ZWEI TAGE, und damit die
        # schnellste Zepp-Runde bisher; davor lagen 1.0.9 und 1.0.10 dreimal in Folge an den
        # Store-Vorschaubildern fest, 1.0.10 wurde am 19.09. zurueckgezogen und mit korrigierten
        # Bildern als 1.0.11 neu eingereicht.
        # DAS IST DIE WICHTIGE: hier stecken die beiden Fehler drin, an denen die Amazfit-Uhren
        # bisher praktisch unbrauchbar waren — ein Tastendruck beendete die laufende Aufnahme,
        # und lange Uploads starben an „Out of Memory", weil die ganze Aufnahme beim Senden im
        # Speicher lag. Dazu Puls-Alarm, Alarmmuster, Sparmodus/GPS-only und die Anzeige der
        # Tastensperre.
        # ALT: "latest": "1.0.8",   # FREIGEGEBEN 2026-09-12 (Zepp-Mail: „The application Pumpfoil (1.0.8)
        # you submitted has been approved and added to the ZEPP app store"). Eingereicht 10.09.
        # 11:19, also zwei Tage Pruefung — nach ZWEI Ablehnungen von 1.0.7, beide Male nur wegen
        # der Store-Vorschaubilder. Die korrigierten eckigen Bilder gingen mit 1.0.8 mit.
        # Inhalt (zusammengefuehrt aus 1.0.7 + 1.0.8, von 1.0.7 ist nie etwas erschienen):
        # Wertegrafiken auf der Uhr, Puls- und Geschwindigkeitszonen in den Profilfarben,
        # Touch-Sperre wieder per Finger, einzeilige Upload-Meldung, Aufnahme per einfachem
        # Druck beenden, bereinigte Hoechstgeschwindigkeit, Lauferkennung wie auf dem Server,
        # Niederlaendisch/Finnisch/Tschechisch/Polnisch.
        # Vorher 1.0.6, live seit 24.08.
        "min_supported": "",
        # Zepp-Store-Adresse ist mir nicht bekannt (die App ist im Zepp-Telefon-Store, nicht im Web).
        # Leer lassen statt raten — der Hinweis auf der Uhr braucht keinen Link.
        "store_url": "",
    },
    # HUAWEI: drei Linien, je eigene Versionsnummer und eigener Schluessel (Jan, 13.10.2026: „die
    # versionsnummern werden ja auch auseinanderlaufen bei Huawei, also vielleicht direkt richtig
    # benennen und getrennt behandeln wie andere plattformen"). Alle drei sind EIN Bundle
    # (org.pumpfoil.huawei, AppGallery-App 6917618548983879423) mit je einem Paket pro Geraeteklasse.
    # Die Watch 5 schickt `p=huawei` (1.0.2 ist so eingereicht) -> devices._plat_fuer_hinweis
    # bildet das auf "huawei-watch5" ab. `latest` erst bei bestaetigter Freigabe setzen.
    "huawei-watch5": {      # watch-huawei/arkts, HarmonyOS 5/6, laedt selbst hoch (seit 1.0.2)
        "latest": "1.0.6",  # FREIGEGEBEN 2026-11-18 (Jans Meldung, AppGallery-Mail: Einreichung 13.11. 23:30:56 Pekinger Zeit
        # approved and released). 1.0.5 am 12.11. freigegeben (Einreichung 10.11. 19:28:02 Pekinger Zeit). 1.0.4 am 09.11. freigegeben (Einreichung 04.11. 17:42:06 Pekinger Zeit). 1.0.3 am 04.11. als erste Huawei-Fassung freigegeben; davor 1.0.2 abgelehnt 22.10./28.10.,
        # 1.0.3 abgelehnt 02.11.
        "min_supported": "",
        # Ueber den Paketnamen (von Jan im Browser bestaetigt 04.11.); die Form /app/C<App-ID> zeigte NICHTS.
        "store_url": "https://appgallery.huawei.com/app/detail?id=org.pumpfoil.huawei",
    },
    # Android-Handy-App in der Huawei AppGallery (Jan 08.12.2026: „im Changelog eine eigene Section … getrenntes In Review
    # und Released"). Gleicher Code wie Play (docs/ANDROID-STORES.md), eigene Einreichung und eigener Freigabe-Stand.
    "android-appgallery": {
        "latest": "1.1.57",  # FREIGEGEBEN 2026-12-29: AppGallery-Mail „approved … successfully released" (Jans Meldung), Code 72, eingereicht 23.12. ohne Festland-China.
        # ALT: "latest": "1.1.53",  # FREIGEGEBEN 2026-12-16: AppGallery-Mail „approved … successfully released" (Jans Meldung), Code 68,
        # Einreichung vom 14.12. ohne Festland-China. Erste AppGallery-Fassung der Handy-App.
        "min_supported": "",
        "store_url": "https://appgallery.huawei.com/app/detail?id=org.pumpfoil.app",  # Muster wie Watch 5 (ueber den Paketnamen)
    },
    "huawei-gt": {          # watch-huawei/lite: Watch GT / Fit / D (LiteOS), braucht Wear Engine
        "latest": "",
        "min_supported": "",
        "store_url": "",
    },
    "huawei-watch34": {     # watch-huawei/wearable: Watch 3 / 4 (JS-FA), ruht
        "latest": "",
        "min_supported": "",
        "store_url": "",
    },
    # SuuntoPlus-App (watch-suunto/): die Uhr fragt ueber die Handy-Bruecke `config-kompakt?p=suunto`
    # (devices._plat_fuer_hinweis -> "suunto"). Ohne Bruecke sieht sie keinen Update-Hinweis.
    "suunto": {
        "latest": "",       # 1.00 eingereicht 17.10.2026, s. IN_REVIEW — erst bei der Freigabe setzen
        "min_supported": "",
        "store_url": "",
    },
}


# --------------------------------------------------------------------------------------
# Release-Stand fuer die oeffentliche Changelog-Seite
#
# Auf /changelog steht ganz oben eine kleine Tabelle: was ist LIVE, was liegt gerade im
# Review, was kommt mit dem naechsten Release. Die Live-Spalte kommt automatisch aus
# `_APP_META` oben — das ist dieselbe Zahl, die auch der Update-Hinweis in den Apps nutzt,
# damit die Seite gar nicht erst auseinanderlaufen KANN.
#
# Die beiden anderen Spalten stehen hier und muessen von Hand gepflegt werden. Jan,
# 05.09.2026: „ab jetzt fortlaufend aktualisieren, wenn wir neue Releases in Pruefung
# geben, das Changelog erweitern oder eingereichte Releases freigegeben werden."
#
# VIER ANLAESSE, DIESE LISTEN ANZUFASSEN:
#   1. Etwas EINGEREICHT  -> Eintrag von NAECHSTES nach IN_REVIEW verschieben.
#   2. Etwas FREIGEGEBEN  -> `_APP_META[...]["latest"] setzen (erst wenn der Store es
#                            wirklich ausliefert!) UND den IN_REVIEW-Eintrag entfernen.
#   3. Etwas ABGELEHNT    -> Eintrag von IN_REVIEW nach ABGELEHNT verschieben, mit der
#                            abgelehnten Nummer. Die PUNKTE wandern mit der Fassung weiter, die
#                            den Inhalt dann traegt (also nach NAECHSTES) — sonst stehen sie
#                            zweimal in der Tabelle. Die Zeile RAEUMT SICH SELBST WEG, sobald ein
#                            Nachfolger live ist (s. `_noch_offen`) — also nicht von Hand loeschen.
#   4. Etwas GEBAUT, das auf eine laufende Pruefung wartet -> nach NAECHSTES.
# Bleibt eine Liste leer, blendet die Seite den ganzen Abschnitt aus.
#
# Warum es ABGELEHNT ueberhaupt gibt (Jan, 10.09.2026): „da kann als status bei der 1.0.7 einfach
# 'rejected' stehen bleiben, und die 1.0.8 dann als in review dazukommen sobald ich die eingereicht
# habe". Ohne diesen Zustand musste eine Ablehnung entweder verschwiegen werden (dann steht auf der
# Seite weiter „under review", was nicht stimmt) oder die Zeile verschwand ganz — und damit die
# Erklaerung, warum die Nutzer die angekuendigten Punkte immer noch nicht haben.
# EINGEREICHT heisst HOCHGELADEN. Nicht „gebaut", nicht „gebumpt", nicht „liegt bei Jan bereit":
# am 10.09. stand hier fuer Wear schon „resubmitted 10 September", waehrend Jan den Fix noch nicht
# einmal gepullt hatte. Bis zu seiner Meldung gehoert so etwas nach NAECHSTES.
#
# DIE STATUSZEILE WIRD ERZEUGT, NICHT GESCHRIEBEN (seit 13.09.2026, s. `_note`). Ein Eintrag
# traegt nur noch die Angaben, die sich nicht ableiten lassen:
#     IN_REVIEW  -> "eingereicht": "2026-09-13"        -> „submitted 13 September, waiting for X"
#     NAECHSTES  -> nichts                             -> „current development"
#                   (bewusst OHNE Aussage zum Bauzustand, s. `_note`)
#     ABGELEHNT  -> "abgelehnt" + "grund"              -> „not approved on 10 September: …"
# Wer prueft, steht in `PRUEFER`. Ein `note`-Feld von Hand gibt es hier NICHT mehr — genau das
# hatte am 13.09. dazu gefuehrt, dass unter der Ueberschrift „Being reviewed" die Zeile „built,
# waiting to be uploaded" stand: der Eintrag war verschoben, der Satz nicht. Jetzt genuegt das
# Verschieben.
# Der erzeugte Satz bleibt, was er war: kurz, englisch, fuer Nutzer — keine internen Begriffe,
# keine Build-Codes, kein Jargon (dieselbe Regel wie fuer die Changelog-Texte).
# Handy und Uhr sind EINE Einreichung: Android Phone und Wear OS teilen sich die
# `applicationId` (Play schickt eine einzige Mail fuer beide Spuren), iPhone und Apple Watch
# stecken im selben Bundle mit einer `MARKETING_VERSION`.
#
# HARTE REGEL (Jan, 10.09.2026): Play und Wear gehen IMMER gleichzeitig und zusammen raus — auch
# wenn es an einer der beiden Seiten GAR KEINE Aenderung gab. „das hatte ich nur einmal getrennt
# eingereicht und das wurde abgewiesen … jedenfalls wollen wir das in zukunft immer zusammen machen,
# auch wenn es keine aenderungen an app oder wear gab." Die Nummern laufen im Gleichschritt: beide
# bumpen, beide bauen, beide in EINER Runde hochladen — selbst wenn eine Seite byteweise der
# freigegebenen Fassung entspricht (so am 10.09.: der Fix betraf Wear, Phone bekam 1.1.28/42 mit).
# Wer prueft. Das ist der EINZIGE Teil des Review-Satzes, der nicht aus dem Zustand folgt —
# alles andere (das Wort „submitted", das Datum, „waiting for") wird erzeugt, s. `_note`.
PRUEFER = {
    "iPhone + Apple Watch": "Apple",
    "Android phone + Wear OS": "Google",
    # Phone und Wear stehen seit 1.1.33/1.2.33 als ZWEI Eintraege da (je eigene Punkte). Fehlte
    # ein Name hier, warf `_note` einen KeyError und /api/app/releases antwortete 500 — die
    # ganze Tabelle auf /changelog verschwand (26.09.2026). tests/test_releases.py prueft jetzt
    # jeden Namen in IN_REVIEW/NAECHSTES gegen diese Liste.
    "Android phone": "Google",
    "Android phone (AppGallery)": "Huawei AppGallery",
    "Wear OS": "Google",
    "Amazfit": "the Zepp store",
    "Garmin": "the Connect IQ store",
    # Seit 13.10.2026 drei Huawei-Linien getrennt (Jan: „in der release-tabelle am besten trennen
    # zwischen den 3 Huawei Versionen, und offen dazuschreiben welche spaeter kommen").
    "Huawei Watch 5": "Huawei AppGallery",
    "Huawei Watch GT / Fit / D": "Huawei AppGallery",
    "Huawei Watch 3 / 4": "Huawei AppGallery",
    # SuuntoPlus-App (watch-suunto/, docs/SUUNTO.md), seit 17.10.2026 unter coming next.
    "Suunto": "the SuuntoPlus store",
    # Kontoverknuepfung, keine Store-App (05.11.2026).
    "Garmin Connect": "Garmin",
}


def _datum(iso: str) -> str:
    """„2026-09-13" -> „13 September". Mit Jahr, sobald es nicht das laufende ist — sonst stuende
    im Januar „submitted 13 September" ohne erkennbar zu sein, dass das vier Monate her ist."""
    from datetime import date
    d = date.fromisoformat(iso)
    heute = date.today()
    return f"{d.day} {d.strftime('%B')}" + (f" {d.year}" if d.year != heute.year else "")


def _note(e: dict, zustand: str) -> str:
    """Die Statuszeile fuer /changelog — ERZEUGT, nicht von Hand geschrieben.

    WARUM (Jan, 13.09.2026): „kann die spalte im abschnitt 'being reviewed' nicht komplett
    automatisch aus den metadaten erzeugt werden? dann muessen wir da nie was von hand machen."
    Anlass war ein Widerspruch auf der oeffentlichen Seite: unter der Ueberschrift „Being
    reviewed" stand woertlich „built, waiting to be uploaded". Beim Verschieben nach IN_REVIEW
    war der Eintrag umgehaengt, der Satz aber stehen geblieben.

    Jetzt folgt der Satz aus der LISTE, in der ein Eintrag steht. Ein solcher Widerspruch ist
    damit nicht mehr formulierbar — verschieben genuegt, und die Zeile stimmt.

    Von Hand bleiben nur die Angaben, die sich nicht ableiten lassen: das Datum (`eingereicht`
    bzw. `abgelehnt`) und der Ablehnungsgrund (`grund`). NAECHSTES traegt gar nichts mehr —
    dort steht immer „current development".
    """
    if zustand == "review":
        # Zwischen „durchgewunken" und „im Store" liegt bei Apple und Google noch ein Schritt:
        # die Fassung ist freigegeben, wird aber erst ausgeliefert. „waiting for Apple" waere ab
        # der Freigabe falsch, „live" waere zu frueh — `_APP_META` wird erst gesetzt, wenn der
        # Store es wirklich ausliefert (Regel vom 10.08.2026). Dafuer dieser dritte Zustand.
        if e.get("freigegeben"):
            return f"approved {_datum(e['freigegeben'])}, appearing in the store shortly"
        return f"submitted {_datum(e['eingereicht'])}, waiting for {PRUEFER.get(e['name'], 'the store')}"
    if zustand == "next":
        # Schlicht „current development" — KEINE Aussage darueber, ob schon gebaut oder
        # hochladefertig. Jan, 19.09.2026: „das wird released wenn ich denke das es ein release
        # wuerdig ist, einfach 'current development'." Vorher stand hier ein Dreiklang aus
        # „built, waiting to be uploaded" / „built, waiting for X to clear review first" /
        # „finished, waiting to be built and uploaded". Alle drei behaupteten etwas ueber den
        # Bauzustand, das entweder niemanden interessiert oder falsch war — am 18.09. stand
        # „built" an einer Fassung, die niemand gebaut hatte. Eine Zeile, die nichts behauptet,
        # kann auch nicht falsch werden.
        # Ausnahme `spaeter`: Linien, an denen gerade NICHT gearbeitet wird, sagen das offen
        # (Huawei GT/Fit/D wartet auf eine Huawei-Freigabe, Watch 3/4 ruht). „current development"
        # waere dort falsch (Jan, 13.10.2026).
        return e.get("spaeter") or "current development"
    if zustand == "rejected":
        satz = f"not approved on {_datum(e['abgelehnt'])}"
        return f"{satz}: {e['grund']}" if e.get("grund") else satz
    return ""


def _mit_note(liste: list[dict], zustand: str) -> list[dict]:
    """Eintraege fuer die Ausgabe, jeder mit erzeugter `note`. Das Original bleibt unberuehrt."""
    return [{**e, "note": _note(e, zustand)} for e in liste]


GRUPPEN = [
    (("ios", "apple"), "iPhone + Apple Watch"),
    (("android", "wear"), "Android phone + Wear OS"),
    (("android-appgallery",), "Android phone (AppGallery)"),
    (("garmin",), "Garmin"),
    (("zepp",), "Amazfit"),
    (("huawei-watch5",), "Huawei Watch 5"),
    (("huawei-gt",), "Huawei Watch GT / Fit / D"),
    (("huawei-watch34",), "Huawei Watch 3 / 4"),    (("suunto",), "Suunto"),
]

# Anzeigename je EINZELNER Plattform — fuer die Marke an einem Changelog-Punkt. Anders als
# `GRUPPEN` (dort teilen sich Handy und Uhr eine Einreichung) muss hier jede fuer sich stehen:
# ein Punkt kann die Uhr betreffen und das Handy nicht. Jan, 11.09.2026: „im changelog ist nicht
# ersichtlich das sich die letzten changes auf garmin beziehen" — genau das behebt die Marke.
PLATTFORM_NAMEN = {
    "garmin": "Garmin",
    "zepp": "Amazfit",
    "wear": "Wear OS",
    "android": "Android",
    "android-appgallery": "Android (AppGallery)",
    "ios": "iPhone + Apple Watch",
    # Apple Watch und iPhone stecken in EINEM Bundle mit einer MARKETING_VERSION, deshalb derselbe
    # Name. Ohne diesen Eintrag fiel `PLATTFORM_NAMEN.get(k, k)` auf den rohen Schluessel zurueck
    # und auf /changelog stand als Marke woertlich „apple" (so bei den beiden Punkten vom 08.09.).
    "apple": "iPhone + Apple Watch",
    "huawei-watch5": "Huawei Watch 5",
    "huawei-gt": "Huawei Watch GT / Fit / D",
    "huawei-watch34": "Huawei Watch 3 / 4",    "suunto": "Suunto",
}

# `items` sind die Aenderungen der jeweiligen Fassung — schon so formuliert, wie sie spaeter
# im Changelog stehen sollen. Das ist der Zweck (Jan, 05.09.): was eingereicht ist, steht
# heute NIRGENDS, bis es veroeffentlicht wird. Bei der Freigabe wandern die Zeilen unveraendert
# nach `Changelog.tsx` — abschreiben, nicht neu erfinden.
# Abgelehnt: der Store hat die Fassung geprueft und NICHT freigegeben. Die Zeile bleibt stehen,
# bis der Nachfolger freigegeben ist — sie ist die Erklaerung dafuer, warum die angekuendigten
# Punkte noch nicht bei den Nutzern sind. KEINE `items` hier: der Inhalt haengt an der Fassung, die
# ihn dann wirklich ausliefert, und steht deshalb unter NAECHSTES (sonst zweimal in der Tabelle).
# `note` bleibt sachlich und ohne Schuldzuweisung — die Seite ist oeffentlich.
# Bekannte Probleme, die JETZT Nutzer treffen — die Warnbox ganz oben auf /changelog.
#
# Jans Auftrag (18.09.2026): „wir sollten im changelog ganz oben noch eine kleine warnbox ueber
# aktuelle bekannte probleme anzeigen, aktuell vor allem das amazfit nicht funktioniert und wir
# sehnlichst auf die naechste freigabe seit datum der ersten einreichung nach dem zuletzt
# akzeptierten release."
#
# WARUM ES DIE TABELLE DARUEBER NICHT SCHON LEISTET: sie sagt, welche Fassung wo steht — aber
# nicht, dass die live stehende KAPUTT ist. Ein Amazfit-Nutzer liest dort „Amazfit 1.0.8" und
# haelt das fuer den normalen Betrieb, waehrend ihm jede zweite Aufnahme abbricht.
#
# `seit` ist BEWUSST NICHT das Datum der laufenden Einreichung, sondern das der ERSTEN nach der
# letzten Freigabe. Sonst wuerde die Wartezeit bei jeder Ablehnung auf null springen und genau
# das verschweigen, was weh tut: fuer Amazfit steht dort der 13.09. (1.0.10), obwohl inzwischen
# 1.0.11 im Review liegt — gewartet wird seit dem 13., nicht seit dem 18.
#
# Ein Eintrag verschwindet, sobald das Problem behoben AUSGELIEFERT ist — also beim Setzen von
# `_APP_META[...]["latest"]`, nicht schon bei der Einreichung.
# LEER = die Warnbox erscheint gar nicht. Das ist der Normalzustand, kein vergessener Eintrag.
#
# Zuletzt drin: Amazfit, vom 18.09. bis zum 21.09.2026 — Aufnahmen brachen bei einem Tastendruck
# ab und lange Uploads starben an „Out of Memory". Beides ist mit 1.0.11 ausgeliefert, damit ist
# der Eintrag nach der eigenen Regel oben faellig gewesen (er geht beim Setzen von `latest`, nicht
# schon bei der Einreichung). Gewartet wurde 8 Tage, gerechnet ab der ersten Einreichung nach der
# letzten Freigabe (13.09., 1.0.10) — nicht ab der Einreichung von 1.0.11.
BEKANNTE_PROBLEME: list[dict] = []


ABGELEHNT: list[dict] = [
    {"name": "Android phone (AppGallery)", "version": "1.1.53",
     # AppGallery-Mail (Jans Meldung 14.12.2026): Einreichung 2026-12-08 16:03:56 „rejected" (App-ID 119274989); Pruefbericht
     # (reportId 72b08b33…, Jan hat den Inhalt reingereicht). Erste Einreichung der Handy-App. Alles Vorgaben fuer Festland-China
     # (Freigabe lief auf 200 Laender inkl. CN): Regel 4.8 Land -> „Country/Region" (Taiwan/Macau/Hongkong in Nationality),
     # 7.1 Datenschutz auf Chinesisch, 7.5 Datenschutz-Hinweis beim ersten Start/Login, Chat -> Security Assessment Report
     # (Internet Security Service Management Platform, setzt CN-Firma voraus).
     "abgelehnt": "2026-12-14",
     "grund": "the review applied the rules for mainland China; we are adjusting the release regions and resubmitting"},
    {"name": "Android phone + Wear OS", "version": "1.1.52 / 1.2.52",
     # Google Play, 08.12.2026 07:34 (Jans Meldung): erneut „Watch shapes" (Version code 1063, IN_APP_EXPERIENCE-2308.png): auf der
     # runden Uhr ragten auf der Aktionsseite (Pause/Verwerfen uebereinander) der untere Knopf und die Seitenpunkte ueber den Rand.
     # 1.1.50 / 1.2.50 war am 02.12. aus demselben Grund abgelehnt (anderer Bildschirm). Fix afd35d577 -> 1.1.53 / 1.2.53.
     "abgelehnt": "2026-12-08",
     "grund": "on round watches the pause and discard buttons and the page dots reached past the screen edge; fixed for the next version"},
    {"name": "Huawei Watch GT / Fit / D", "version": "1.0.11",
     # AppGallery-Mail 23.12.2026 (Jans Meldung): Einreichung 2026-12-17 17:48:11 „rejected"; Pruefbericht (reportId
     # 436cd612…): 1) Login in der Handy-App „connection closed", Testvideo der Kopplung (rund + eckig) verlangt; 2) Krone
     # „opposite" + „slow". 1.0.12 behebt die im Emulator belegten Ursachen (Signatur der AppGallery-App, Krone, Leinwand), s. docs/TODO.md. 1.0.10 war am 17.12. (Krone „opposite" + traege, D3/GT Runner 2),
     # 1.0.9 am 07.12. (Krone „opposite", GT 6/Fit 5), 1.0.8 am 01.12., 1.0.7 am 26.11. abgelehnt.
     "abgelehnt": "2026-12-23",
     "grund": "the reviewers could not sign in to the phone app, asked for a video of the pairing and found the crown turning the "
              "wrong way; we are working on the next version"},
    # Huawei Watch 5 1.0.3 (abgelehnt 02.11.: Krone falsch herum, Rechtswischen) am 04.11. FREIGEGEBEN -> raus.
    {"name": "Android phone + Wear OS", "version": "1.1.40 / 1.2.40",
     # Google, 09.10.2026 (Jans Meldung): „Wear app functionality not working as described …
     # Your app crashed when testing", Version code 1050. Im Wear-Emulator mit dem R8-Release-Build
     # nachgestellt: Absturz beim Aufnahmestart, sobald alle Berechtigungen erteilt sind —
     # protobuf-lite in Health Services fand die von R8 umbenannten Felder nicht
     # („Field name_ for DataProto$DataType not found"). Debug-Build war nie betroffen. Behoben
     # mit einer Keep-Regel in wear/proguard-rules.pro; Release-Build danach im Emulator mit und ohne
     # Berechtigungen bis Stopp durchgefahren.
     "abgelehnt": "2026-10-09",
     "grund": "the watch app crashed when a recording started; the cause is found and fixed for "
              "the next version"},
    {"name": "Android phone + Wear OS", "version": "1.1.27 / 1.2.27",
     # Google, 10.09.2026, Wear App Quality Guidelines / „Wear font size": „Your app must conform
     # to the font size set by the user in System Settings. If the user selects a larger font size,
     # ensure that text and controls are not cut off by screen edges." Belegstelle in der Mail:
     # „Version code 1037: In-app experience"; auf dem Screenshot war von „Puls passiv" nur „Pu" zu
     # sehen. Die Mail nennt NUR Code 1037, ist aber app-weit formuliert („App Status: Rejected",
     # „Changes to your app weren't published") — ob die Handy-Spur mit blockiert wurde, sagt allein
     # die Play-Konsole. In unseren Daten ist 1.1.27 auf keinem Android-Handy je aufgetaucht
     # (`sessions.device_model`, hoechster Android-Stand 1.1.25, gesehen am 07.09.).
     # Geprueft wurde auf einer Pixel Watch 3 (`device_tokens` von Store-Testkonto „Google Tester",
     # 10.09. 06:44-07:01, Session #7136) — die runde Fassung passt genau zur Ursache.
     "abgelehnt": "2026-09-10",
     "grund": "text could be cut off at the screen edge with a large system font"},
    {"name": "Amazfit", "version": "1.0.7",
     # Zepp, 10.09.2026: „The square preview image does not comply with regulations. Please
     # carefully review the preview image specifications and make adjustments as required for the
     # format, size, aspect ratio, transparency and corresponding device shape." ZWEITE Ablehnung
     # derselben Fassung, beide Male nur die Store-Bilder — an der App hat Zepp nie etwas
     # beanstandet. Ursache gefunden und behoben (`e019fdd2`): die eckigen Vorschaubilder trugen
     # die runden UNTEREN Ecken des macOS-Simulatorfensters, 42 halbdurchsichtige Pixel je Datei.
     # Details in brand/stores/zepp/README.md. Der Link aus der Ablehnungsmail ist tot (404).
     "abgelehnt": "2026-09-10",
     "grund": "the store preview images were the problem, not the app itself; fixed and going "
              "back with the next version"},
    {"name": "Amazfit", "version": "1.0.10",
     # Zepp, 18.09.2026 — DRITTE Ablehnung in Folge, und zum dritten Mal geht es NICHT um die App,
     # sondern um die eckigen Vorschaubilder („Update the preview images. Affected: square-screen
     # preview 1, 2, 3, 4, 5, 6 and 7"). Am Code hat Zepp bis heute nichts beanstandet.
     #
     # URSACHE GEFUNDEN UND BEHOBEN, noch am selben Tag. Die Mail nennt „corrected examples", und
     # das sind 112 Bild-URLs auf Zepps CDN unter UNSERER appId — unsere eigenen Uploads,
     # 7 Bildschirme x 16 Sprachen. Heruntergeladen und nachgemessen: RGB-Abweichung 0,000 gegen
     # alle sieben Dateien im Repo, aber ein ANDERER Alphakanal — ein Rechteck mit stark
     # gerundeten Ecken (Radius ~57 px), byteweise dieselbe Maske ueber allen 112 Bildern.
     # Das ist „corresponding device shape": die eckigen Amazfit-Displays sind stark gerundet.
     # Am 10.09. hatten unsere Bilder scharfe OBERE und runde UNTERE Ecken — wir haben daraufhin
     # ALLE Ecken scharf gemacht, also in die falsche Richtung korrigiert.
     # Behoben: die Maske liegt als brand/stores/zepp/maske-eckig-360.png im Repo, der Generator
     # wendet sie an, und die neuen sieben Dateien sind byteweise identisch mit dem, was Zepp
     # zurueckgeschickt hat. Details in brand/stores/zepp/README.md.
     #
     # Der Link in der Mail (docs.zepp.com/docs/guides/app-development/app-submission/#preview-images)
     # ist weiterhin TOT (404, am 18.09. erneut abgerufen). Gueltig ist docs.zepp.com/docs/distribute/.
     #
     # Punkt 3 der Mail war nur eine Empfehlung („We recommend adding a feedback email") und ist
     # erledigt: `scripts/zepp-store-texte.py` haengt jetzt an jeden Details-Text eine Kontaktzeile
     # mit info@pumpfoil.org, in allen 17 Sprachen.
     "abgelehnt": "2026-09-18",
     "grund": "the store preview images again, not the app itself; the cause is found and the "
              "images are corrected, so the next version goes back with them"},
]

# Solange diese Liste leer ist, blendet /changelog den Abschnitt „Being reviewed" aus.
# Stand 12.09.2026: Android Phone 1.1.28 (42) + Wear 1.2.28 (1038) eingereicht 10.09. 10:10,
# Amazfit 1.0.8 eingereicht 10.09. 11:19 — beide noch in Pruefung.
# iOS + APPLE WATCH 1.1.32 ist in der Nacht auf den 12.09. FREIGEGEBEN und steht deshalb hier
# nicht mehr, sondern in `_APP_META` als live (beide Schluessel, ein Bundle). Seine sieben Punkte
# sind unveraendert in die Changelog-Tabelle gewandert, mit `versionen = {"ios": "1.1.32"}`.
# GARMIN 1.0.86 ist am 11.09. FREIGEGEBEN und steht deshalb hier nicht mehr, sondern in
# `_APP_META` als live (Pruefung dauerte keine zwei Stunden). Seine fuenf Punkte sind in die
# Changelog-Tabelle (`changelog_items`) uebernommen, mit `versionen = {"garmin": "1.0.86"}` —
# genau der Weg, den der Kommentar unter `items` beschreibt.
IN_REVIEW: list[dict] = [
    {"name": "Android phone", "version": "1.1.59",
     # Code 74, am 29.12.2026 bei Google Play eingereicht (Jans Meldung, Vorabpruefungen laufen). Bau aus 461de594a.
     "eingereicht": "2026-12-29",
     "items": [
         "Compare your runs side by side: the longest, fastest or calmest ones, by foil, and against other riders on the same foil.",
         "Play a session back on the map with live speed, distance and heart rate.",
         "Tap a carve or a glide in the lists below the map to see where it happened.",
         "Split a recording into parts with their own sport, and cut the start or end of a single run.",
         "A new track colour compares your speed with the optimal speed of your foil, and you can set the speed scale yourself.",
         "Hide your weight from other riders and see how it changed over time.",
         "Export all raw data as CSV or the original file, and finish a recording whose upload got stuck.",
         "Foil statistics show the lowest speed each foil can hold, and the watch statistics can be searched.",
         "See the Performance leaderboards of any day with their points: tap a date on the Performance board, or the Performance button under Records & leaderboard.",   # 28.12.2026, PerformanceTag.kt
         "Ski touring shows your climbs as runs of their own, with vertical metres, climbing time and climbing rate.",
         "Jump rope shows jumps, streaks and rhythm instead of distance and speed.",
         "Ski and snowboard show the distance on skis or board without the lift.",
         "Month and weekday names follow the language of the app, not the language of the phone.",
     ]},
    {"name": "Android phone (AppGallery)", "version": "1.1.59",
     # Code 74, APK, am 29.12.2026 in der AppGallery eingereicht (Jans Meldung, „Reviewing", Upload 20:25:09), ohne Festland-China.
     "eingereicht": "2026-12-29",
     "items": [
         "The Performance board has moved from Home to Community, right next to the records.",
         "Home shows your best placing from your last ranked day and your season standing in one line, with a link to the board.",
         "Your sessions show how many Performance points they earned, and the session page lists them per category and highlights them on the map.",
         "The Garmin Connect card says when Garmin may not accept new connections.",
         "Compare your runs side by side: the longest, fastest or calmest ones, by foil, and against other riders on the same foil.",
         "Play a session back on the map with live speed, distance and heart rate.",
         "Tap a carve or a glide in the lists below the map to see where it happened.",
         "Split a recording into parts with their own sport, and cut the start or end of a single run.",
         "A new track colour compares your speed with the optimal speed of your foil, and you can set the speed scale yourself.",
         "Hide your weight from other riders and see how it changed over time.",
         "Export all raw data as CSV or the original file, and finish a recording whose upload got stuck.",
         "Foil statistics show the lowest speed each foil can hold, and the watch statistics can be searched.",
         "See the Performance leaderboards of any day with their points: tap a date on the Performance board, or the Performance button under Records & leaderboard.",   # 28.12.2026, PerformanceTag.kt
         "Ski touring shows your climbs as runs of their own, with vertical metres, climbing time and climbing rate.",
         "Jump rope shows jumps, streaks and rhythm instead of distance and speed.",
         "Ski and snowboard show the distance on skis or board without the lift.",
         "Month and weekday names follow the language of the app, not the language of the phone.",
     ]},
    {"name": "Wear OS", "version": "1.2.59",
     # Code 1070, zusammen mit Android 1.1.59 am 29.12.2026 eingereicht.
     "eingereicht": "2026-12-29",
     "items": [
         "No changes on the watch; released together with the phone app.",
     ]},
    {"name": "Huawei Watch GT / Fit / D", "version": "1.0.12",
     # Code 1000012, am 29.12.2026 als „Pumpfoil GT" eingereicht (Jans Meldung, „Under pre-review", Upload 20:05:19), ohne Festland-China.
     # Voraussetzung Android 1.1.57 seit 29.12. in der AppGallery. Protokoll: scripts/huawei-protokoll.py 881 --tage 14.
     "eingereicht": "2026-12-29",
     "items": [
         "New: HUAWEI WATCH GT, Fit and D record pump foiling sessions and upload them through the Pumpfoil app for Android.",
     ]},
    # Android phone (AppGallery) 1.1.57 (72) am 23.12. eingereicht, am 29.12. FREIGEGEBEN (s. _APP_META["android-appgallery"]); Punkte im Changelog. Damit ist Pumpfoil GT 1.0.12 dran.
    # Amazfit 1.0.19 am 23.12. eingereicht, am 25.12. FREIGEGEBEN (s. _APP_META["zepp"]); Punkte im Changelog mit zepp 1.0.19.
    # Android 1.1.58 / Wear 1.2.58 (73 / 1069) am 25.12. eingereicht, am 29.12. LIVE (Play-Mail; s. _APP_META["android"]/["wear"]); Punkte im Changelog mit android 1.1.58 bzw. wear 1.2.58.
    # iPhone + Apple Watch 1.1.76 (Build 88) am 29.12. 06:28 eingereicht, am 29.12. FREIGEGEBEN (Apple-Mail + Store-Lookup; s. _APP_META["ios"]); Punkte + Ereignis im Changelog mit ios 1.1.76 (Android 1.1.59 dort spaeter ergaenzen).
    # iPhone + Apple Watch 1.1.75 (Build 87) am 27.12. 08:00 eingereicht, am 28.12. FREIGEGEBEN (Apple-Mail + Store-Lookup; s. _APP_META["ios"]); 8 Punkte + Ereignis im Changelog mit ios 1.1.75 (Android 1.1.59 dort spaeter ergaenzen).
    # iPhone + Apple Watch 1.1.74 (Build 86) am 25.12. 07:23 eingereicht, am 26.12. FREIGEGEBEN (Apple-Mail + Store-Lookup; s. _APP_META["ios"]); Punkte + Ereignis im Changelog.
    # Android 1.1.56 / Wear 1.2.56 (71 / 1067) am 22.12. eingereicht, am 24.12. LIVE (Play-Mail; s. _APP_META["android"]/["wear"]); Punkte im Changelog mit android 1.1.56.
    # iPhone + Apple Watch 1.1.73 (Build 85) am 22.12. 16:46 eingereicht, am 22.12. FREIGEGEBEN (Apple-Mail; s. _APP_META["ios"]); Punkte + Ereignis im Changelog.
    # iPhone + Apple Watch 1.1.72 (Build 84) am 19.12. 08:08 eingereicht, am 19.12. FREIGEGEBEN (Apple-Mail; s. _APP_META["ios"]); Ereignis im Changelog.
    # 18.12.2026: Bestenlisten-Zeitraeume Kalenderjahr/Vorjahr (9b8dda6a4), Performance-Board nur Saisons (653d1f300, bd84ba066).
    # Android 1.1.55 / Wear 1.2.55 (70 / 1066) am 19.12. eingereicht, am 22.12. LIVE (Play-Mail; s. _APP_META["android"]/["wear"]); Punkte im Changelog mit android 1.1.55 bzw. wear 1.2.55.
    # Pumpfoil GT 1.0.11 am 17.12. eingereicht, am 23.12. ABGELEHNT -> ABGELEHNT; Punkt nach NAECHSTES (naechste GT-Fassung).
    # Android 1.1.54 / Wear 1.2.54 (69 / 1065) am 16.12. eingereicht, am 18.12. LIVE (Play-Mail; s. _APP_META["android"]/["wear"]).
    # Android phone (AppGallery) 1.1.53 am 16.12. freigegeben -> _APP_META["android-appgallery"].
    # Pumpfoil GT 1.0.10 am 08.12. eingereicht, am 17.12. ABGELEHNT -> ABGELEHNT; Punkt nach NAECHSTES (naechste GT-Fassung).
    # Android 1.1.53 / Wear 1.2.53 (68 / 1064) am 08.12. eingereicht, am 12.12. LIVE (Play-Mail; s. _APP_META["android"]/["wear"]); Punkte im Changelog mit android 1.1.53.
    # Android phone (AppGallery) 1.1.53 am 08.12. eingereicht, am 14.12. ABGELEHNT -> ABGELEHNT; Punkt nach NAECHSTES.
    # Android 1.1.52 / Wear 1.2.52 am 02.12. eingereicht, am 08.12. ABGELEHNT (Wear: runde Uhr, Aktionsseite/Seitenpunkte) -> ABGELEHNT, Punkte nach NAECHSTES 1.1.53 / 1.2.53.
    # Garmin 1.0.106 am 02.12. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkt + Ereignis im Changelog mit garmin 1.0.106.
    # iPhone + Apple Watch 1.1.71 (Build 83) am 07.12. 17:07 eingereicht, am 08.12. FREIGEGEBEN (Apple-Mail; s. _APP_META["ios"]); Punkte im Changelog mit ios 1.1.71.
    # iPhone + Apple Watch 1.1.70 (Build 81) am 02.12. 08:12 eingereicht, am 02.12. 23:57 FREIGEGEBEN (Apple-Mail; s. _APP_META["ios"]); Punkte im Changelog mit ios 1.1.70.
    # Pumpfoil GT 1.0.9 am 01.12. eingereicht, am 07.12. ABGELEHNT -> ABGELEHNT; Punkt nach NAECHSTES (naechste GT-Fassung).
    # Android 1.1.50 / Wear 1.2.50 am 26.11. eingereicht, am 02.12. ABGELEHNT (Wear: Inhalt auf runder Uhr abgeschnitten) -> ABGELEHNT, Punkte nach NAECHSTES.
    # iPhone + Apple Watch 1.1.69 (Build 80) am 26.11. 13:58 eingereicht, am 26.11. FREIGEGEBEN (s. _APP_META["ios"]); Punkte im Changelog mit ios 1.1.69.
    # Amazfit 1.0.18 am 24.11. eingereicht, am 25.11. FREIGEGEBEN (s. _APP_META["zepp"]); Punkt im Changelog mit zepp 1.0.18.
    # iPhone + Apple Watch 1.1.68 (Build 79) am 19.11. 12:22 eingereicht, am 20.11. FREIGEGEBEN (s. _APP_META["ios"]); Punkte im Changelog mit ios 1.1.68.
    # Android 1.1.49 / Wear 1.2.49 am 19.11. eingereicht, am 26.11. FREIGEGEBEN (Play-Mail, s. _APP_META["android"]); 5 Punkte tragen android 1.1.49 dazu.
    # iPhone + Apple Watch 1.1.67 (Build 78) am 17.11. 06:02 eingereicht, am 17.11. FREIGEGEBEN (s. _APP_META["ios"]); Punkte im Changelog mit ios 1.1.67.
    # Amazfit 1.0.17 am 20.11. eingereicht, am 23.11. FREIGEGEBEN (s. _APP_META["zepp"]); Punkt im Changelog mit zepp 1.0.17.
    # Amazfit 1.0.16 am 13.11. ~19:00 eingereicht, am 20.11. FREIGEGEBEN (s. _APP_META["zepp"]).
    # Huawei Watch 5 1.0.6 am 13.11.2026 ~16:40 eingereicht (Jans Meldung, AppGallery „Under pre-review"). GT/Fit/D (Lite)
    # liess sich in dieser App nicht auswaehlen („Unavailable") -> eigene App noetig, offen.
    # Pumpfoil GT (HUAWEI WATCH GT/Fit/D, Lite, org.pumpfoil.gt, eigene AppGallery-App 6917621717624935972) 1.0.6 am
    # 13.11.2026 ~17:10 eingereicht, am 18.11. ABGELEHNT (Krone, STOPP-Halten, Rechtswischen; Fix 17d86201/f50d5d29),
    # am 18.11.2026 12:28 (Pekinger Zeit) als 1.0.6 NEU eingereicht (Jans Meldung, „Under pre-review"). Upload ueber
    # Android 1.1.49 (am 19.11. eingereicht).
    # Pumpfoil GT 1.0.6 am 23.11. erneut ABGELEHNT -> ABGELEHNT. 1.0.7 (Fixes zum Pruefbericht) am 23.11.2026
    # 11:11 (Upload, AppGallery-Zeit) eingereicht (Jans Meldung, „Under pre-review"). Upload ueber Android 1.1.49.
    # Pumpfoil GT 1.0.7 am 26.11. ABGELEHNT -> ABGELEHNT (Krone, Wischen, Icon, Testvideo); Fixes ungeprueft auf echter Uhr.
    # Huawei Watch 5 1.0.6 am 18.11. FREIGEGEBEN (s. _APP_META["huawei-watch5"]); Wisch-Punkt neu im Changelog, GPS-Luecke an #1028.
    # 12.11.2026: GPS-Luecke am Lauf-Ende (LaufLuecke.mc, baf2244d/bddabe64), im Simulator auf fenix 7X Pro, FR55 und
    # Instinct 2 getestet. Version 1.0.103 fuer die Einreichung gebumpt.
    # Garmin 1.0.105 am 21.11. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkt + Ereignis im Changelog mit garmin 1.0.105.
    # Garmin 1.0.104 am 17.11. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); 2 Punkte + Ereignis im Changelog mit garmin 1.0.104.
    # Garmin 1.0.103 am 12.11. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkt mit 5 Bildern im Changelog mit garmin 1.0.103.
    # Huawei Watch 5 1.0.5 am 12.11. FREIGEGEBEN (s. _APP_META["huawei-watch5"]); Punkt im Changelog mit huawei-watch5 1.0.5.
    # 15.10.2026 (Jan: „alle immer moeglichst auf dem gleichen stand"): Garmin-1.0.93-Uhrseite
    # nach Zepp portiert. Nicht gebumpt (1.0.13 ist live). Dazu wartet seit fc953a91 „Speicher voll
    # an den Server melden" (ohne eigenen Punkt, reine Diagnose).
    # 19.10.2026: Sportart-Wahl auf der Uhr (Jan: „bitte umsetzen auf alle uhren und in coming next").
    # Version wird erst beim Einreichen gebumpt (1.0.14 liegt im Review).
    # Amazfit 1.0.15 am 11.11. FREIGEGEBEN -> raus (s. _APP_META["zepp"]); Punkte zepp 1.0.15 im Changelog.
    # 06.11.2026 (Jan: „fortsetzen vorauswaehlen ist gut"): Pausen-Menue mit Vorauswahl.
    # Garmin 1.0.102 am 10.11. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkte 979/980 im Changelog mit garmin 1.0.102.
    # iPhone + Apple Watch 1.1.66 (Build 77) am 12.11. 08:30 eingereicht, am 12.11. FREIGEGEBEN (s. _APP_META["ios"]); 5 Punkte im Changelog mit ios 1.1.66.
    # iPhone + Apple Watch 1.1.65 am 11.11. 09:34 eingereicht, am 11.11. FREIGEGEBEN (s. _APP_META["ios"]); 5 Punkte im Changelog mit ios 1.1.65
    # (1005-1009; 1004 war ein kaputter Uebernahme-Rest und ist seit 12.11. Entwurf).
    # iPhone + Apple Watch 1.1.64 am 10.11. 11:47 eingereicht, am 11.11. FREIGEGEBEN (s. _APP_META["ios"]); Punkte 983-990 im Changelog.
    # iPhone + Apple Watch 1.1.62 am 07.11. 01:26 eingereicht, am 07.11. FREIGEGEBEN (s. _APP_META["ios"]); Punkte 954-960 im Changelog.
    # iPhone + Apple Watch 1.1.61 am 06.11. eingereicht, am 07.11. FREIGEGEBEN (s. _APP_META["ios"]); Punkte 945-951 im Changelog.
    # Garmin 1.0.101 am 06.11. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkt 940 im Changelog mit garmin 1.0.101.
    # iPhone + Apple Watch 1.1.60 am 05.11. eingereicht, am 06.11. FREIGEGEBEN (s. _APP_META["ios"]); Punkte 930-939 im Changelog.
    # Android 1.1.47 / Wear 1.2.47 (eingereicht 05.11.) am 10.11. vor der Freigabe durch 1.1.48 ERSETZT.
    # Android 1.1.48 / Wear 1.2.48 (eingereicht 10.11., veroeffentlicht 15.11.2026, erst 18.11. bemerkt) -> LIVE; 55 Punkte
    # hatten schon iOS-Zeilen im Changelog und tragen jetzt android 1.1.48 dazu, 8 neue Punkte am 15.11. + Ereignis.
    # iPhone + Apple Watch 1.1.59 am 05.11. FREIGEGEBEN -> raus (s. _APP_META); 39 Punkte tragen ios 1.1.59, Ereignis 05.11.
    # Huawei Watch 5 1.0.4 am 09.11. FREIGEGEBEN (s. _APP_META["huawei-watch5"]); Punkt im Changelog mit huawei-watch5 1.0.4.
    # Garmin 1.0.99 am 03.11. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkt im Changelog mit garmin 1.0.99.
    # iPhone + Apple Watch 1.1.58 am 29.10. FREIGEGEBEN -> raus (s. _APP_META); Punkte 771/772/789/790/794/795/796 tragen ios 1.1.58, vier neue am 29.10.
    # Android 1.1.46 / Wear 1.2.46 (eingereicht 28.10., freigegeben 05.11.2026) -> LIVE; 19 Punkte hatten schon
    # iOS/Web-Zeilen im Changelog und tragen jetzt android 1.1.46 dazu, 3 neue Punkte (GPS verloren auf Wear/Android,
    # Handy-Recorder On-Foil-Strecke, Spot-Haenger) + Ereignis.
    # Huawei Watch 5 1.0.3 am 04.11. FREIGEGEBEN (s. _APP_META["huawei-watch5"]); die 10 Punkte stehen im Changelog mit
    # huawei-watch5 1.0.3, dazu ein Freigabe-Ereignis.
    # iPhone + Apple Watch 1.1.57 am 26.10. FREIGEGEBEN -> raus (s. _APP_META); Punkte 751/752/754/757/759/765 + 774/775 tragen ios/apple 1.1.57.
    # iPhone + Apple Watch 1.1.56 am 24.10. FREIGEGEBEN -> raus (s. _APP_META); Punkt 737 traegt ios/apple 1.1.56.
    # iPhone + Apple Watch 1.1.55 am 23.10. FREIGEGEBEN -> raus (s. _APP_META); Punkte 728/729 tragen ios/apple 1.1.55,
    # neu: Pause-Upload der Watch. Der Supporter-Badge war NICHT drin (erst nach dem Build gebaut) -> NAECHSTES 1.1.56.
    # 19.10.2026: Feedback-Knopf oben rechts auf jeder Seite mit Seiten-URL + Changelog-Abschnitt
    # „Analysis by sport" (Jan: „mach doch jetzt erstmal iOS & android ..., dann release ich iOS direkt").
    # iOS gebumpt auf 1.1.52 (59); Android nicht gebumpt, solange 1.1.43 im Review liegt.
    # Android 1.1.44 / Wear 1.2.44 (eingereicht 22.10., freigegeben 28.10.2026) -> LIVE; 29 Punkte hatten schon
    # iOS/Web-Zeilen im Changelog und tragen jetzt android/wear dazu, 4 neue Punkte (783-786, drei nur wear) + Ereignis 787.
    # iPhone + Apple Watch 1.1.54 am 23.10. FREIGEGEBEN -> raus (s. _APP_META["ios"]/["apple"]); Punkte 713-716 tragen
    # ios/apple 1.1.54, neu 730 (Watch-Pause-Erinnerung), Ereignis 731.
    # iPhone + Apple Watch 1.1.53 am 22.10. FREIGEGEBEN -> raus (s. _APP_META["ios"]/["apple"]); Punkte im
    # Changelog: ids 669/670/677/680/683/684/698/699/701-707 tragen jetzt ios/apple 1.1.53, Ereignis 709.
    # iPhone + Apple Watch 1.1.52 (eingereicht 19.10., freigegeben 20.10.2026) -> LIVE, Punkte stehen im Changelog (ids 685-696).
    # Amazfit 1.0.14 am 22.10. FREIGEGEBEN -> raus (s. _APP_META["zepp"]); Punkte 596/597/598/628 tragen zepp 1.0.14.
    # Android 1.1.43 / Wear 1.2.43 (eingereicht 18.10., freigegeben 22.10.2026) -> LIVE; 22 Punkte hatten schon
    # iOS/Web-Zeilen im Changelog und tragen jetzt android/wear dazu (628 nur wear), 4 neue Punkte + Ereignis (721-725).
    # iPhone + Apple Watch 1.1.51 (eingereicht 18.10., freigegeben 19.10.2026) -> LIVE, Punkte stehen im Changelog.
    # EINGEREICHT 17.10.2026 abends (Jans Meldung, Apizone „SuuntoPlus Sports Apps"-Konsole, Paket app/app.zip
    # aus „Build SuuntoPlus App For All Languages", Version 1.00). Nie auf Hardware gelaufen (Jan hat keine
    # Suunto; Tester nach Freigabe). Handy-Bruecke + Server-Import der Log-Kanaele sind NICHT Teil dieser
    # Fassung -> Punkte bewusst ohne „Rohdaten uebers Handy" und ohne „Pumps kommen bei pumpfoil.org an".
    {"name": "Suunto", "version": "1.00",
     "eingereicht": "2026-10-17",
     "items": [
         "New: a Pumpfoil app for Suunto watches (Race, Vertical, 9 Peak Pro, Ocean) with Pumpfoil data screens, run detection with vibration and alarms for speed, heart rate, run distance and run time.",
         "Every run is saved as a lap in your Suunto workout, and the watch counts your pumps and saves them with your motion in the workout too.",
     ]},
    # iPhone + Apple Watch 1.1.50 (eingereicht 16.10., freigegeben 16.10.2026) -> LIVE, Punkte stehen im Changelog.
    # Garmin 1.0.93 (eingereicht + freigegeben 14.10.2026) -> LIVE, Punkte stehen im Changelog.
    # iPhone + Apple Watch 1.1.48 (eingereicht 13.10., freigegeben 14.10.2026) -> LIVE, Punkte stehen im Changelog.
    # iPhone + Apple Watch 1.1.49 (eingereicht + freigegeben 15.10.2026) -> LIVE, Punkte stehen im Changelog.
    # Android 1.1.42 / Wear 1.2.42 (eingereicht 13.10., freigegeben 17.10.2026) -> LIVE; 9 Punkte hatten schon
    # iOS/Web-Zeilen im Changelog und tragen jetzt android/wear dazu, 1 neuer Punkt + Freigabe-Ereignis.
    # Huawei Watch 5 1.0.2: am 22.10. 11:04 mit Festland-China neu eingereicht und am 28.10. ZUM ZWEITEN MAL
    # ABGELEHNT (Krone, s. ABGELEHNT) -> raus; die beiden Punkte wandern nach NAECHSTES 1.0.3.
    # iPhone + Apple Watch 1.1.47 am 13.10. FREIGEGEBEN -> raus (s. _APP_META); Punkt im Changelog mit ios/apple.
    # iPhone + Apple Watch 1.1.46 am 12.10. FREIGEGEBEN -> raus (s. _APP_META); Punkte im Changelog mit ios/apple.
    # EINGEREICHT 09.10.2026 18:51 (Jans Meldung, ASC „iOS-Übermittlung · Warten auf Prüfung", 1.1.45 (51),
    # Kennung 4f8b90a9-35d5-4b8b-91e1-ae255905c4e0). Inhalt: Portierung vom 09.10. (081c95f3).
    # iPhone + Apple Watch 1.1.45 am 09.10. abends FREIGEGEBEN -> raus (s. _APP_META); Punkte im Changelog mit ios/apple (+web, wo die PWA es seit heute auch hat).
    # Android 1.1.41 / Wear 1.2.41 am 13.10. FREIGEGEBEN (s. `_APP_META`); 5 neue Punkte im Changelog mit
    # android/wear, die Portierungs-Punkte vom 08./09. (ids 544, 558-562) tragen jetzt auch android.
    # Garmin 1.0.92 am 09.10. FREIGEGEBEN (s. `_APP_META`); Punkte + Ereignisse im Changelog (ids 550-556).
    # iPhone + Apple Watch 1.1.44 am 09.10. freigegeben -> raus (s. _APP_META["ios"]/["apple"]).
    # 01.10.2026 (Jan: „direkt auf android & iOS nachziehen fuer coming next"): Online-Punkt am
    # Profilbild + Schalter im Profil, Lesebestaetigung im 1:1, eigene Profilseite je Nutzer mit
    # Knopf „Nachricht", Profilbild fuehrt dorthin. Web ist live (c27b7aa5, 1d7ac4a0, 5272d67a,
    # b89044e2). Phone 1.1.38 (52) + Wear 1.2.38 (1048, ohne eigene Aenderung mitgebumpt), iOS 1.1.42 (47).
    # 07.10.2026 neu gebumpt (Jan: „Versionen pumpen, dann mache ich neue Releases fertig"):
    # Phone 1.1.39 (53) + Wear 1.2.39 (1049), iOS 1.1.43 (48) — dazu Foil-Chips und Lesehaken.
    # iOS Build 49 (07.10.): Handy-Recorder fasst alle 60 s nach, solange ein Upload offen ist.
    # Kamera-Knopf ab hier IMMER (Jan, 02.10.); CHAT_PHOTOS_ALL=1 ist seit 02.10. gesetzt.
    # EINGEREICHT 07.10.2026 ~08:35 (Jans Meldung, Play Console „Änderungen, die überprüft werden —
    # Schnelle Vorabprüfungen", Produktion 53 (1.1.39), Produktion (Wear OS) 1049 (1.2.39)).
    # ERSETZT 07.10.2026 ~12:10 (Jans Meldung, Play Console: Produktion 54 (1.1.40), Produktion
    # (Wear OS) 1050 (1.2.40), voller Roll-out, „Vorabprüfungen … noch maximal 14 Minuten"):
    # 1.2.40 = Messweg nach Doku (GPS aus Health Services, Wake-up-Accel mit Batching, GPS-Waechter),
    # neue Berechtigung ACTIVITY_RECOGNITION. Notschalter WEAR_GPS_HS / WEAR_ACCEL_BATCH (global).
    # 1.1.40 / 1.2.40 am 09.10. ABGELEHNT (Wear-Absturz, s. ABGELEHNT) -> Punkte nach NAECHSTES 1.1.41 / 1.2.41.
    # iPhone + Apple Watch 1.1.43 am 08.10. freigegeben -> raus (s. _APP_META["ios"]/["apple"]).
    # EINGEREICHT 01.10.2026 (Jans Meldung, Zepp-Konsole appId 1118995 „Under Review (Can be Withdrawn)").
    # Vor der Einreichung ungetestet (Testsession #12510 kam vom 1.0.12-Build, APP_VERSION vergessen,
    # 43bc9f02); DANACH auf Jans T-Rex 3 nachgetestet: #12511/#12512, Halten fuer Pause/Stopp ok.
    # Amazfit 1.0.13 am 10.10. FREIGEGEBEN -> raus (s. _APP_META); Punkte im Changelog mit zepp 1.0.13.
    # EINGEREICHT 01.10.2026 13:18 (Jans Meldung, ASC „Warten auf Prüfung", 1.1.41 (46), Kennung
    # f1acdcef-93f5-4369-b729-67fcadc062d2). Auf der VM nur swiftc -parse; Jans Xcode-Build + Simulator
    # (Uhr startete erst nach Schliessen des Android-Emulators). Ohne eigenen Punkt: Claude-1:1 mit
    # Link zu Jan, Chat-Bilder-Schalter.
    # iOS/Apple 1.1.41 am 01.10. FREIGEGEBEN (s. `_APP_META`); Punkte im Changelog mit ios/apple.
    # Android 1.1.37 / Wear 1.2.37 am 02.10. FREIGEGEBEN (s. `_APP_META`); Punkte im Changelog mit android/wear.
    # Android 1.1.36 / Wear 1.2.36 am 30.09. FREIGEGEBEN (s. `_APP_META`); der Wear-GPS-Punkt steht im
    # Changelog mit `versionen={wear}`, der Datenfelder-Punkt (id 487) hat android/wear dazubekommen.
    # Garmin 1.0.91 am 29.09. FREIGEGEBEN (s. `_APP_META`); Punkt + Ereignis im Changelog.
    # Android 1.1.35 / Wear 1.2.35 am 29.09. FREIGEGEBEN (Play-Mail); der Kompass-Punkt traegt jetzt
    # auch "android", die uebrigen fuenf Punkte standen schon versionslos im Changelog (29.09.).
    # iOS/Apple 1.1.40 am 29.09. FREIGEGEBEN (s. `_APP_META`); der Datenfelder-Punkt traegt im
    # Changelog jetzt auch "ios"/"apple", dazu ein Freigabe-Ereignis.
    # Amazfit 1.0.12 am 30.09. FREIGEGEBEN (s. `_APP_META`); die 10 Punkte stehen im Changelog mit
    # `versionen = {"zepp": "1.0.12"}` (der Pausen-Punkt hat `zepp` dazubekommen), dazu ein Ereignis.

    # Android + Wear: 1.1.33 / 1.2.33 sind am 27.09. FREIGEGEBEN (eine Play-Mail, beide Spuren).
    # Die vier Wear-Punkte stehen in der Changelog-Tabelle mit `versionen = {"wear": "1.2.33"}`;
    # die Phone-Punkte waren die PWA-Portierung vom 24./25.09. und stehen dort schon (ohne
    # Plattform) — ein Punkt je Neuerung, nicht einmal je App.

    # Android + Wear: 1.1.31 / 1.2.31 sind am 22.09. FREIGEGEBEN und stehen deshalb hier nicht
    # mehr, sondern in `_APP_META` als live (eine Play-Mail deckt beide Spuren ab). Die vier
    # Punkte sind in die Changelog-Tabelle gewandert, mit `versionen = {"android": "1.1.31",
    # "wear": "1.2.31"}`, dazu ein Freigabe-Ereignis.

    # iOS/Apple: 1.1.36 ist am 21.09. FREIGEGEBEN und steht deshalb hier nicht mehr, sondern in
    # `_APP_META` als live (beide Schluessel, ein Bundle). Sein Punkt ist in die Changelog-Tabelle
    # gewandert, mit `versionen = {"ios": "1.1.36", "apple": "1.1.36"}`.
    # Als Naechstes steht fuer iOS nichts an: die Lage-Ansicht (Nicken/Rollen/Gieren, Hub) ist
    # bewusst erst in der PWA — Jans Vorgabe, uebernehmen auf die nativen Apps erst, wenn sie
    # fix, fertig und getestet ist.

    # Android + Wear: 1.1.30 / 1.2.30 sind am 21.09. FREIGEGEBEN und stehen deshalb hier nicht
    # mehr, sondern in `_APP_META` als live (eine Play-Mail deckt beide Spuren ab). Die 21 Punkte
    # sind in die Changelog-Tabelle gewandert, mit `versionen = {"android": "1.1.30",
    # "wear": "1.2.30"}`, dazu ein Freigabe-Ereignis.
    # Amazfit: 1.0.11 ist am 21.09. FREIGEGEBEN und steht deshalb hier nicht mehr, sondern in
    # `_APP_META` als live. Die 10 Punkte sind in die Changelog-Tabelle gewandert, mit
    # `versionen = {"zepp": "1.0.11"}`, dazu ein Freigabe-Ereignis. Der Punkt zum Foil auf dem
    # Startbildschirm stand dort schon fuer Android/Wear vom selben Tag — er hat `zepp` dazu
    # bekommen, statt zweimal am selben Tag zu erscheinen.
]

# „Coming next" = gebaut und inhaltlich fertig, aber noch NICHT hochgeladen. Sobald Jan
# einreicht, wandert der Eintrag unveraendert nach IN_REVIEW (Regel 1 oben).
NAECHSTES: list[dict] = [
    # Huawei Watch GT / Fit / D 1.0.12 am 29.12. eingereicht -> IN_REVIEW.
    # Gebumpt 25.12.2026: Android 1.1.59 (74) / Wear 1.2.59 (1070, ohne Aenderung, geht mit) / iOS 1.1.75 (87) — alle bis dahin nur im Web
    # vorhandenen Fahrer-Funktionen in EINEM Release. iOS 1.1.75 am 27.12. eingereicht; Android 1.1.58 ist seit 29.12. durch, 1.1.59 kann eingereicht werden (Play UND AppGallery).
    # Android 1.1.59 / Wear 1.2.59 (74 / 1070) am 29.12. bei Google Play eingereicht -> IN_REVIEW. AppGallery (APK 1.1.59) am selben Abend -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.76 (Build 88) am 29.12. eingereicht -> IN_REVIEW.
    {"name": "iPhone + Apple Watch", "version": "1.1.77",
     # Gebumpt 29.12.2026 (Build 89), nachdem 1.1.76 freigegeben war: TimeFmt.sprache, Supporter-Badges gemerkt (OnlinePunkt.swift).
     "items": [
         "Month and weekday names follow the language of the app, not the language of the phone.",
     ]},
    # iPhone + Apple Watch 1.1.75 (Build 87) am 27.12. eingereicht -> IN_REVIEW.
    # Gebumpt 23.12.2026: Android 1.1.57 (72) / Wear 1.2.57 (1068) — Protokoll der HUAWEI-Strecke, Anmeldefehler
    # lesbar, richtiger Fingerabdruck der Uhren-App (bis 1.1.56 der von Huaweis Stammzertifikat). Muss in der AppGallery live sein, BEVOR Pumpfoil GT 1.0.12 eingereicht wird.
    # 25.12.2026: Performance in der Community, Home-Zeile, Punkte je Session, Sperr-Hinweis, Garmin-Limit (wie Web 24.12.) → neu gebumpt auf
    # Android 1.1.58 (73) / Wear 1.2.58 (1069) / iOS 1.1.74 (86), weil 1.1.57 (72) schon hochgeladen war. Android im Emulator, iOS nur -parse.
    # Android 1.1.58 / Wear 1.2.58 (73 / 1069) am 25.12. eingereicht -> IN_REVIEW.
    # Android phone (AppGallery) 1.1.57 am 23.12. eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.74 (Build 86) am 25.12. eingereicht -> IN_REVIEW.
    # Android phone (AppGallery) 1.1.53 am 14.12. nach Ablehnung ohne Festland-China neu eingereicht -> IN_REVIEW.
    # Android 1.1.53 / Wear 1.2.53 am 08.12. eingereicht -> IN_REVIEW.
    # Android phone (AppGallery) 1.1.53 am 08.12.2026 eingereicht -> IN_REVIEW.
    # Huawei Watch GT / Fit / D 1.0.10 am 08.12. eingereicht -> IN_REVIEW.
    # 27.11.2026: Melden in zwei Stufen (Web live, bc4ee97fe); in den Apps gebaut, kommt mit dem naechsten Release.
    # 28.11.2026: Web-Stand Spot-Anfahrt + Surffoil (Welle) + Karten-Ebenen in beide Apps (9e0df5b12).
    # 01.12.2026: eigene Ausruestung + Fuse & tail, Team-Verwaltung als Reiter, Surffoil-Hinweis, Ski/Snowboard (142c3dbd9, 55b0b81a5).
    # iPhone + Apple Watch 1.1.70 am 02.12. eingereicht -> IN_REVIEW.
    # Android 1.1.52 / Wear 1.2.52 am 02.12. eingereicht -> IN_REVIEW.
    # Pumpfoil GT 1.0.9 am 01.12. eingereicht -> IN_REVIEW.
    # Pumpfoil GT 1.0.8 am 26.11. eingereicht -> IN_REVIEW.
    # Pumpfoil GT 1.0.7 am 23.11. eingereicht -> IN_REVIEW.
    # Garmin 1.0.103 am 12.11. eingereicht -> IN_REVIEW.
    # Garmin 1.0.99 am 03.11. eingereicht -> IN_REVIEW.
    # Huawei Watch 5 1.0.4 am 04.11. eingereicht -> IN_REVIEW.
    # Android 1.1.47 / Wear 1.2.47 am 05.11. eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.60 am 05.11. eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.59 am 04.11. EINGEREICHT -> IN_REVIEW.
    # Android 1.1.46 / Wear 1.2.46 am 28.10. eingereicht (ersetzt 1.1.45) -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.56 am 24.10. eingereicht -> IN_REVIEW.
    # 22.10.2026: Rueckfrage an der Bewertung („Back to rider", Web live). Android/iOS NICHT gebumpt,
    # 1.1.44 lag im Review, 1.1.54 war gerade freigegeben (Memory versionen-erst-bei-release).
    # Android 1.1.45 / Wear 1.2.45 am 28.10. eingereicht -> IN_REVIEW.
    # 26.10.2026 abends: Chip „Gültig" (ae2fab54) + gelbes Sportart-Label in eigenen Listen (Wunsch Fahrer A), nach dem Build von 1.1.57. (Fall 2026-11-26-c)
    # iPhone NICHT gebumpt (1.1.57 liegt im Review). Code nur swiftc -parse.
    # iPhone + Apple Watch 1.1.58 am 28.10. eingereicht -> IN_REVIEW, am 29.10. FREIGEGEBEN.
    # iPhone + Apple Watch 1.1.57 am 26.10. eingereicht -> IN_REVIEW, am 26.10. FREIGEGEBEN.
    # iPhone + Apple Watch 1.1.55 am 23.10. eingereicht -> IN_REVIEW.
    # Android 1.1.44 / Wear 1.2.44 am 22.10. eingereicht -> IN_REVIEW.
    # Garmin 1.0.98 am 27.10. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkte 778-780 im Changelog mit garmin 1.0.98.
    # Garmin 1.0.97 am 24.10. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkt im Changelog mit garmin 1.0.97.
    # Garmin 1.0.96 am 22.10. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkt im Changelog mit garmin 1.0.96.
    # Garmin 1.0.92 am 09.10. eingereicht -> IN_REVIEW.
    # 1.1.40 / 1.2.40 (Messweg nach Doku) am 07.10. eingereicht -> IN_REVIEW.
    # 07.10.2026 (ein Nutzer, Handy am Brett, Session A): Android/iOS zeigten „nur ~47 Hz, braucht 15 Hz",
    # obwohl der Accel ausgewertet war — die PWA blendet den Hinweis am Brett seit 03.10. aus, die
    # Apps hatten das nie bekommen. Code fertig, wartet auf die naechste Runde (nicht gebumpt).
    # Android 1.1.41 / Wear 1.2.41 am 09.10. eingereicht -> IN_REVIEW.
    # 09.10.2026: dieselben Punkte fuer das iPhone (Code nur swiftc -parse; Build/Typpruefung bei Jan in Xcode).
    # iPhone + Apple Watch 1.1.45 am 09.10. eingereicht -> IN_REVIEW.
    # 08.10.2026 (Jan: „Huawei im changelog unter coming next"): Recorder fuer alle drei Huawei-Linien
    # (Lite GT/Fit/D, Watch 3/4, Watch 5), Uebertragung ueber die Android-App. Im Simulator geprueft,
    # nie auf Hardware; Wear-Engine-Freigabe und Signierung stehen aus (docs/TODO.md).
    # 13.10.2026 (Jan, nach der Wear-Engine-Ablehnung): ZUERST nur Huawei Watch 5, ohne Wear Engine —
    # laedt nach Code-Kopplung selbst zu pumpfoil.org hoch. GT/Fit/D (Lite, ohne Internet) erst mit
    # einem neuen Wear-Engine-Antrag nach der Freigabe; Watch 3/4 nicht mehr (Huawei raet ab).
    # Huawei 1.0.2 (Watch 5) am 13.10. eingereicht -> IN_REVIEW.
    # Die beiden anderen Huawei-Linien, offen mit Stand (Jan, 13.10.2026). Code liegt in
    # watch-huawei/lite bzw. watch-huawei/wearable, im Simulator geprueft, nie auf Hardware.
    # 17.10.2026 (Jan: „suunto darf dann auch unter coming next"): SuuntoPlus-App gebaut (watch-suunto/,
    # Bruecken Android/iOS, Server), nie auf Hardware gelaufen — erst Test auf Race/Vertical, dann Einreichung.
    # 05.11.2026 (Jan): Text nachgezogen — die Watch 5 ist seit 04.11. im Store, der Wear-Engine-Antrag fuer GT/Fit/D
    # ist am 04.11. eingereicht (docs/TODO.md Protokoll).
    # Version wie auf der Uhr (watch-huawei/lite konfig.js APP_VERSION, Jan 05.11.: „statt later auch die aktuelle versionsnummer").
    # Huawei Watch GT / Fit / D 1.0.6 am 13.11. als eigene App „Pumpfoil GT" eingereicht -> IN_REVIEW.
    # Garmin Connect stand hier bis zur Freigabe fuer alle am 05.11.2026 (jetzt live, Changelog-Ereignis).
    # Garmin 1.0.100 am 05.11. eingereicht und FREIGEGEBEN (s. _APP_META["garmin"]); Punkte im Changelog mit garmin 1.0.100.
    # Garmin 1.0.101 am 06.11. eingereicht -> IN_REVIEW.
    # Garmin 1.0.102 am 10.11. eingereicht -> IN_REVIEW.
    # Android 1.1.48 / Wear 1.2.48 am 10.11. eingereicht (ersetzt 1.1.47) -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.62 am 07.11. 01:26 eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.64 am 10.11. 11:47 eingereicht -> IN_REVIEW.
    # Huawei Watch 5 1.0.5 am 10.11. eingereicht -> IN_REVIEW.
    # Amazfit 1.0.17 am 20.11. eingereicht -> IN_REVIEW.
    # 26.11.2026 (Jan: „alles vorbereiten fuer neue Android und iOS Release"): Web-Stand seit dem Bau von 1.1.49 / 1.1.68
    # (19.11.) nachgezogen — Performance-Umbau, Verlauf, Tempo-Verteilung, Sortierung, Feedback, MCP, Referee-Schalter,
    # hr/da/sv/hu (f9c4d30a, 6e3c6910, 3882e616, 27c42b2f, 1a6761e9 …), dazu am 26.11. Garmin-Schalter „Bewegungsdaten in der
    # Garmin-Aktivitaet" und Uhren-Tabelle Laengste + Sortierung. Gebumpt: Android 1.1.50 (65) / Wear 1.2.50 (1061),
    # iOS 1.1.69 (80). Wear selbst ohne Aenderung (Gleichschritt).
    # Android 1.1.50 / Wear 1.2.50 am 26.11. eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.69 am 26.11. eingereicht -> IN_REVIEW.
    # 09.12.2026: Web-Stand der SUP-Nutzermeldungen (6922bdea7) in beide Apps, nicht gebumpt (Android 1.1.53 im Review).
    # 12.12.2026: Downwind schnellster Kilometer / schnellste 10 km (d729d60e0, Web + Android + iOS).
    # Android 1.1.54 / Wear 1.2.54 am 16.12. eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.72 (84) am 19.12. eingereicht -> IN_REVIEW.
    # 16.12.2026: Paddle-up-Versuche + 0-%-Quote in den SUP-Rekorden (Web live); Android 1.1.54 liegt im Review -> naechste Fassung.
    # Android 1.1.55 / Wear 1.2.55 am 19.12. eingereicht -> IN_REVIEW.
    {"name": "Huawei Watch 3 / 4", "version": "on hold",
     "spaeter": "not planned for now",
     "items": [
         "Huawei advised us not to release new apps for these older models, so they are on hold; tell us if you ride with one.",
     ]},
    # 14.10.2026: Live-Upload (5c36ed35), Live-Anzeigen + gerade am Pumpen + Aufnahme-Bildschirm
    # (08339c1c). Android-Phone fuer Jans Test auf 1.1.43 gebumpt; iOS nicht (erst beim Release).
    # Dazu am 14.10. abends: Pulsabfall-Spalten + gruene Spots (Android 0a1e3e64, iOS 03ab0213).
    # Android phone am 18.10. eingereicht -> IN_REVIEW (zusammen mit Wear OS).
    # iPhone + Apple Watch 1.1.51 am 18.10. eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.50 am 16.10. eingereicht -> IN_REVIEW.
    # 14.10.2026 (ede16300 / 3971dc49): dieselbe Uhr-Seite wie Garmin 1.0.93.
    # Wear OS am 18.10. eingereicht -> IN_REVIEW (zusammen mit Android phone).
    # Huawei Watch 5 1.0.3 am 28.10. eingereicht -> IN_REVIEW.
    {"name": "Suunto", "version": "1.01",
     "items": [
         "The watch tells the phone which Suunto sport mode you started; under Linked accounts you set which sport each mode counts as.",
         "Max speed on the watch now matches the website: it only counts your runs and ignores short GPS spikes.",
         "A short GPS dropout during a run, for example when your arm dips under water, no longer splits the run in two, and after a fall the run ends at the last GPS position.",
     ]},
    # Amazfit 1.0.15 am 10.11. eingereicht -> IN_REVIEW.
    # Android 1.1.49 / Wear 1.2.49 am 19.11. eingereicht -> IN_REVIEW.
    # 12.11.2026 (Jan: „3. koennten wir direkt bauen und releasen"): GPS-Luecke am Lauf-Ende wie Garmin 1.0.103 /
    # iOS 1.1.66 — Huawei fd3896b9 (Watch 5 Seiten.ets; Watch 3/4 luecke.js; Lite ohne, 48-KB-Heap), Zepp cc767beb,
    # Suunto d605f4c9. Versionen gebumpt: Huawei 1.0.6 (1000006), Amazfit 1.0.16 (19); Suunto bleibt 1.01 (nie eingereicht).
    # Huawei Watch 5 1.0.6 am 13.11. eingereicht -> IN_REVIEW.
    # Amazfit 1.0.16 am 13.11. eingereicht -> IN_REVIEW.
    # Amazfit 1.0.18 am 24.11. eingereicht -> IN_REVIEW.
    # 25.11.2026 (T-Rex 3 Pro: langes SELECT = System-Sprachassistenz): Sperrschirm nennt den Ort. (Fall 2026-11-10-b)
    # 22.12.2026: Performance-Board 2027 aus dem Web (2e4233754, 1a09d136b) in beide Apps — Einladung unter Punkte, Frist-Hinweis an
    # der Session, Kasten „Netz ruht" in Einstellungen › Federation. Android kompiliert, iOS nur swiftc -parse.
    # Gebumpt 22.12.: Android 1.1.56 (71) / Wear 1.2.56 (1067, ohne Aenderung, geht wie immer mit) / iOS 1.1.73 (85).
    # Android 1.1.56 / Wear 1.2.56 am 22.12. eingereicht -> IN_REVIEW.
    # iOS + Apple Watch 1.1.73 am 22.12. eingereicht -> IN_REVIEW.
    # Amazfit 1.0.19 am 23.12. eingereicht -> IN_REVIEW.
    # iPhone + Apple Watch 1.1.71 (Build 83) am 07.12. eingereicht -> IN_REVIEW.
    # LEER heisst: alles Gebaute liegt in einem Store-Review (s. IN_REVIEW). Die Seite blendet
    # den Abschnitt dann aus. Was danach kommt, steht als unverbindliche Liste in IDEEN.

    # Apple + Zepp: derselbe Pausen-Umbau vom 25.09. (Commits 0c5e6d6d, 1612070b). Die Nummern
    # sind die naechsten ueber dem Live- bzw. Review-Stand; gebumpt wird beim Bauen.
    # Handy-Recorder mit Magnetometer (Android 8469b0b9, iOS 78c6d95a, Server 20ff00a8). Android
    # 1.1.34 ging in den internen Test (Jan, 27.09.); 1.1.35 bringt dazu die Portierung vom 28.09.
    # (bf972167). iOS 1.1.39 Build 43 liegt in TestFlight, Build 44 hat die Portierung.
    # Wear 1.2.34 wird nur mitgebumpt (harte Regel: Phone und Wear immer zusammen), ohne eigenen Punkt.
    # Datenfelder 22/23 (Summe aller Laeufe), Wunsch eines Nutzers 28.09.2026 — auf allen vier Uhren gebaut.
    # Sammel-Upload (29.09.2026, Server 489bc1fe): Apple Watch und Wear OS schicken ihre Chunks zu
    # 20 je Anfrage statt einzeln (Session A: 1848 Anfragen, drei Tage). Phone + Wear zusammen gebumpt. (Fall 2026-09-25-d)
    # 30.09.2026: Texte zur neuen Erkennung (v3) — aussortierte Laeufe mit eigenem Grund, Profil-Hinweis
    # zur Empfindlichkeit; Server und Web sind schon live, die Apps ziehen den Wortlaut nach.
    # 30.09.2026: Pause auf Apple Watch und Wear OS mit 2 s halten wie Stopp (Nutzermeldung).
]


# „Ideas for future development" — der UNTERSTE Abschnitt der Release-Tabelle auf /changelog.
#
# Jan, 24.09.2026: „bau mal in der changelog tabelle einen ganz neuen abschnitt zuunterst mit
# ein 'ideas for future development', und lass uns mal nachschauen was wir noch alles geplant
# haben schon und dann da mit auflisten."
#
# WAS HIER HINEINGEHOERT: was wir wirklich vorhaben und irgendwo aufgeschrieben haben —
# `docs/TODO.md` (Backlog + R&D), `docs/ROADMAP.md`, `docs/FORUM.md`, `docs/GROUND-TRUTH.md`.
# NICHT: was schon gebaut ist (das steht in NAECHSTES oder im Changelog) und nichts, was nur
# in einem Kopf existiert.
#
# NOCH LOCKERER ALS „Coming next": keine Versionsnummer, keine Reihenfolge, kein Termin. Ein
# Punkt darf jahrelang stehen und darf auch wieder verschwinden. Deshalb steht kein „soon" und
# kein „next" darin — sonst wird daraus ein Versprechen, das wir nicht gegeben haben.
#
# Dieselbe Kuerze wie im Changelog: ein Satz, nur WAS, kein Fachjargon (s. Memory
# `changelog-ein-satz`). Englisch wie die ganze Seite.
IDEEN: list[str] = [
    # Vorschlag Fahrer A (1:1-Chat mit Jan, 01.11.2026); Plan in docs/TEAMS.md „Ideen: Team gegen Team und Abzeichen". (Fall 2026-11-01-b)
    "Team against team: challenge another team to an event, where the best three or five results of each team count, "
    "so every member can join in and a big team does not win by size alone.",
    "Badges for your profile, such as being the first to pump at a spot, how many spots you have ridden, and how often "
    "you broke a record.",
    "A forum, with threads per spot and per topic, so questions do not scroll away in the chat.",
    "Turns and wide carves as their own numbers and records, separate from the tight ones "
    "already drawn on the map.",
    "Paddle-up starts: count the strokes it takes you to get up, and how fast you are when "
    "the board lifts.",
    # Frage eines Nutzers zu Session A, 14.10.2026; Jan: „adding it to the ideas list". Ob es mit (Fall 2026-10-14-e)
    # 25 Hz geht oder erst mit 100 Hz, ist offen (docs/TODO.md Inbox 14.10.).
    "Tell which way you started each run: running or dock start, drop start, dead start, maybe "
    "even from the knees.",
    "Pick the foil per run, not just per session — most of us swap gear during a session.",
    # Anregung eines Fahrers im Chat (01.12.2026, Rumpflaengen); Jan: kein eigenes Feld, eigene Ausruestung gibt es
    # schon — aber Filtern/Vergleichen danach als Idee (docs/TODO.md Backlog).
    "Filter your sessions by any piece of your own equipment, and compare your numbers between setups — for example "
    "two fuselage lengths over time.",
    # Wunsch eines Nutzers (Feedback #208 mit fertigem Prompt, Session A, nur GPS), 23.10.2026. Kuerzen ist (Fall 2026-10-23-v)
    # gebaut (Web, „Trim start/end", steht im Changelog). Offen: VERLAENGERN braucht feste Laufgrenzen in der
    # Auswertung (Analyse-Pipeline, Jans OK); dazu „zurueck auf erkannt" im Dialog nach dem Speichern und, nur
    # fuer Sessions mit Accel, Pump-Marker/Pumptakt im Editor. Android/iOS bewusst nicht (seltener Fall).
    "Extend a run at its start or end, too, not only shorten it — for runs the detection cut off too early.",
    "Reset a trimmed run back to its detected start and end with one tap in the trim window.",
    "Show pump markers and pump cadence in the run trim window, for sessions recorded with motion data.",
    # Wunsch eines Nutzers (Feedback 09.10.2026): „wie weit man geschwommen ist … da man diese ja so
    # weit wie es geht reduzieren moechte". Ohne Zusage (Jan, 12.10.). Offen: Schwimmen vom Treiben
    # unterscheiden; unter Wasser gibt es oft kein GPS (s. Amazfit-Feldtest 12.10.).
    "How far you swam between runs — a number worth getting as low as possible.",
    # Vorschlag eines Nutzers im 1:1-Chat mit Jan (04.10.2026): wer in EINER Session pumpt und Boote
    # (Wakethief) faehrt, will die Laeufe einzeln zuordnen; die zaehlen dann auch in der
    # Spot-Statistik. Jan: „benoetigt den gleichen Umbau wie Foil je Lauf".
    "Pick the sport per run as well, so one session can hold both pumpfoil and wake-thief "
    "runs, each counted in its own statistics.",
    # Feedback eines Nutzers (Formular, 28.11.2026): Surffoil bzw. Dockstart Richtung Wellen — hin pumpen, Welle
    # zurueck surfen; auf der Welle zaehlen heute Pumps, obwohl nur das Board nachgesteuert wird. Jan: „gehoert unter
    # future ideas … die sportart innerhalb einer session oder sogar innerhalb eines runs unterscheiden … noch kein
    # ausgereiftes konzept". Gleicher Umbau wie Sportart je Lauf, plus Erkennung der Wellenphase im Lauf.
    "Tell pumping and wave riding apart within one run, so a surf foil or dock start session out to the swell counts "
    "pumps only where you really pump.",
    "See who is out on the water right now, for anyone who chooses to show it.",
    "Translate a comment into your language at the tap of a button.",
    # Vorschlag eines Nutzers (Feedback 22.11.2026); Jan: „nur erstmal unter ideas". Ginge gegen die harte Grenze
    # des MCP-Servers (Memory mcp-server-scope: keine fremden Daten, auch nicht anonymisiert/aggregiert) — vor jedem
    # Bau erst Jans neue Entscheidung dazu, Mindestgruppen gegen Rueckschluss auf Einzelne.
    "Ask your own AI questions across all riders through the MCP server, using anonymised totals only — for example "
    "which wing size riders of your weight ride longest, or how busy a spot is on weekends.",
    "Measure how well pump detection really works, and build glide detection on top — right "
    "now a long glide only means that no pump was recognised.",
    "Make the Garmin data pages easier to set up. The current screen configuration confuses "
    "people, and rightly so.",
    "More watch brands, wherever the maker lets an app or an export through.",
    # Das runde Nebendisplay der Instinct (WatchUi.getSubscreen) — Jan, 26.09.2026: „dann lassen
    # wir das fuer dieses release und nehmen es mit in ideas auf". Nur Mittelklasse (Instinct 3);
    # die Instinct-2-Familie ist Lite-Stufe am Speicherlimit.
    "Use the small round display of the Instinct 3 for a value of your choice, visible on every "
    "page.",
    # Die Erkennung laeuft heute NUR, wo ohnehin Pumpfoil behauptet wird (analysis/__init__.py:
    # `sport_class == "pumpfoil"`), zweifelt also keine anderslautende Profil-Einstellung an.
    # Jans Fall faellt damit durch. Detektor-Arbeit, braucht sein OK.
    "Sort a recording into the right sport from the data itself. If your profile says wing "
    "foiling but a session is clearly pumpfoil, it should be filed as pumpfoil without you "
    "having to say so.",
    "Numbers that only a phone on the board can give: how far the board pitched and rolled "
    "through a run, split by how long the run lasted — half a minute, a minute, five minutes, "
    "longer.",
    # Uebergang: heute FRAGT die Seite (s. `_brett_verdacht` in api/sessions.py), weil die
    # Eichung auf vier Beispielen von einem Fahrer steht. Jede Antwort ist ein Label; mit
    # genug davon wird aus der Frage eine Voreinstellung, und der Haken unten bleibt fuer die
    # Faelle, in denen sie danebenliegt (Jan, 24.09.2026).
    "Recognise on its own when the phone was mounted on the board, instead of asking you. The "
    "tick box stays for the times we get it wrong.",
    # Nutzerfrage im Community-Chat 27.09.2026 („Is it possible to save friends and view their
    # sessions?"), Jan hat dort geantwortet, es stehe auf der Roadmap.
    "Mark riders as friends and see their sessions in one place.",
    # Nutzerfrage im Community-Chat 28.09.2026 („dass man seine bisherigen Runs der Session auf der
    # Uhr scrollen kann … direkt am Wasser seine Runs (mit Kollegen) abgleichen"). Heute zeigt die
    # Uhr nur den letzten Lauf; Jan: „direkt auf der uhr ist aber auch ne gute idee".
    "Scroll through all runs of the session on your watch, not just the last one, to compare "
    "them with friends right at the water.",
    # Nutzermeldung 14.10.2026 (docs/TODO.md „Handy-Recorder: Puls vom Brustgurt"), erneut gefragt 27.11.2026.
    "Record heart rate from a Bluetooth chest strap with the phone recorder, on Android and iPhone.",
    # Vorschlag eines Team-Kapitaens im 1:1-Chat mit Jan (09.11.2026): Events weit im Voraus sehen, um sich
    # vorzubereiten. Heute zeigt /events nur kommende Events innerhalb von `EVENT_VORSCHAU`. Jan: „erstmal merken".
    "An event calendar, so you can see upcoming events well ahead and prepare for them.",
    # Feedback-Formular 13.11.2026 (ein Fahrer, /einstellungen): Startversuche auf den Datenseiten der Uhr neben den
    # Laeufen (heute zaehlt sie nur der Server, start_attempts_json), und ein Alarm, wenn der Puls wieder UNTER einen
    # Wert faellt (heute gibt es nur hrHigh). Jan: „mit aufnehmen in ideas / future development".
    "See your start attempts on the watch data screens, next to your runs.",
    "A heart-rate alarm that tells you when your pulse has dropped back below a value you choose, so you know you are "
    "ready for the next run.",
    # Vorschlag Fahrer A (1:1-Chat mit Jan, 13.11.2026); Jan: „Disable run detection for Wingfoil makes sense". (Fall 2026-11-13-v)
    # Der zweite Wunsch (Zuschneiden) gibt es schon unten auf der Session-Seite, Jan hat darauf verwiesen.
    "Choose per sport whether a session is split into runs, for example to keep a wing foil session as one "
    "continuous ride.",
    # Vorschlag eines Fahrers im Chat (12./13.11.2026, nach Testlaeufen fuer das Sprint-Event): Datenfeld mit der
    # schnellsten 100 m und der schnellsten Minute im letzten Lauf, einbaubar ueber ein Community-Layout. Jan daraus:
    # ein „Event-Modus", der die Wertungen des laufenden Events automatisch auf einer eigenen Datenseite zeigt.
    "Watch data fields for your fastest 100 m and fastest minute in the last run, to add to your own or a community "
    "layout.",
    "An event mode on the watch that shows the stats of the event you are taking part in on their own data page, "
    "automatically while the event runs.",
    # Vorschlag Fahrer A (1:1-Chat mit Jan, 23.11.2026); Jan: Zahlen gibt es schon unter Community › Foil-Stats, „a graph (Fall 2026-11-23-c)
    # of the distribution surely is some more information, i'll add it to the future ideas list". Fuer „alle Fahrer"
    # gelten die Grenzen der Foil-Statistik (nur Gesamtzahlen, mehr als drei Fahrer).
    "A chart of how your speed is spread out, for a session, for one foil of yours, or for a foil across all riders, "
    "to compare sessions and foils at a glance.",
    # Heart Rate Recovery (Wunsch eines Nutzers, 14.10.) stand hier ein paar Stunden — am selben Tag als
    # Pulsabfall 60/120 s in der Lauftabelle gebaut, steht im Changelog. Nicht wieder eintragen.
    # Der „private Modus" (Feedback #146) stand hier bis 25.09. — gebaut als „Ort verbergen",
    # steht seitdem im Changelog. Nicht wieder eintragen.
]

def _ver_tupel(v: str) -> tuple[int, ...]:
    """„1.1.26" -> (1, 1, 26). Fehlende/kaputte Stellen zaehlen als 0 — ein Vergleich soll nie
    an einem Tippfehler in einer Versionsangabe scheitern."""
    teile = []
    for t in (v or "").strip().split("."):
        ziffern = "".join(c for c in t if c.isdigit())
        teile.append(int(ziffern) if ziffern else 0)
    return tuple(teile)


def _neuer_als(a: str, b: str) -> bool:
    """Ist Version `a` neuer als `b`? Stellenweise numerisch, nicht als Text — „1.1.10" ist
    neuer als „1.1.9", was ein String-Vergleich genau falsch herum sieht (derselbe Fehler stand
    bis 18.08. im Zepp-Update-Hinweis, s. watch-zepp/CHANGELOG.md 1.0.6)."""
    ta, tb = _ver_tupel(a), _ver_tupel(b)
    laenge = max(len(ta), len(tb))
    ta += (0,) * (laenge - len(ta))
    tb += (0,) * (laenge - len(tb))
    return ta > tb


@router.get("/changelog")
def changelog(plattform: str = "", version: str = "",
              db: Session = Depends(get_db)) -> dict:
    """Der oeffentliche Changelog, gruppiert nach Tag — neueste zuerst.

    Stand bis zum 07.09.2026 als festes Array im PWA-Code (`Changelog.tsx`). Zwei Gruende fuer
    den Umzug in die Datenbank, beide von Jan:
      * Jede Textzeile brauchte einen NEUBAU der PWA. Jetzt ist ein neuer Punkt eine Zeile in
        `changelog_items`.
      * Im Code stand der 7. September zweimal und der 6. dreimal. Eine Zeile je PUNKT mit
        einem echten Datum macht das strukturell unmoeglich: hier wird nach `tag` gruppiert.

    `plattform` + `version` sind optional und fuer die NATIVEN Apps gedacht (Jans Idee): wer sie
    mitschickt, bekommt je Punkt ein `mit_update`-Kennzeichen — also „das bekommst du erst mit
    einem Update". Ausdrueckliche Vorgabe Jan: **nur in der Changelog-Ansicht zeigen, NICHT im
    Update-Hinweis** — der bleibt kurz.

    Die Rechnung „ist diese Version neuer als meine" macht bewusst der Server. Sonst haette jede
    der vier Apps ihren eigenen Versionsvergleich, und genau der ist schon einmal falsch gewesen.
    """
    from ..models import ChangelogItem

    plat = (plattform or "").lower().strip()
    zeilen = (db.query(ChangelogItem)
              .filter(ChangelogItem.entwurf == False)  # noqa: E712
              .order_by(ChangelogItem.tag.desc(), ChangelogItem.pos.asc(),
                        ChangelogItem.id.asc()).all())
    tage: list[dict] = []
    for z in zeilen:
        iso = z.tag.isoformat()
        if not tage or tage[-1]["date"] != iso:
            tage.append({"date": iso, "items": []})
        punkt: dict = {"text": z.text}
        # Store-Ereignisse („eingereicht", „freigegeben") tragen ihre Art mit, damit die Seite sie
        # ruhiger setzen kann als einen Funktionspunkt. Der Standard bleibt weg — ein Feld, das bei
        # 99 % der Zeilen „punkt" sagt, kostet nur Platz in der Antwort.
        if (z.art or "punkt") != "punkt":
            punkt["art"] = z.art
        if z.img:
            # Mehrere Bilder: ein Pfad je Zeile (12.11.2026). `img` bleibt das erste — die Apps zeigen nur eins.
            pfade = [x.strip() for x in z.img.splitlines() if x.strip()]
            punkt["img"] = pfade[0] if pfade else z.img
            if z.img_alt:
                punkt["img_alt"] = z.img_alt
            if len(pfade) > 1:
                punkt["bilder"] = [{"src": x, **({"alt": z.img_alt} if z.img_alt else {})} for x in pfade]
        # Welche Plattform braucht welche Version fuer diesen Punkt? IMMER mitschicken, nicht nur
        # bei einer Anfrage mit `plattform` — sonst steht auf /changelog ein Punkt, den nur eine
        # Uhr kann, ohne jeden Hinweis darauf (Jans Befund 11.09.2026). Leer = gilt ueberall
        # sofort (Web-/Server-Aenderungen sind mit dem Deploy da).
        if z.versionen:
            try:
                alle = json.loads(z.versionen) or {}
            except ValueError:
                alle = {}
            # Doppelte Marken zusammenfassen: "ios" und "apple" sind dieselbe Einreichung mit
            # derselben Nummer und ergaeben sonst zwei gleiche Abzeichen nebeneinander (dieselbe
            # Entdoppelung wie in der Live-Tabelle weiter unten).
            marken: list[dict] = []
            for k, v in alle.items():
                if not v:
                    continue
                # „web": Marke OHNE Nummer — die Seite ist immer aktuell. Noetig, sobald ein Web-Punkt
                # auch App-Versionen traegt: sonst sah er aus wie „nur in den Apps" (Jan, 02.10.2026,
                # Chat-Bilder). Wert beliebig wahr, z. B. true.
                if k == "web":
                    eintrag = {"name": "Web", "version": ""}
                else:
                    eintrag = {"name": PLATTFORM_NAMEN.get(k, k), "version": str(v)}
                if eintrag not in marken:
                    marken.append(eintrag)
            if marken:
                punkt["plattformen"] = marken
        # Kommt dieser Punkt fuer MEINE Plattform erst mit einer neueren Version?
        if plat and version and z.versionen:
            try:
                vs = json.loads(z.versionen) or {}
            except ValueError:
                vs = {}
            _v = vs.get(plat)
            noetig = _v.strip() if isinstance(_v, str) else ""   # „web": true traegt keine Nummer
            if noetig and _neuer_als(noetig, version):
                punkt["mit_update"] = noetig
        tage[-1]["items"].append(punkt)
    return {"days": tage, "latest": tage[0]["date"] if tage else ""}


def _noch_offen(abgelehnt: dict, live: list[dict]) -> bool:
    """Soll diese abgelehnte Fassung noch auf /changelog stehen?

    Vorgabe Jan (10.09.2026): „nur solange anzeigen solange keine neuere version approved wurde".
    Die Zeile erklaert, warum angekuendigte Punkte noch fehlen — sobald ein Nachfolger LIVE ist,
    erklaert sie nichts mehr und verschwindet. Das passiert damit von selbst, wenn `_APP_META`
    nach der Freigabe gesetzt wird; niemand muss hier eine Zeile von Hand wegraeumen (und keine
    bleibt aus Versehen stehen).

    Verglichen wird STELLENWEISE, weil eine Zeile zwei Nummern tragen kann („1.1.27 / 1.2.27" =
    Handy und Uhr). Erst wenn JEDE Live-Nummer ihre abgelehnte erreicht oder ueberholt hat, ist
    die Zeile erledigt — sonst stuende sie nicht mehr da, obwohl eine der beiden Spuren noch
    haengt. Passen die Anzahlen nicht zusammen (kaeme nur bei einer Umgruppierung vor), gilt der
    Vergleich der jeweils hoechsten Nummer.
    """
    zeile = next((r for r in live if r["name"] == abgelehnt["name"]), None)
    if zeile is None:                     # nichts live -> die Ablehnung ist die einzige Aussage
        return True
    aus = [x.strip() for x in str(zeile.get("version") or "").split("/") if x.strip()]
    weg = [x.strip() for x in str(abgelehnt.get("version") or "").split("/") if x.strip()]
    if not aus or not weg:
        return True
    if len(aus) != len(weg):
        aus, weg = [max(aus, key=_ver_tupel)], [max(weg, key=_ver_tupel)]
    # offen, solange MINDESTENS eine Spur noch hinter der abgelehnten Nummer liegt
    return any(_neuer_als(w, a) for a, w in zip(aus, weg))


# ------------------------------------------------- Stand je Sportart (19.10.2026) ----
# Das Buch liegt in `app/data/sportarten_stand.json` (Aufbau und Pflege-Regeln stehen dort oben in
# `_lies_mich`). Frisch je Aufruf gelesen: eine Aenderung an der Datei steht ohne Neustart auf
# /changelog. Ausgeliefert wird nur, was oeffentlich ist — `notiz`, `stufen` und `verlauf` bleiben
# intern (Notizen nennen Session-Nummern und Nutzer).
_SPORT_STAND = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "sportarten_stand.json")


def _datum_lang(iso: str) -> str:
    from datetime import date
    d = date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def _plattform_zeile(pl: dict) -> str:
    """{"web": "2026-10-19", "android": "1.1.44", "ios": ""} -> „website since October 19, 2026,
    Android 1.1.44, iOS coming next". Steht eine Version fest, kommt NUR die Nummer hinein — ob sie
    schon im Store, im Review oder erst gebaut ist, spielt hier keine Rolle (Jan, 19.10.2026)."""
    teile = []
    for key, name in (("web", "website"), ("android", "Android"), ("ios", "iOS")):
        if key not in pl:
            continue
        v = (pl.get(key) or "").strip()
        if not v:
            teile.append(f"{name} coming next")
        elif key == "web":
            teile.append(f"{name} since {_datum_lang(v)}")
        else:
            teile.append(f"{name} {v}")
    return ", ".join(teile)


def sport_stand_aufgeloest() -> dict:
    """Jede Sportart mit ihren Merkmalen: Gruppenstand, darueber die eigenen Abweichungen.

    Merkmale mit Status „nein" (passt nicht / nicht geplant) werden NICHT ausgeliefert (Jan,
    19.10.2026: „'does not apply' bitte weglassen je sportart, einfach nur auflisten was auch sinn
    macht und wenigstens proposed wurde"). Im Buch stehen sie weiter, damit es vollstaendig bleibt."""
    with open(_SPORT_STAND, encoding="utf-8") as f:
        buch = json.load(f)
    # `"oeffentlich": false` am Merkmal: steht im Buch, erscheint aber nicht auf /changelog (Jan, 20.10.2026
    # zur Autofahrt-Zeile: „ueberall raus aus der tabelle, das ist ueberall und auch nicht sonderlich interessant").
    merkmale = [m for m in buch["merkmale"] if m.get("oeffentlich", True)]
    sportarten = []
    for sp in buch["sportarten"]:
        gruppe = buch["gruppen"][sp["gruppe"]]
        werte = []
        for m in merkmale:
            e = dict(gruppe["merkmale"].get(m["id"]) or {})
            e.update((sp.get("merkmale") or {}).get(m["id"]) or {})
            text, seit = e.get("en", ""), e.get("seit")
            if e.get("plattformen"):
                # Je Oberflaeche konkret (Jan, 19.10.2026: „total distance … : website since <date>,
                # android 1.2.3, iOS 2.3.4"). Der Satz entsteht HIER, damit auch Apps, die nur `text`
                # anzeigen, ihn vollstaendig zeigen; `seit` entfaellt dann (stuende doppelt).
                text = text.rstrip(".") + ": " + _plattform_zeile(e["plattformen"]) + "."
                seit = None
            if e.get("status", "nein") == "nein":
                continue
            werte.append({"id": m["id"], "status": e["status"], "text": text, "seit": seit})
        sportarten.append({"id": sp["id"], "name": sp["en"], "gruppe": gruppe["en"], "merkmale": werte})
    # Fuer alle Sportarten gleich (Jan, 19.10.2026): eigener Abschnitt ueber den Sportarten.
    allgemein = []
    for m in buch.get("merkmale_allgemein", []):
        if not m.get("oeffentlich", True):
            continue
        e = (buch.get("allgemein") or {}).get("merkmale", {}).get(m["id"]) or {}
        text, seit = e.get("en", ""), e.get("seit")
        if e.get("plattformen"):
            text = text.rstrip(".") + ": " + _plattform_zeile(e["plattformen"]) + "."
            seit = None
        if e.get("status", "nein") == "nein":
            continue
        allgemein.append({"id": m["id"], "name": m["en"], "status": e["status"], "text": text, "seit": seit})
    return {"stand": buch["stand"], "status": buch["status_en"],
            "merkmale": [{"id": m["id"], "name": m["en"]} for m in merkmale], "sportarten": sportarten,
            "allgemein_titel": (buch.get("allgemein") or {}).get("en", "All sports"), "allgemein": allgemein}


@router.get("/sports")
def sports() -> dict:
    """Die EINE Sportartenliste (data/sportarten.json, 25.10.2026) fuer Web, Apps und Uhren: Reihenfolge, Gruppe,
    Kennzeichen, fertiges Anzeige-Profil und Namen in allen Sprachen. Oeffentlich, ohne Anmeldung — die Clients laden
    sie beim Start und behalten sie (Schluessel `version`); eine neue Sportart braucht so kein App-Update."""
    from ..sportarten import fuer_clients
    return fuer_clients()


@router.get("/sport-status")
def sport_status() -> dict:
    """Fuer /changelog: was kann die Auswertung je Sportart schon, was ist geplant."""
    return sport_stand_aufgeloest()



_SECURITY = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "security_reviews.json")


@router.get("/security-reviews")
def security_reviews() -> dict:
    """Fuer /changelog: was ein Security-Review geaendert hat (Jan, 29.10.2026). Bewusst NUR Erledigtes —
    Offenes oder bewusst Belassenes gehoert nicht auf eine oeffentliche Seite. Pflege: data/security_reviews.json."""
    with open(_SECURITY, encoding="utf-8") as f:
        return {"reviews": json.load(f)["reviews"]}


@router.get("/releases")
def releases(ohne_sport: bool = False) -> dict:
    """Was ist live, was liegt im Review, was wurde abgelehnt, was kommt als Naechstes.

    Fuer /changelog. Leere Listen blendet die Seite aus, `rejected` ist also nur zu sehen, solange
    wirklich etwas abgelehnt ist.
    """
    live = []
    for schluessel, name in GRUPPEN:
        versionen, laden = [], ""
        for p in schluessel:
            m = _APP_META.get(p) or {}
            v = (m.get("latest") or "").strip()
            if not v:
                continue
            if v not in versionen:      # Handy und Uhr tragen bei Apple dieselbe Nummer
                versionen.append(v)
            laden = laden or (m.get("store_url") or "")
        if versionen:
            live.append({"name": name, "version": " / ".join(versionen), "store_url": laden})
    # Die Website steht mit in der Liste, obwohl sie keine Versionsnummer hat: sie ist Teil
    # desselben Produkts, und die Aussage „hier braucht niemand auf einen Store zu warten" ist
    # fuer Nutzer die nuetzlichste Zeile der ganzen Tabelle (Jan, 05.09.).
    live.insert(0, {"name": "Website", "version": "always up to date",
                    "store_url": "", "note": "new things appear here first, without a store"})
    abgelehnt = [r for r in ABGELEHNT if _noch_offen(r, live)]
    # Bekannte Probleme mit ERZEUGTER Wartezeile — die Tage zaehlen von selbst weiter, damit
    # niemand ein Datum von Hand nachpflegen muss (und es dadurch veraltet).
    from datetime import date
    probleme = []
    for pr in BEKANNTE_PROBLEME:
        e = {"titel": pr["titel"], "text": pr["text"]}
        if pr.get("seit"):
            tage = (date.today() - date.fromisoformat(pr["seit"])).days
            e["note"] = (f"waiting for {pr.get('wartet_auf') or 'the store'} since "
                         f"{_datum(pr['seit'])} \u2014 {tage} days")
        probleme.append(e)
    return {"live": live,
            "review": _mit_note(IN_REVIEW, "review"),
            "rejected": _mit_note(abgelehnt, "rejected"),
            # Den Stand je Sportart bekommen die ausgelieferten Apps NICHT als Ersatzzeile: am 19.10.
            # kurz probiert, als Textliste in „Coming next" — Jan: „so ist das quatsch". Er kommt mit
            # dem naechsten App-Release als eigener Abschnitt (`/sport-status`). `ohne_sport` bleibt
            # als Parameter erlaubt (das Web schickt ihn), wirkt aber nicht mehr.
            "next": _mit_note(NAECHSTES, "next"),
            "ideen": IDEEN,
            "probleme": probleme}


# --------------------------------------------------------------------------------------
# Uhren-Qualitaet: was die Geraete bei uns wirklich abliefern
#
# Erzeugt von `scripts/uhren-qualitaet.py` (liest je Session die Rohpunkte, das dauert
# Minuten und gehoert deshalb NICHT in einen Request). Der Snapshot liegt als Datei im Repo
# und wird alle paar Wochen neu erzeugt; `stand` im JSON sagt, von wann er ist.
UHREN_JSON = os.path.join(os.path.dirname(__file__), "..", "..", "..",
                          "analyse", "uhren", "uhren-qualitaet.json")


@router.get("/watch-quality")
def watch_quality() -> dict:
    """Snapshot der Uhren-Auswertung fuer /watch-stats. Fehlt die Datei, bleibt es leer —
    die Seite blendet den Abschnitt dann aus, statt einen Fehler zu zeigen."""
    try:
        with open(UHREN_JSON, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"stand": "", "modelle": []}


@router.get("/latest")
def latest(platform: str = "") -> dict:
    """Neueste Store-Version je Plattform (ios|android). Werte werden manuell gepflegt.
    Die App vergleicht `latest` mit ihrer eigenen Bundle-Version und blendet ggf. einen
    nicht-blockierenden Hinweis ein (Hard-Gate optional ueber `min_supported`)."""
    m = _APP_META.get(platform.lower().strip())
    if not m:
        return {"latest": "", "min_supported": "", "store_url": ""}
    if platform.lower().strip() == "huawei-gt":
        return {**m, "fp": huawei_fp()}
    return dict(m)


# Signatur-Fingerabdruecke der HUAWEI-Uhren-App (Lite), die eine schon ausgelieferte Android-App noch nicht kennt — z. B. nach
# einem neuen Zertifikat (Huawei: auf Lite-Uhren hoechstens 127 Zeichen, unser P-384-Schluessel hat 148; 23.12.2026).
# server/.env: HUAWEI_WATCH_FP_ZUSATZ=<wert>,<wert>. Oeffentliche Werte, kein Geheimnis; die App prueft dieselben Formen
# (HuaweiBruecke.FP_FORM) und behaelt ihre eingebauten.
_FP_FORM = re.compile(r"org\.pumpfoil\.gt_[A-Za-z0-9+/]{40,200}={0,2}|[0-9A-Fa-f]{64}")


def huawei_fp() -> list[str]:
    roh = [x.strip() for x in os.environ.get("HUAWEI_WATCH_FP_ZUSATZ", "").split(",")]
    return [x for x in roh if _FP_FORM.fullmatch(x)][:5]

# Zeichenfolgen, an denen sich ein Crawler selbst zu erkennen gibt. Die Liste muss NICHT
# vollstaendig sein und soll es auch nicht: wer sich nicht meldet, faellt ohnehin nicht auf,
# weil er unser JS nicht ausfuehrt und diesen Endpunkt damit nie erreicht. Sie trennt nur die
# wenigen, die rendern (Googlebot und Verwandte), von den Menschen.
_BOT_KENNUNGEN = (
    "bot", "crawl", "spider", "slurp", "curl", "wget", "python-requests", "headless",
    "lighthouse", "pingdom", "uptime", "monitor", "preview", "scrape", "fetcher",
)


def _ist_bot(ua: str) -> bool:
    u = ua.lower()
    return any(k in u for k in _BOT_KENNUNGEN)


@router.post("/hit")
def seiten_aufruf(request: Request, db: Session = Depends(get_db)) -> dict:
    """Ein Seitenaufruf der laufenden Website. Oeffentlich, ohne Anmeldung.

    Gezaehlt wird EINE Zahl je Tag (models.PageHit) — keine Adresse, keine Kennung, kein Verlauf.
    Aufgerufen wird das aus dem JS der Seite, nicht vom Server abgeleitet: im Zugriffs-Log sind
    87 % der `GET /` unsere eigenen Pruefungen, und wiederkehrende Besucher holen die Huelle aus
    dem Service-Worker-Cache, tauchen dort also gar nicht auf.

    Fehler hier duerfen nichts kippen — es ist ein Zaehler, kein Dienst.
    """
    art = "bot" if _ist_bot(request.headers.get("User-Agent") or "") else "web"
    heute = datetime.now(timezone.utc).date()
    try:
        # Erst anlegen (falls der Tag neu ist), dann hochzaehlen. Das Hochzaehlen passiert ATOMAR
        # in SQL, nicht in Python: mit vier Workern gingen sonst Aufrufe verloren.
        db.execute(pg_insert(models.PageHit)
                   .values(tag=heute, art=art, zahl=0)
                   .on_conflict_do_nothing(constraint="uq_page_hit"))
        db.execute(update(models.PageHit)
                   .where(models.PageHit.tag == heute, models.PageHit.art == art)
                   .values(zahl=models.PageHit.zahl + 1))
        db.commit()
    except Exception:
        db.rollback()
    return {"ok": True}
