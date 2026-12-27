"""Nutzer-Einstellungen (frei als JSON), z. B. Farbskala-Grenzen."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from .deps import current_user

router = APIRouter(prefix="/api/settings", tags=["settings"])

# Gültige Datenfeld-IDs (gemeinsamer Katalog mit Web + Uhr). 0 = leer/aus.
# 0-13 Live-Felder, 14-21 Lauf-Felder. Bis 28.09.2026 stand hier range(0, 21): Feld 21 („Letzter Lauf:
# Max Puls") fiel beim Speichern einer klassischen Seite stumm weg, waehrend layouts.py es laengst kannte.
VALID_FIELD_IDS = set(range(0, 24))   # 22/23: Strecke/Zeit aller Laeufe (28.09.2026)
# Default: eine Ansicht mit Speed(3s) + Puls.
DEFAULTS = {
    "speed_min": 8, "speed_max": 25, "speed_auto": True, "views": [[1, 2, 0]],
    "colorByValue": False,
    # Auto-Start der Aufnahme, sobald man losfährt (GPS-Geschwindigkeit). Default an.
    "auto_start": True,
    # Auf der Spot-Karte als „gerade aktiv" mitzaehlen (Jan, 14.10.2026: „im profil ausstellbar").
    # Wirkt NUR auf die gruenen Spots, nicht auf den Gesamtzaehler „N gerade am Pumpen".
    "show_active_spot": True,
    # Aufzeichnungsmodus: full | lite | gps (für speicherarme Uhren).
    "record_mode": "full",
    # Wassersperre auf der Uhr: "auto" = die Uhr entscheidet selbst (Zepp z. B. nur ab drei
    # Tasten, weil man sich sonst aussperrt) | "on" | "off". Je Uhr uebersteuerbar
    # (device_tokens.water_lock) — anders als `stop_mode` ist das eine Eigenschaft des Geraets.
    "water_lock": "auto",
    # Wie eine Aktion auf der UHR ausgeloest wird, die heute ZWEI SEKUNDEN HALTEN verlangt
    # (Aufnahme beenden, Verwerfen): "hold" = halten wie bisher (Default), "press" = ein Druck
    # genuegt. Gilt fuer ALLE eigenen Uhren, nicht je Geraet — Jans Vorgabe: eine Gewohnheit hat
    # man als Mensch, nicht als Uhr.
    # Anlass (01.09., Nutzer Fahrer A): auf seiner Garmin ist der lange Druck auf START mit „Mann (Fall 2026-09-01-d)
    # ueber Bord" belegt, unser Menue war damit nicht erreichbar. Und es gibt Leute, die den
    # kurzen Druck schlicht gewohnt sind. Default bleibt bewusst "hold" (Jan: „ich mag das nicht").
    "stop_mode": "hold",
    # Aktivitätstyp der Garmin-FIT-Session (Garmin-Connect-Kategorie): pumpfoil | surfing | openwater.
    # Default "pumpfoil" (generic + Freiwasser-SubSport + Name "Pumpfoil") — so steht es seit dem
    # 20.07.2026 auch im Changelog ("set as the default for everyone"). Der Default hier war aber
    # weiter "surfing": die 103 bestehenden Nutzer bekamen den Wert per Backfill gesetzt, alle
    # OHNE Eintrag (44, u. a. alle neu registrierten) fielen weiter auf Surfen zurück. Genau das
    # hat ein Nutzer gemeldet ("your app says surfing ... could you change it to pumpfoil?").
    "activity_type": "pumpfoil",
    # Puls-Zonen (5 Zonen = 6 Grenzen, bpm) fuer die farbigen Ring-/Balken-Elemente in eigenen
    # Uhr-Layouts. WARUM im Profil und nicht von der Uhr (Vorgabe Jan, 26.08.): die Zonen des
    # Nutzers lassen sich nur auf Garmin (`UserProfile.getHeartRateZones`) und Zepp OS 4.2
    # (`Workout.getUserHrZoneSettings`) auslesen — Wear OS und Apple Watch haben dafuer KEINE
    # oeffentliche Schnittstelle. Eine Anzeige, die je nach Uhr anders faerbt, waere schlimmer als
    # eine, die ueberall gleich ist. Also EINE Quelle: das Profil.
    # None = noch nie gesetzt -> der Server liefert einen Vorschlag aus dem eigenen gemessenen
    # Hoechstpuls (s. `hr_zones_default`), den man dann anpassen kann.
    "hr_zones": None,
    # Geschwindigkeits-Zonen, genau wie die Puls-Zonen: sechs Grenzen (Z1-unten … Z5-obergrenze,
    # km/h). Sie faerben BEIDES — die Zahl (Schalter „Werte farbig") und die Wert-Grafiken in
    # freien Layouts. Vorher gab es dafuer zwei getrennte Skalen: fest verdrahtete Stufen
    # 12/16/20 fuer die Zahl und die Alarmspanne speed_min…speed_max fuer die Grafik. Auf
    # derselben Seite konnte die Zahl gruen und der Ring daneben gelb sein.
    # None = noch nie gesetzt -> Vorschlag aus der eigenen gefahrenen Geschwindigkeit
    # (s. `speed_zones_default`).
    "speed_zones": None,
    # Vibrationsalarm bei Speed-Schwellen (km/h, 0 = aus). BEWUSST getrennt von speed_zones:
    # der Alarm ist ein Zielfenster, die Zonen sind eine Farbskala.
    "alarm_enabled": False,
    "speed_high": 0, "speed_low": 0,
    "alarm_pattern_high": "short2", "alarm_pattern_low": "long2",
    # Dritte Schwelle: PULS (bpm, 0 = aus). Wunsch Jan 10.09.2026 — beim Pumpen ist der Puls
    # oft der ehrlichere Anhaltspunkt als die Geschwindigkeit. Bewusst nur eine OBERE Grenze:
    # „zu langsam" merkt man selbst, „zu hoch im Puls" nicht.
    "hr_high": 0, "alarm_pattern_hr": "short1",
    # Vierte und fuenfte Schwelle: LAUFSTRECKE und LAUFZEIT waehrend eines Laufs (Wunsch von
    # Fahrer A am 19.09.2026, Erweiterung von Jan). Anders als Speed und Puls sind das keine (Fall 2026-09-19-k)
    # Grenzwerte, die man ueber- oder unterschreitet, sondern MARKEN, die man erreicht — deshalb
    # je ein eigener Modus:
    #   "once"  = NUR BEI dieser Marke, einmal je Lauf (der Ansporn, 100 m zu knacken)
    #   "every" = ALLE 100 m / alle 30 s, also bei jedem Vielfachen
    # Die Oberflaeche sagt „nur bei 100 m" bzw. „alle 100 m" — bewusst nicht „einmalig/
    # wiederholt": das las sich wie die Zahl der Vibrationen statt wie die Marke. Jan,
    # 19.09.2026: „fortlaufend will das niemand der 100m schon geschafft hat und dann 3km
    # weiter foilt."
    # Beide zaehlen JE LAUF und beginnen bei jedem neuen Lauf von vorn; ausserhalb eines Laufs
    # passiert nichts. 0 = aus. Alle fuenf Alarme laufen unabhaengig nebeneinander.
    "run_dist_m": 0, "run_dist_mode": "once", "alarm_pattern_dist": "short1",
    "run_time_s": 0, "run_time_mode": "once", "alarm_pattern_time": "short2",
    "alarm_repeat": "once",  # "once" = einmalig beim Überschreiten | "continuous" = dauerhaft
    # Nur bei "continuous": Abstand der Wiederholungen in Sekunden, solange die Schwelle noch
    # ueber-/unterschritten ist. Vorher eine Konstante von 3 s auf der Uhr.
    "alarm_repeat_s": 5,
    "alarm_default": "foil",  # Uhr-Vorwahl bei aktivem Alarm: "foil" = Standard-Foil | "fixed" = feste Werte
    # Push-Benachrichtigungen je Typ (Default: alle an). Erweiterbar.
    "notify_prefs": {"like": True, "analyzed": True, "record": True},
    # Start-Erfolgsquote: ein erkannter Lauf UNTER dieser Distanz zählt als (misslungener)
    # Startversuch, darüber als erfolgreich. Subjektiv -> pro Nutzer einstellbar.
    "start_threshold_m": 20,
    # Off-Foil-Screen (kurz nach Lauf-Ende): Uhrzeit + letzter-Lauf-Distanz + -Dauer.
    "off_foil_view": [12, 17, 16],
    # Pausen-Ansicht (Dümpeln ZWISCHEN den Läufen, nach dem Off-Foil-Screen):
    # Uhrzeit + Läufe-Anzahl + Puls. War auf allen Uhren hartcodiert -> jetzt konfigurierbar.
    "pause_view": [12, 20, 2],
    # Seitenreihenfolge der On-Foil-Ansichten, klassische 3-Feld-Seiten und eigene Layouts
    # FREI GEMISCHT (Jan): ein Eintrag ist entweder [a,b,c] (3 Feld-IDs) oder eine Zahl
    # (watch_layouts.id). `views` bleibt daneben als reine 3-Feld-Liste bestehen — alte Clients
    # (Uhr-Apps) lesen weiter nur die und sehen dadurch nie halbe Layouts.
    "pages": None,
    # Off-Foil-/Pausen-Screen alternativ als eigenes Layout statt 3 Datenfelder (null = Felder).
    # LEGACY: tragen ab F3 nur noch den ERSTEN Screen des jeweiligen Satzes — 1.0.66 im Store liest
    # genau einen Eintrag, eine Liste würde dort als Feld-ID gelesen und Müll zeichnen.
    "off_foil_layout_id": None,
    "pause_layout_id": None,
    # F3: beliebig viele Screens JE ZUSTAND, gemischt wie `pages` (3-Feld-Seite oder Layout-ID).
    # off_foil = Aufnahme läuft, aber kein Lauf (inkl. Dümpeln); pause = MANUELL pausiert.
    "off_foil_pages": None,
    "pause_pages": None,
    # Darf man in off_foil/pause auch die übrigen Seiten durchblättern? Default JA — sonst verliert
    # ein Nutzer, der nichts konfiguriert hat, Seiten, die er heute erreicht (Einwand Jan).
    # Aus = strenges Modell: je Zustand nur die zugehörigen Screens.
    "browse_all_pages": True,
    # Standard-Sportart für NEUE Sessions (docs/sport-classification.md) — wie das Standard-Foil.
    # Wer überwiegend Wingfoil aufzeichnet, lädt damit direkt in die richtige Kategorie hoch und muss
    # nichts nachträglich zuordnen. Wirkt nur beim Anlegen; bestehende Sessions bleiben unberührt.
    "default_sport_class": "pumpfoil",
    # Standard-Ansicht der Ranglisten (Community, Team-Vergleich, Events), 08.11.2026 (Jan): "" = Pumpfoil wie bisher,
    # sonst eine Sportart oder eine Mischung wie "pumpfoil+foil_scoot" (app/sportmix.py). Nur Anzeige, keine Daten.
    "rangliste_sport": "",
    # Tempo-Verteilung (01.12.2026, Wunsch eines Nutzers: „a star to add it … by default"): markierte Foils, die im
    # Vergleichs-Menue gleich als „Alle Fahrer auf …" stehen, ohne Suche. Hoechstens 20 Foil-IDs.
    "tempo_merk_foils": [],
    # Equipment je Sportart (19.10.2026, app/equipment_sport.py): {sportart: {foil_id, board_id,
    # stab_id, mast_len_cm}}. Greift beim Anlegen und beim Umstellen der Sportart, nur fuer
    # Felder, die niemand von Hand gesetzt hat.
    "equipment_je_sport": {},
    # Sportarten, die man an der Uhr waehlen kann (19.10.2026, Jan: „wo kann ich einstellen dass ich
    # auch wingfoil als Auswahl haben moechte"). Die Standard-Sportart ist immer dabei. Leer = wie
    # bisher die im letzten Jahr gefahrenen (devices.sportarten_fuer_uhr).
    "my_sports": [],
    # Zusatz-Sportarten der Uhr ausserhalb der oeffentlichen Liste (Tanzen, nur Admins — app/uhrsensoren.py).
    "uhr_sport_extra": [],
    # Suunto (19.10.2026): Sportmodus (Cloud-activityId als Text) -> Sportart. Leer = Standard-Sportart.
    "suunto_sport_je_modus": {},
    # Polar + COROS genauso (19.10.2026): Modus (Polar: Name, COROS: sportType) -> Sportart.
    "polar_sport_je_modus": {},
    "coros_sport_je_modus": {},
    # Garmin genauso (05.11.2026): Profil (z. B. „OTHER", „INDOOR_CARDIO") -> Sportart.
    "garmin_sport_je_modus": {},
    # Not-Aus für die dynamischen Layouts auf der Uhr (Stufe 3 des Sicherheitsnetzes, pro Nutzer).
    # Aus = die Uhr fährt die alte statische Logik, ohne App-Update.
    "layouts_enabled": True,
    # Eigene Foils (Foil.ids) + Standard-Foil (eine davon). foil_id je Session überschreibbar.
    "my_foils": [],
    "foil_id": None,
    # Restliches Setup — jede Komponente 1:1 wie Foils: „meine" markieren + einen Default,
    # je Session überschreibbar. KEIN kombiniertes Setup-Objekt (man wechselt real meist nur
    # Stab oder Shim). Stab = Katalog (stabs), Mast/Shim = reine Werte, Board = eigene Einträge
    # (Tabelle boards, deshalb hier nur der Default).
    "my_stabs": [],
    "stab_id": None,
    "my_masts": [],       # Mastlängen in cm, z. B. [75, 85]
    "mast_len_cm": None,
    "my_shims": [],       # Shim-Gradzahlen, z. B. [-1, 0, 0.5, 1, 2]
    "shim_deg": None,
    "board_id": None,
    # Homespot (Spot-Name). "" -> automatisch Spot der letzten Session.
    "homespot": "",
    # Nationalitaet (ISO 3166-1 alpha-2, z. B. "DE"), freiwillig (Jan, 02.11.2026). "" = nicht angegeben. Erscheint als
    # Flagge in den Bestenlisten und ihren Teilen-Bildern — nur bei denen, die es selbst eingestellt haben.
    "land": "",
    # Wurde die Nationalitaet je bewusst gesetzt (auch „nicht angeben")? Der Einrichtungs-Assistent schlaegt sonst das
    # Land zur Sprache vor (Jan, 03.11.2026) — ohne diese Marke kaeme der Vorschlag nach „nicht angeben" wieder.
    "land_gewaehlt": False,
    # Körpergewicht (kg) — optional. 0 = nicht angegeben. NICHT nur "für später": es bestimmt
    # heute schon die Alarmgrenzen je Foil (`foil_physics.alarm_speeds`), und wer nichts angibt,
    # bekommt stillschweigend 95 kg vorgesetzt (s. `devices._foil_alarm_list`).
    "weight_kg": 0,
    # Gewicht in den eigenen Sessions fuer ANDERE verbergen (Opt-out, Jan 06.10.2026: sichtbar ist
    # der Standard, weil die Leistung es ohnehin schon verwendete). Der Besitzer sieht es immer.
    "weight_hidden": False,
    # Handgelenk der Uhr und Stance (10.10.2026, docs/GROUND-TRUTH.md §4): zusammen sagen sie, ob
    # die Uhr an der VORDEREN oder HINTEREN Hand sitzt — der Haupt-Stoerfaktor der Pump-Erkennung
    # am Handgelenk. "" = nicht angegeben. Privat (nicht auf der Foiler-Seite), aendert nichts an
    # der Analyse; es soll nur die gesammelten Daten spaeter danach aufteilbar machen.
    "watch_wrist": "",    # "left" | "right"
    "stance": "",         # "regular" (linker Fuss vorn) | "goofy" (rechter Fuss vorn)
    # Einrichtungs-Assistent (/onboarding, noch nicht verlinkt): wann er durchlaufen wurde.
    # None = noch nie. Reiner MERKER, damit eine spätere Weiche neue Konten genau einmal
    # dorthin leiten kann — er schaltet von sich aus nichts. Form: {"done_at": ISO, "version": n};
    # die Version, damit ein späterer, erweiterter Ablauf sich von diesem unterscheiden lässt.
    "onboarding": None,
    # Was auf der oeffentlichen Foiler-Seite (`/foiler/<id>`) steht. Vorgabe Jan (08.09.2026):
    # standardmaessig Anzeigename, Beitrittsdatum, Uhr, Foil, Homespot und die allgemeinen
    # Rekorde ueber alle Foils — Rekorde fest auf ein Jahr, ohne Fensterwahl.
    #
    # Name und Avatar haben KEINEN Schalter: sie sind die Identitaet der Seite, und sie stehen
    # ohnehin unter jeder Session im Feed. Alles andere kann der Nutzer einzeln abschalten,
    # `enabled: False` nimmt die Seite ganz weg.
    #
    # Was hier bewusst FEHLT: eine Session-Liste. Produktentscheidung vom 04.09.2026 — aus
    # gebuendelten Sessions einer Person liest man Spot, Wochentage und Uhrzeiten ab, also ein
    # Bewegungsprofil. Wer hier „nur mal eben" eine Liste ergaenzt, baut genau das, was
    # abgelehnt wurde.
    "public_profile": {
        "enabled": True,
        "join": True,
        "watch": True,
        "foil": True,
        "homespot": True,
        "records": True,
        # Nachgezogen am 08.09.2026 (Jan): Medien an eigenen Sessions, Spots mit eigener
        # Beschreibung und die letzten FUENF Sessions. Alle drei vorbelegt an — sie zeigen
        # nichts, was nicht schon im Community-Feed mit Name und Spot steht.
        "media": True,
        "spots": True,
        "sessions": True,
        # Rekorde, die er aktuell haelt (community-weit + je Spot, 12 Monate).
        "titles": True,
        # Link auf den eigenen (freigegebenen) YouTube-Kanal.
        "channel": True,
    },
    # „ORT VERBERGEN" (25.09.2026) — die Voreinstellung fuer ALLE eigenen Aufnahmen. Je Aufnahme
    # laesst sie sich in beide Richtungen uebersteuern (`sessions.ort_sichtbarkeit`).
    #
    # Sie gilt RUECKWIRKEND, und das ist der Punkt: wer den Schalter aus Sorge umlegt, meint
    # alles, was schon oben ist — ein Schalter, der nur fuer kuenftige Aufnahmen greift, waere
    # fuer genau diesen Menschen wertlos. Moeglich ist das, weil nicht die Daten geaendert
    # werden, sondern nur ihre Ausgabe (s. app/ortverbergen.py).
    "hide_location": False,
    # „UHRZEIT VERBERGEN" (17.11.2026, Wunsch Fahrer A, app/zeitverbergen.py): andere sehen von den eigenen Sessions nur den (Fall 2026-11-17-j)
    # TAG, nicht die Uhrzeit. Rueckwirkend wie „Ort verbergen", nur in der Ausgabe; der Besitzer sieht immer die echte Zeit.
    # In der Oberflaeche als Einwilligung „Uhrzeit anzeigen" (Haken = sichtbar, Standard).
    "hide_time": False,
    # Kommentare unter den eigenen Sessions abschalten (02.11.2026, app/kommentare.py). Aus = fuer alle ausgeblendet.
    "comments_off": False,
    # Nicht an globalen Events teilnehmen (06.11.2026, teams.global_aus): fehlt dann in deren Bestenlisten, Team-Wertung
    # und Gesamtsummen — auch in schon beendeten (dort nur in der Ausgabe, Raenge rutschen nach).
    "global_events_aus": False,
    # Wertungsklasse fuer Bestenlisten-Filter (10.11.2026, teams.wertungsklassen): "" = keine Angabe (Standard),
    # "w" Frauen, "m" Maenner, "nb" nicht-binaer/divers. Freiwillig, selbst gewaehlt, nie geprueft.
    "wertungsklasse": "",
}

# Schalter der oeffentlichen Foiler-Seite (ohne `enabled`, das steht fuer die ganze Seite).
# --- Wer wird zum Einrichtungs-Assistenten geleitet? -------------------------------------------
#
# SCHARF seit dem 11.09.2026, 09:45 UTC (Jan: „dann jetzt in der pwa live schalten").
#
# Der Wert ist ein DATUM, und das ist der ganze Sicherheitsmechanismus: nur Konten, die NACH
# diesem Zeitpunkt angelegt wurden, werden zum Assistenten geleitet. Die naheliegende Bedingung
# „Merker fehlt" waere ein Unfall gewesen — nachgemessen am 11.09.2026 hatten 497 von 498 Konten
# keinen Merker, darunter 248 mit eigenen Sessions und 395 mit gepairter Uhr. Die haetten alle
# beim naechsten Laden einen Einrichtungs-Assistenten vor der Nase gehabt, nach Wochen des
# Fahrens. Bestehende Konten sind durch den Stichtag dauerhaft aussen vor; freiwillig kommen sie
# ueber den Knopf im Profil hinein (ganz unten, ueber „Daten & Konto").
#
# Die Uhrzeit ist mit Absicht kein Mitternacht: das juengste Konto entstand am selben Tag
# 09:31 UTC, eine Stichzeit um 00:00 haette also Leute erwischt, die sich Stunden vorher
# registriert und schon alles eingerichtet hatten. Bei rund 8 Registrierungen am Tag ist das
# kein theoretischer Fall. Sie darf aber auch nicht in der ZUKUNFT liegen, sonst ist die Weiche
# faktisch aus und die Konten aus dem Zwischenfenster sind dauerhaft ausgenommen — genau das hat
# `test_onboarding_weiche_stichtag` beim Scharfstellen gefangen (erster Versuch 10:00 UTC,
# eingetragen um 09:57). Der Wert liegt jetzt sicher zwischen der letzten Registrierung (09:31)
# und dem Zeitpunkt des Deploys.
#
# `None` schaltet die Weiche wieder komplett aus (niemand wird geleitet); der Assistent bleibt
# dann nur ueber /onboarding und den Profil-Knopf erreichbar.
ONBOARDING_AB: datetime | None = datetime(2026, 9, 11, 9, 45, 0, tzinfo=timezone.utc)


def onboarding_faellig(user: models.User) -> bool:
    """Soll dieses Konto zum Einrichtungs-Assistenten geleitet werden?

    Drei Bedingungen, alle noetig: der Stichtag ist ueberhaupt gesetzt (sonst ist die Weiche
    aus), das Konto ist danach entstanden, und der Assistent wurde noch nicht beendet. Der
    Merker entsteht nur durch „Fertig" oder „Nicht mehr zeigen" — „Spaeter fortsetzen" laesst
    ihn absichtlich leer, damit der Assistent beim naechsten Login wieder angeboten wird (gegen
    eine Endlosschleife INNERHALB einer Sitzung schuetzt der Client, nicht dieser Wert).
    """
    if ONBOARDING_AB is None:
        return False
    erstellt = user.created_at
    if erstellt is None:
        return False
    if erstellt.tzinfo is None:                      # Altbestand ohne Zeitzone
        erstellt = erstellt.replace(tzinfo=timezone.utc)
    if erstellt < ONBOARDING_AB:
        return False
    return not (_merged(user).get("onboarding") or None)


PUBLIC_PROFILE_KEYS = ("join", "watch", "foil", "homespot", "records", "media", "spots",
                       "sessions", "titles", "channel")

# Bekannte Push-Typen (Quelle der Wahrheit, auch im Frontend gespiegelt).
# chat: fehlte bis 18.10.2026 — chat.py fragt push.wants(…, "chat"), der Schalter (Web + Apps) wurde aber
# beim Speichern verworfen, Chat-Push liess sich also nie abschalten.
NOTIFY_TYPES = ("like", "analyzed", "record", "friend", "chat", "comment", "referee")   # friend: Anfragen + „pumpt gerade" (15.10.2026)
# comment: der Schalter stand seit 02.11. im Web, wurde aber hier verworfen (22.11.2026 nachgezogen).
# referee: neue Pruefbitten im Referee Board (Jan 22.11.2026: Admins bekommen sie bei allen Events, „solange man das
# getrennt ausschalten kann im profil").

# Erlaubte Vibrationsmuster + Modi (IDs identisch mit Web + Uhr).
ALARM_PATTERNS = {"short1", "short2", "long2", "lsl"}
ALARM_REPEATS = {"once", "continuous"}
# Marken-Alarme (Strecke/Zeit): einmal je Lauf oder bei jedem Vielfachen.
MARKE_MODI = {"once", "every"}
ALARM_DEFAULTS = {"foil", "fixed"}


def _merged(user: models.User) -> dict:
    stored = json.loads(user.settings_json) if user.settings_json else {}
    return {**DEFAULTS, **stored}


def uhr_hand(settings: dict) -> str | None:
    """"front" / "back" = Uhr an der vorderen / hinteren Hand, None = nicht bekannt.
    Regular steht mit dem linken Fuss vorn, also ist links die vordere Hand; goofy umgekehrt."""
    w, st = settings.get("watch_wrist"), settings.get("stance")
    if w not in ("left", "right") or st not in ("regular", "goofy"):
        return None
    return "front" if (w == "left") == (st == "regular") else "back"


def _clean_hr_zones(v) -> list | None:
    """Sechs aufsteigende Puls-Grenzen (Z1-Untergrenze … Z5-Obergrenze), 60…240 bpm.

    Nicht plausibel = None (also „nimm den Vorschlag"), statt halb gueltige Grenzen zu speichern:
    eine Zone, die bei 0 anfaengt oder ruecklaeufig ist, faerbt den Ring sinnlos.
    """
    if not isinstance(v, (list, tuple)) or len(v) != 6:
        return None
    try:
        z = [int(round(float(x))) for x in v]
    except (TypeError, ValueError):
        return None
    if any(x < 60 or x > 240 for x in z):
        return None
    if any(z[i] >= z[i + 1] for i in range(5)):
        return None
    return z


# Rueckfall-Zonen, wenn nichts gemessen und nichts eingestellt ist. Bewusst so gewaehlt, dass die
# ersten drei Grenzen den fest verdrahteten Stufen von vorher entsprechen (12/16/20 km/h) — wer die
# Farben gewohnt ist, sieht dasselbe; nur der frueher pauschal rote Bereich ab 20 km/h teilt sich
# jetzt in orange (Z4) und rot (Z5).
SPEED_ZONES_FALLBACK = [8, 12, 16, 20, 24, 28]


def _clean_speed_zones(v) -> list | None:
    """Sechs aufsteigende Geschwindigkeits-Grenzen (Z1-Untergrenze … Z5-Obergrenze), 1…80 km/h.

    Wie bei den Puls-Zonen: nicht plausibel = None (= „nimm den Vorschlag"), statt halb gueltige
    Grenzen zu speichern.
    """
    if not isinstance(v, (list, tuple)) or len(v) != 6:
        return None
    try:
        z = [int(round(float(x))) for x in v]
    except (TypeError, ValueError):
        return None
    if any(x < 1 or x > 80 for x in z):
        return None
    if any(z[i] >= z[i + 1] for i in range(5)):
        return None
    return z


def speed_zones_default(db: Session, user: models.User) -> list:
    """Vorschlag aus der EIGENEN gefahrenen Geschwindigkeit: 8 km/h bis zum persoenlichen Maximum,
    in fuenf gleiche Stufen geteilt.

    Anker ist das 90.-Perzentil der Session-Maxima, nicht das absolute Maximum: ein einzelner
    GPS-Ausreisser (Doppler-Burst) wuerde die Skala sonst dauerhaft verziehen, und dann steht die
    Grafik nie mehr im roten Bereich. Untergrenze fest bei 8 km/h — darunter gleitet niemand.
    Zu wenig Daten -> SPEED_ZONES_FALLBACK.
    """
    werte = [float(v) * 3.6 for (v,) in
             (db.query(models.AnalysisResult.max_speed_mps)
                .join(models.Session, models.Session.id == models.AnalysisResult.session_id)
                .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True))
                .all())
             if v is not None and 0 < float(v) * 3.6 < 80]
    if len(werte) < 3:
        return list(SPEED_ZONES_FALLBACK)
    werte.sort()
    hi = int(round(werte[min(len(werte) - 1, int(len(werte) * 0.9))]))
    if hi < 14:          # unplausibel niedrig (nur Anfahrten/kein echter Lauf)
        return list(SPEED_ZONES_FALLBACK)
    if hi > 60:
        hi = 60
    lo = SPEED_ZONES_FALLBACK[0]
    return [int(round(lo + (hi - lo) * i / 5.0)) for i in range(6)]


def hr_zones_default(db: Session, user: models.User) -> list:
    """Vorschlag aus dem EIGENEN gemessenen Hoechstpuls: 50/60/70/80/90/100 % davon.

    Wir kennen kein Alter (und fragen es nicht), aber den hoechsten je gemessenen Puls haben wir
    aus den Sessions (`metrics_json.max_hr`). Der ist als Anker besser als jede Altersformel — und
    wer nie mit Pulsgurt gefahren ist, bekommt 190 als neutralen Startwert und stellt selbst ein.
    Bewusst der KLASSISCHE Fuenf-Zonen-Schnitt, damit die Farben dasselbe bedeuten wie in jeder
    anderen Trainings-App.
    """
    hoechster = 0
    rows = (db.query(models.AnalysisResult.metrics_json)
            .join(models.Session, models.Session.id == models.AnalysisResult.session_id)
            .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True))
            .all())
    for (mj,) in rows:
        if not mj:
            continue
        try:
            v = (json.loads(mj) or {}).get("max_hr")
        except ValueError:
            continue
        if isinstance(v, (int, float)) and 60 < v < 240:
            hoechster = max(hoechster, int(v))
    # Nur ein PLAUSIBLER Messwert taugt als Anker. Gemessen am 26.08. ueber alle 141 Nutzer mit
    # Pulsdaten: 52 haben ein Maximum unter 150 bpm, drei davon unter 70 — das sind Sessions ohne
    # Gurt bzw. Handgelenks-Werte, die nie eine Belastung gesehen haben, kein echtes Maximum.
    # Nimmt man die als „100 %", steht die Grafik dauerhaft im roten Bereich. Also erst ab 150
    # glauben, darunter 190 als neutraler Startwert — der Nutzer stellt es ohnehin selbst ein.
    max_hr = hoechster if hoechster >= 150 else 190
    # Untergrenze von Z1 FEST bei 60 bpm (Jans Vorgabe 26.08.), nicht 50 % des Maximums: die
    # Grafik soll schon unter leichter Belastung etwas anzeigen, und ein Ruhepuls liegt bei den
    # meisten unter 50 % vom Maximum — mit 95 als Untergrenze blieb der Ring beim Dümpeln leer.
    # Die oberen fünf Grenzen bleiben der klassische 60/70/80/90/100-%-Schnitt.
    return [60] + [int(round(max_hr * p)) for p in (0.6, 0.7, 0.8, 0.9, 1.0)]



def _clean_views(views) -> list | None:
    """Validiert views = Liste von Ansichten, je bis zu 3 Feld-IDs."""
    if not isinstance(views, list):
        return None
    out = []
    for v in views[:12]:  # max 12 Ansichten
        if not isinstance(v, list):
            continue
        fields = [int(x) for x in v[:3] if isinstance(x, (int, float)) and int(x) in VALID_FIELD_IDS]
        while len(fields) < 3:
            fields.append(0)
        if any(f != 0 for f in fields):
            out.append(fields)
    return out or [[1, 2, 0]]


def _clean_view3(v) -> list | None:
    """Validiert EINE Ansicht (Off-Foil / Pause): bis zu 3 gültige Feld-IDs, sonst None."""
    if not isinstance(v, list):
        return None
    out = [int(x) for x in v[:3]
           if isinstance(x, (int, float)) and int(x) in VALID_FIELD_IDS]
    return out or None


def _own_layout_id(db: Session, user: models.User, v, category: str) -> int | None:
    """Layout-ID nur akzeptieren, wenn sie dem Nutzer gehört UND die Kategorie passt.

    NEGATIVE ID = Standard-Layout (standard_layouts.py): wer einen Satz mit Standard-Seiten aendert und
    speichert, bekommt davon hier eine EIGENE Kopie — ab dann gehoert die Seite ihm und haengt nicht
    mehr am Standard."""
    if not isinstance(v, (int, float)):
        return None
    if v < 0:
        from .. import standard_layouts as SL
        s = SL.nach_id(int(v))
        if s is None or s["category"] != category:
            return None
        quelle = db.get(models.WatchLayout, int(s["quelle_id"]))
        kopie = models.WatchLayout(
            user_id=user.id, name=s["name"][:60], category=category, shape=s.get("shape") or "round",
            bg_color=int(s.get("bg_color") or 0), elements=json.dumps(s.get("elements") or []),
            published=False, copied_from_id=quelle.id if quelle is not None else None,
            authored_w=s.get("authored_w"), authored_h=s.get("authored_h"),
            authored_shape=s.get("authored_shape"))
        db.add(kopie)
        db.flush()
        return kopie.id
    row = (db.query(models.WatchLayout)
           .filter_by(id=int(v), user_id=user.id, category=category).first())
    return row.id if row else None


def _clean_pages(db: Session, user: models.User, raw, category: str = "on_foil") -> list | None:
    """Seitenreihenfolge validieren: jeder Eintrag ist [a,b,c] (3-Feld-Seite) ODER eine
    Layout-ID (eigenes Layout der angegebenen Kategorie). Unbekanntes fliegt raus; leer -> None.

    Dieselbe Funktion für alle drei Zustände (on_foil | off_foil | pause) — F3, s.
    docs/setup-and-watch-layouts.md. Die Kategorie MUSS mitgeprüft werden, sonst könnte man ein
    Fahr-Layout als Pausen-Seite einhängen und die Uhr zeigt es im falschen Zustand."""
    if not isinstance(raw, list):
        return None
    out: list = []
    for item in raw[:12]:
        if isinstance(item, list):
            v = _clean_view3(item)
            if not v or not any(f != 0 for f in v):
                continue                      # „leere" Seite (nur 0) ist keine Seite
            while len(v) < 3:                 # Uhr liest immer 3 Slots -> auffüllen
                v.append(0)
            out.append(v)
        else:
            lid = _own_layout_id(db, user, item, category)
            if lid:
                out.append(lid)
    return out or None


def _visible_stab_ids(db: Session, user: models.User, ids: set[int | None]) -> set[int]:
    """Von diesen Stab-IDs die auswählbaren: globaler Katalog + eigene Einträge."""
    wanted = {int(i) for i in ids if i is not None}
    if not wanted:
        return set()
    from sqlalchemy import or_
    rows = db.query(models.Stab.id).filter(
        models.Stab.id.in_(wanted),
        or_(models.Stab.user_id.is_(None), models.Stab.user_id == user.id)).all()
    return {i for (i,) in rows}


@router.get("")
def get_settings(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    m = _merged(user)
    # Nie konfiguriert -> die Standard-Seiten aus der Community (standard_layouts.py), dieselben, die
    # auch die Uhr bekommt. Der Editor zeigt sie ueber `standard_layouts` (negative IDs) an.
    from .. import standard_layouts as SL
    gespeichert = json.loads(user.settings_json) if user.settings_json else {}
    if SL.ist_standard(gespeichert, "on_foil"):
        m["pages"] = SL.ids("on_foil")
    if SL.ist_standard(gespeichert, "off_foil"):
        m["off_foil_pages"] = SL.ids("off_foil")
    if SL.ist_standard(gespeichert, "pause"):
        m["pause_pages"] = SL.ids("pause")
    if not m.get("pages"):
        m["pages"] = [list(v) for v in (m.get("views") or [])]
    # Die Layouts dazu liefert GET /api/layouts mit (negative IDs, `standard: True`).
    # Homespot ist namensbasiert (mit Apps geteilt); zusätzlich die spot_id für neue Clients.
    from ..spots import spot_id_by_name
    m["homespot_id"] = spot_id_by_name(db, m["homespot"]) if m.get("homespot") else None
    # „Automatisch (letzte Session)" — GENAU DAS versprach die Profil-Auswahl schon (leerer Wert
    # heisst dort `profile.homespotAuto`), implementiert war es aber nirgends: jeder Leser
    # behandelte leer als „kein Homespot". Nachgezaehlt am 18.09.2026: von 572 Konten haben 17
    # einen gesetzt, 269 weitere haben Sessions und damit einen ableitbaren. Bei denen blieben
    # Wetterkarte, „Homespot"-Reiter und Spot-Chat-Vorwahl leer, obwohl wir es wussten.
    # (Jan: „Wenn kein Homespot gesetzt ist Default Fallback für alle Homespot abfragen genauso".)
    #
    # ZWEI FELDER, bewusst: `homespot` bleibt der GESETZTE Wert (leer = nicht gesetzt), damit die
    # Profil-Auswahl weiter „Automatisch" anzeigen kann und ein Speichern nichts festschreibt,
    # was der Nutzer nie gewaehlt hat. Wer den Spot BENUTZT, liest `homespot_effective`.
    # NICHT im oeffentlichen Profil verwenden (`community.py`): was dort steht, hat der Nutzer
    # selbst eingetragen — ein abgeleiteter Ort waere eine Veroeffentlichung ohne Entscheidung.
    if m.get("homespot"):
        m["homespot_effective"] = m["homespot"]
        m["homespot_effective_id"] = m["homespot_id"]
        m["homespot_auto"] = False
    else:
        letzte = (db.query(models.Session.place_name, models.Session.spot_id)
                  .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                          models.Session.is_pumpfoil.isnot(False),
                          models.Session.place_name.isnot(None), models.Session.place_name != "")
                  .order_by(models.Session.started_at.desc()).first())
        m["homespot_effective"] = letzte[0] if letzte else ""
        m["homespot_effective_id"] = (letzte[1] if letzte else None)
        m["homespot_auto"] = bool(letzte)
    # Puls-Zonen: nie gesetzt -> Vorschlag aus dem eigenen gemessenen Hoechstpuls mitliefern,
    # zusammen mit dem Hinweis, DASS es nur ein Vorschlag ist (die Oberflaeche zeigt das an und
    # speichert erst, wenn der Nutzer bestaetigt/aendert).
    if not m.get("hr_zones"):
        m["hr_zones"] = hr_zones_default(db, user)
        m["hr_zones_suggested"] = True
    if not m.get("speed_zones"):
        m["speed_zones"] = speed_zones_default(db, user)
        m["speed_zones_suggested"] = True
    # Was dieses Konto zusaetzlich an der Uhr waehlen darf; der Schluessel fehlt, wenn es nichts gibt (= alle ausser Admins).
    from .. import uhrsensoren
    extra = uhrsensoren.waehlbar(user)
    if extra:
        m["uhr_sport_extra_wahl"] = [{"id": k, "namen": uhrsensoren.EXTRA[k]["namen"]} for k in extra]
    return m


@router.put("")
def update_settings(
    patch: dict,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    current = json.loads(user.settings_json) if user.settings_json else {}
    for k in ("speed_min", "speed_max"):
        if k in patch:
            try:
                current[k] = max(0, min(50, float(patch[k])))
            except (TypeError, ValueError):
                pass
    if "speed_auto" in patch:
        current["speed_auto"] = bool(patch["speed_auto"])
    if "colorByValue" in patch:
        current["colorByValue"] = bool(patch["colorByValue"])
    if "layouts_enabled" in patch:
        current["layouts_enabled"] = bool(patch["layouts_enabled"])
    if "hr_zones" in patch:
        current["hr_zones"] = _clean_hr_zones(patch["hr_zones"])
    if "speed_zones" in patch:
        current["speed_zones"] = _clean_speed_zones(patch["speed_zones"])
    if "auto_start" in patch:
        current["auto_start"] = bool(patch["auto_start"])
    if "show_active_spot" in patch:
        current["show_active_spot"] = bool(patch["show_active_spot"])
    if "record_mode" in patch and patch["record_mode"] in ("full", "lite", "gps"):
        current["record_mode"] = patch["record_mode"]
    if "water_lock" in patch and patch["water_lock"] in ("auto", "on", "off"):
        current["water_lock"] = patch["water_lock"]
    if "stop_mode" in patch and patch["stop_mode"] in ("hold", "press"):
        current["stop_mode"] = patch["stop_mode"]
    if "activity_type" in patch and patch["activity_type"] in ("surfing", "openwater", "pumpfoil"):
        current["activity_type"] = patch["activity_type"]
    if "land" in patch:
        v = str(patch["land"] or "").strip().upper()
        current["land"] = v if re.fullmatch(r"[A-Z]{2}", v) else ""
        current["land_gewaehlt"] = True
    if "homespot" in patch:
        v = patch["homespot"]
        # id ODER Name akzeptieren -> kanonisch als Name speichern (mit Apps geteilt).
        if v in (None, ""):
            current["homespot"] = ""
        else:
            from ..spots import canon_spot_name
            current["homespot"] = str(canon_spot_name(db, v))[:120]
    if "public_profile" in patch:
        v = patch["public_profile"] or {}
        if isinstance(v, dict):
            # Nur bekannte Schalter, nur Wahrheitswerte — ein unbekannter Schluessel im Patch
            # darf hier nichts anlegen, sonst waechst die Einstellung unkontrolliert.
            aktuell = dict(DEFAULTS["public_profile"])
            aktuell.update(current.get("public_profile") or {})
            for k in ("enabled",) + PUBLIC_PROFILE_KEYS:
                if k in v:
                    aktuell[k] = bool(v[k])
            current["public_profile"] = aktuell
    if "my_sports" in patch and isinstance(patch["my_sports"], list):
        from .sessions import SPORTS
        _ms = []
        for x in patch["my_sports"]:
            if isinstance(x, str) and x in SPORTS and x != "other" and x not in _ms:
                _ms.append(x)
        current["my_sports"] = _ms[:12]
    if "uhr_sport_extra" in patch:   # Zusatz-Sportarten der Uhr (Tanzen, nur Admins — app/uhrsensoren.py)
        from .. import uhrsensoren
        current["uhr_sport_extra"] = uhrsensoren.bereinigt(user, patch["uhr_sport_extra"])
    if "suunto_sport_je_modus" in patch and isinstance(patch["suunto_sport_je_modus"], dict):
        from .sessions import SPORTS
        current["suunto_sport_je_modus"] = {str(k): v for k, v in patch["suunto_sport_je_modus"].items()
                                            if str(k).isdigit() and v in SPORTS}
    for _anb in ("polar", "coros", "garmin"):
        if f"{_anb}_sport_je_modus" in patch:
            from ..importsports import zuordnung_bereinigen
            from .sessions import SPORTS
            current[f"{_anb}_sport_je_modus"] = zuordnung_bereinigen(patch[f"{_anb}_sport_je_modus"], SPORTS)
    if "equipment_je_sport" in patch:
        from ..equipment_sport import bereinigen
        from .sessions import SPORTS
        eq = bereinigen(patch["equipment_je_sport"], SPORTS)
        # Eigentuemer-Pruefung wie bei `board_id`/`stab_id` unten (Security-Review 29.10.2026): sonst
        # erschienen Name/Masse FREMDER privater Boards/Stabs ueber den Sportwechsel im eigenen Setup.
        boards = {i for (i,) in db.query(models.Board.id).filter(
            models.Board.user_id == user.id,
            models.Board.id.in_({e["board_id"] for e in eq.values() if "board_id" in e} or {-1}))}
        stabs = _visible_stab_ids(db, user, {e.get("stab_id") for e in eq.values()})
        # Weitere Ausruestung (28.11.2026): nur eigene Eintraege
        eigene_ausr = {i for (i,) in db.query(models.Ausruestung.id).filter(models.Ausruestung.user_id == user.id)}
        for e in eq.values():
            if "ausruestung" in e:
                e["ausruestung"] = [i for i in e["ausruestung"] if i in eigene_ausr]
                if not e["ausruestung"]:
                    del e["ausruestung"]
        for e in eq.values():
            if "board_id" in e and e["board_id"] not in boards:
                del e["board_id"]
            if "stab_id" in e and e["stab_id"] not in stabs:
                del e["stab_id"]
        current["equipment_je_sport"] = {sp: e for sp, e in eq.items() if e}
    if "hide_location" in patch:
        current["hide_location"] = bool(patch["hide_location"])
    if "hide_time" in patch:
        current["hide_time"] = bool(patch["hide_time"])
        from .. import zeitverbergen
        zeitverbergen.cache_leeren()
    if "comments_off" in patch:
        current["comments_off"] = bool(patch["comments_off"])
    if "global_events_aus" in patch:
        current["global_events_aus"] = bool(patch["global_events_aus"])
    if "wertungsklasse" in patch and patch["wertungsklasse"] in ("", "w", "m", "nb"):
        current["wertungsklasse"] = patch["wertungsklasse"]
    if "weight_hidden" in patch:
        current["weight_hidden"] = bool(patch["weight_hidden"])
    if "watch_wrist" in patch and patch["watch_wrist"] in ("", "left", "right"):
        current["watch_wrist"] = patch["watch_wrist"]
    if "stance" in patch and patch["stance"] in ("", "regular", "goofy"):
        current["stance"] = patch["stance"]
    if "weight_kg" in patch:
        try:
            current["weight_kg"] = max(0, min(300, round(float(patch["weight_kg"]))))
        except (TypeError, ValueError):
            pass
    if "onboarding" in patch:
        # Nur die zwei bekannten Felder übernehmen, beide beschnitten: der Client schickt hier
        # sonst irgendwann ein gewachsenes Objekt, das niemand mehr liest. None löscht den Merker
        # (= Assistent gilt wieder als offen), damit man ihn zum Testen zurücksetzen kann.
        v = patch["onboarding"]
        if v is None:
            current["onboarding"] = None
        elif isinstance(v, dict):
            eintrag: dict = {}
            if v.get("done_at"):
                eintrag["done_at"] = str(v["done_at"])[:40]
            try:
                eintrag["version"] = max(0, min(99, int(v.get("version") or 1)))
            except (TypeError, ValueError):
                eintrag["version"] = 1
            current["onboarding"] = eintrag
    if "my_foils" in patch and isinstance(patch["my_foils"], list):
        current["my_foils"] = sorted({int(x) for x in patch["my_foils"] if isinstance(x, (int, float))})
    if "foil_id" in patch:  # Standard-Foil (null = keins)
        v = patch["foil_id"]
        current["foil_id"] = int(v) if isinstance(v, (int, float)) else None
    # Default muss zu den eigenen Foils gehören; Default impliziert Mitgliedschaft.
    mf = set(current.get("my_foils") or [])
    if current.get("foil_id"):
        mf.add(int(current["foil_id"]))
        current["my_foils"] = sorted(mf)
    # --- Restliches Setup (Stab / Mast / Shim / Board), je 1:1 wie Foils ---
    if "my_stabs" in patch and isinstance(patch["my_stabs"], list):
        ids = {int(x) for x in patch["my_stabs"] if isinstance(x, (int, float))}
        current["my_stabs"] = sorted(_visible_stab_ids(db, user, ids))
    if "stab_id" in patch:
        v = patch["stab_id"]
        sid = int(v) if isinstance(v, (int, float)) else None
        # Nur Katalog oder EIGENER Eintrag (fremde private Bezeichnungen sind nicht wählbar).
        current["stab_id"] = sid if sid in _visible_stab_ids(db, user, {sid}) else None
    ms = set(current.get("my_stabs") or [])
    if current.get("stab_id"):   # Default impliziert Mitgliedschaft (wie beim Foil)
        ms.add(int(current["stab_id"]))
        current["my_stabs"] = sorted(ms)
    if "my_masts" in patch and isinstance(patch["my_masts"], list):
        current["my_masts"] = sorted({
            int(x) for x in patch["my_masts"]
            if isinstance(x, (int, float)) and 30 <= int(x) <= 130})
    if "mast_len_cm" in patch:
        v = patch["mast_len_cm"]
        current["mast_len_cm"] = (
            max(30, min(130, round(float(v)))) if isinstance(v, (int, float)) else None)
    mm = set(current.get("my_masts") or [])
    if current.get("mast_len_cm"):
        mm.add(int(current["mast_len_cm"]))
        current["my_masts"] = sorted(mm)
    if "my_shims" in patch and isinstance(patch["my_shims"], list):
        current["my_shims"] = sorted({
            round(float(x), 1) for x in patch["my_shims"]
            if isinstance(x, (int, float)) and -5 <= float(x) <= 5})
    if "shim_deg" in patch:
        v = patch["shim_deg"]
        current["shim_deg"] = (
            round(max(-5.0, min(5.0, float(v))), 1) if isinstance(v, (int, float)) else None)
    sh = set(current.get("my_shims") or [])
    if current.get("shim_deg") is not None:   # 0° ist ein gültiger Wert -> nicht auf Truthiness prüfen
        sh.add(round(float(current["shim_deg"]), 1))
        current["my_shims"] = sorted(sh)
    if "board_id" in patch:   # Eigentümer-Prüfung: nur eigene Boards
        v = patch["board_id"]
        bid = int(v) if isinstance(v, (int, float)) else None
        if bid is not None:
            own = db.query(models.Board).filter_by(id=bid, user_id=user.id).first()
            bid = bid if own else None
        current["board_id"] = bid
    if "views" in patch:
        cleaned = _clean_views(patch["views"])
        if cleaned:
            current["views"] = cleaned
    # Off-Foil-Screen (kurz nach Lauf-Ende) + Pausen-Ansicht (dazwischen): je eine View
    # aus bis zu 3 Feld-IDs.
    for key in ("off_foil_view", "pause_view"):
        if key in patch:
            v = _clean_view3(patch[key])
            if v:
                current[key] = v
    # Statt der 3 Felder kann dort auch ein eigenes Layout stehen (null = wieder Felder).
    # Die Feld-Variante bleibt gespeichert, damit das Zurückschalten nichts verliert.
    for key, cat in (("off_foil_layout_id", "off_foil"), ("pause_layout_id", "pause")):
        if key in patch:
            current[key] = _own_layout_id(db, user, patch[key], cat)
    # F3: Seiten-Sätze für off_foil und pause. Die Alt-Schlüssel werden mitgeführt (erster
    # Eintrag), damit im Store befindliche Uhren (1.0.66) unverändert weiterlaufen.
    for key, cat, legacy_view, legacy_layout in (
            ("off_foil_pages", "off_foil", "off_foil_view", "off_foil_layout_id"),
            ("pause_pages", "pause", "pause_view", "pause_layout_id")):
        if key not in patch:
            continue
        lst = _clean_pages(db, user, patch[key], cat)
        current[key] = lst
        if lst:
            first = lst[0]
            if isinstance(first, list):
                current[legacy_view] = first
                current[legacy_layout] = None
            else:
                current[legacy_layout] = first
    if "default_sport_class" in patch:
        from .sessions import SPORTS
        v = patch["default_sport_class"]
        if v in SPORTS:
            current["default_sport_class"] = v
    if "rangliste_sport" in patch:
        from .. import sportmix
        v = patch["rangliste_sport"]
        current["rangliste_sport"] = "" if not isinstance(v, str) or v in ("", "pumpfoil", "all") else sportmix.gueltig(v, "")
    if "tempo_merk_foils" in patch:
        v = patch["tempo_merk_foils"]
        ids = [int(x) for x in v if isinstance(x, int) and not isinstance(x, bool)] if isinstance(v, list) else []
        ids = list(dict.fromkeys(ids))[:20]
        gibt = {fid for (fid,) in db.query(models.Foil.id).filter(models.Foil.id.in_(ids))} if ids else set()
        current["tempo_merk_foils"] = [i for i in ids if i in gibt]
    if "browse_all_pages" in patch:
        current["browse_all_pages"] = bool(patch["browse_all_pages"])
    # Freie Seitenreihenfolge (3-Feld-Seiten und Layouts gemischt). `views` wird daraus
    # abgeleitet, damit alte Uhr-Apps weiter eine gültige 3-Feld-Liste bekommen.
    if "pages" in patch:
        pages = _clean_pages(db, user, patch["pages"])
        current["pages"] = pages
        if pages:
            classic = [p for p in pages if isinstance(p, list)]
            if classic:
                current["views"] = classic
    # Vibrationsalarm
    if "alarm_enabled" in patch:
        current["alarm_enabled"] = bool(patch["alarm_enabled"])
    for k in ("speed_high", "speed_low"):
        if k in patch:
            try:
                current[k] = max(0, min(60, round(float(patch[k]))))
            except (TypeError, ValueError):
                pass
    for k in ("alarm_pattern_high", "alarm_pattern_low", "alarm_pattern_hr",
              "alarm_pattern_dist", "alarm_pattern_time"):
        if k in patch and patch[k] in ALARM_PATTERNS:
            current[k] = patch[k]
    if "hr_high" in patch:
        try:
            current["hr_high"] = max(0, min(250, round(float(patch["hr_high"]))))
        except (TypeError, ValueError):
            pass
    # Marken-Alarme: Strecke in Metern (10..5000), Zeit in Sekunden (5..3600), 0 = aus.
    # Die Untergrenzen sind keine Willkuer: unter 10 m bzw. 5 s waere der Alarm im Dauerfeuer,
    # und genau das soll er nicht sein.
    for schluessel, kleinster, groesster in (("run_dist_m", 10, 5000), ("run_time_s", 5, 3600)):
        if schluessel in patch:
            try:
                wert = round(float(patch[schluessel]))
            except (TypeError, ValueError):
                wert = 0
            current[schluessel] = 0 if wert <= 0 else max(kleinster, min(groesster, wert))
    for schluessel in ("run_dist_mode", "run_time_mode"):
        if patch.get(schluessel) in MARKE_MODI:
            current[schluessel] = patch[schluessel]
    if patch.get("alarm_repeat") in ALARM_REPEATS:
        current["alarm_repeat"] = patch["alarm_repeat"]
    if "alarm_repeat_s" in patch:
        # Untergrenze 2 s: kuerzer waere ein Dauerbrummen, das man nicht mehr zuordnen kann.
        try:
            current["alarm_repeat_s"] = max(2, min(60, round(float(patch["alarm_repeat_s"]))))
        except (TypeError, ValueError):
            pass
    if patch.get("alarm_default") in ALARM_DEFAULTS:
        current["alarm_default"] = patch["alarm_default"]
    # Teilen-Card-Defaults (Track-Farbe + gewaehlte Stats) — Foto ist NICHT dabei.
    if isinstance(patch.get("share"), dict):
        sh = dict(current.get("share") or {})
        p = patch["share"]
        if p.get("color") in ("cyan", "speed", "hr"):
            sh["color"] = p["color"]
        if isinstance(p.get("stats"), list):
            # 12, nicht 8: waehlbar sind neun Kacheln (seit „avgspeed" am 18.09.2026 und seit
            # „runs"/„longest" ueberhaupt anwaehlbar sind). Bei 8 fiel bei voller Auswahl still
            # eine heraus, und beim naechsten Oeffnen fehlte sie.
            sh["stats"] = [str(x) for x in p["stats"] if isinstance(x, str)][:12]
        if isinstance(p.get("dim"), (int, float)):
            sh["dim"] = max(0.0, min(0.9, float(p["dim"])))
        if isinstance(p.get("track"), bool):
            sh["track"] = p["track"]
        if p.get("shade") in ("light", "dark"):
            sh["shade"] = p["shade"]
        # Kartenebene als Hintergrund ("" = einfarbig | "karte" | "satellit"). FEHLTE hier, und
        # damit lief das Speichern ins Leere: die PWA schickt den Wert seit dem 16.09.2026 und
        # liest ihn auch zurueck (`sh.karte`) — nur ankommen konnte er nie, die Wahl fiel also
        # bei jedem Oeffnen wieder auf einfarbig zurueck. Gefunden am 18.09.2026 beim Nachziehen
        # derselben Funktion in die Apps.
        if p.get("karte") in ("", "karte", "satellit"):
            sh["karte"] = p["karte"]
        current["share"] = sh
    if "start_threshold_m" in patch:
        try:
            current["start_threshold_m"] = max(5, min(200, round(float(patch["start_threshold_m"]))))
        except (TypeError, ValueError):
            pass
    if isinstance(patch.get("notify_prefs"), dict):
        prefs = dict(current.get("notify_prefs") or {})
        for k, v in patch["notify_prefs"].items():
            if k in NOTIFY_TYPES:
                prefs[k] = bool(v)
        current["notify_prefs"] = prefs
    user.settings_json = json.dumps(current)
    db.commit()
    out = {**DEFAULTS, **current}
    # Antwort in derselben Form wie GET: nicht gesetzte Puls-Zonen kommen als Vorschlag zurueck,
    # damit ein Client nach dem Speichern nicht ploetzlich `null` sieht (und die Zonen-Anzeige leer
    # bleibt, obwohl GET gleich wieder Zahlen liefern wuerde).
    if not out.get("hr_zones"):
        out["hr_zones"] = hr_zones_default(db, user)
        out["hr_zones_suggested"] = True
    if not out.get("speed_zones"):
        out["speed_zones"] = speed_zones_default(db, user)
        out["speed_zones_suggested"] = True
    return out


@router.get("/weight-history")
def weight_history(user: models.User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Gewicht ueber die Zeit — aus den Schnappschuessen der EIGENEN Sessions (rider_weight_kg), kein
    eigenes Protokoll: jede Session haelt fest, was beim Anlegen im Profil stand oder was der Besitzer
    je Session eingetragen hat. Nur Wechsel (gleiches Gewicht hintereinander zaehlt einmal)."""
    rows = (db.query(models.Session.started_at, models.Session.rider_weight_kg)
            .filter(models.Session.user_id == user.id, models.Session.deleted.isnot(True),
                    models.Session.rider_weight_kg.isnot(None))
            .order_by(models.Session.started_at).all())
    out: list[dict] = []
    for ts, kg in rows:
        if ts is None:
            continue
        if out and out[-1]["kg"] == kg:
            out[-1]["bis"] = ts.isoformat()
            continue
        out.append({"ab": ts.isoformat(), "bis": ts.isoformat(), "kg": int(kg)})
    return out
