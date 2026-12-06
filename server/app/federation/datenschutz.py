"""Vorlage der Federation-Abschnitte fuer die Datenschutzerklaerung eines Knotens (Jan 20.11.2026: „die kann auch
gerne individuell je betreiber dann ausfallen bzw. abschnitte enthalten entsprechend").

ENTWURF — rechtlich pruefen lassen. Die Abschnitte richten sich nach den Einstellungen DIESES Knotens (Verteiler,
Annahme weitergeleiteter Aufnahmen, REST-Anbieter, kopflos, Sportarten). Der Betreiber uebernimmt den Text in seine
eigene Datenschutzerklaerung (Admin › Federation › Auftritt › Seiten, Art „datenschutz“) und passt ihn an.
Die Pruefung in Admin › Federation › Einrichtung sucht nach den Stichworten „Federation“, „Knoten“, „weiterleit“.
"""
from __future__ import annotations

from sqlalchemy.orm import Session


def vorlage(db: Session) -> str:
    # Stand 01.12.2026 (Review A20 / S1-L11, Zielbild Jan 01.12.2026): Fahrer waehlen nur noch nicht teilnehmen / Stufe 1 /
    # Stufe 2; einschraenken lassen sich „Ort und Spot", „genaue Startzeit" und Puls (Haken des Fahrers, Vorgabe an, Puls
    # seit 01.12.2026 Vorgabe AUS — Art. 9 DSGVO, ausdrueckliche Einwilligung; der
    # Knoten kann jedes Feld abschalten, dann kann der Fahrer dort nicht einwilligen — netzprivat.wirksam); Stufe 3/4 sind
    # keine Fahrer-Wahl (Auftragsverarbeitung zwischen Betreibern bzw. innerhalb desselben Betreibers);
    # Foil und Bildunterschrift gehen immer mit; Puls ist Teil der Stufe-2-Details, wenn Knoten UND Fahrer ihn erlauben;
    # Stufe 2 heisst automatisch bei federationsweiten Events dabei; knoten-lokale Events gehen nicht ins Netz.
    # Belegt im Code: „Startzeit aus" = volle Stunde (stufe1.ausgeben), Foil/Caption immer (ebd.), Puls nur mit Knoten-
    # Haken (netzprivat.knoten, stufe2.einspielen, details_netz), automatische Teilnahme (fedweit.auto_teilnahmen: laufende
    # federationsweite Events ohne Zusatzbedingung, eigene Absage gilt). Seit der zweiten Runde (01.12.2026) ebenfalls
    # gebaut: Ort/Startzeit auch fuer Event-Daten (event_daten, Review B2), Spots, Heatmaps und gruene Spots (B3);
    # knoten-lokale Events gehen gar nicht ins Netz (B1); Netz-Summen nur ueber Fahrer mit Ja (zahlen.netz_ids).
    from . import konfig, netzprivat, sportarten, weiterleitung
    inst, basis = konfig.instanz(), konfig.basis_url().rstrip("/")
    kn = netzprivat.knoten(db)
    ort_txt = ("Ort und Spot gibt dieser Knoten grundsaetzlich nicht ins Netz (hier kannst du dafuer nicht einwilligen)."
               if not kn["ort"] else
               "Ort und Spot (inkl. der genauen GPS-Spur) kannst du unter „Privatsphäre im Netz\" zurueckhalten — dann geht "
               "die Spur formtreu verschoben und ohne Ortsangabe raus.")
    zeit_txt = ("Die genaue Startzeit gibt dieser Knoten grundsaetzlich nicht ins Netz, nur die volle Stunde (hier kannst "
                "du dafuer nicht einwilligen)." if not kn["uhrzeit"] else
                "Die genaue Startzeit kannst du dort ebenfalls zurueckhalten — dann geht nur die volle Stunde raus.")
    puls_txt = ("Puls gibt dieser Knoten nicht ins Netz und nimmt ihn von anderen Knoten nicht an." if not kn["puls"] else
                "Dein Puls je Spurpunkt geht nur mit, wenn du ihn unter „Privatsphäre im Netz\" ausdruecklich anhakst "
                "(Vorgabe aus) — dann ueberall hin, wohin die Details gehen.")
    puls_ein = ("Puls gibt dieser Knoten grundsaetzlich nicht ins Netz (hier kannst du dafuer nicht einwilligen)."
                if not kn["puls"] else
                "Puls (Teil der Stufe-2-Details) ist dort nicht vorausgewaehlt: er geht nur mit, wenn du ihn ausdruecklich "
                "anhakst (Gesundheitsdaten, Art. 9 Abs. 2 lit. a DSGVO).")
    teile = [f"""<!-- ENTWURF: Vorlage aus Admin › Federation › Einrichtung ({inst}). Rechtlich pruefen lassen, dann anpassen. -->

## Pumpfoil-Federation: Austausch mit anderen Knoten

{inst} ist Teil eines Netzes unabhaengiger Server (Knoten), die Session-Kennzahlen fuer gemeinsame Bestenlisten,
Rekorde und Events austauschen. Jeder Knoten wird von seinem eigenen Betreiber verantwortet. Die Liste der Knoten, mit
denen wir direkt Daten austauschen, steht in deinen Federation-Einstellungen ({basis}/federation/einstellungen).

Du waehlst eine von drei Moeglichkeiten: **nicht teilnehmen** (Vorgabe — dann geht nichts von dir an andere Knoten),
**Stufe 1** oder **Stufe 2**. Unter 16 geht nichts raus. Events, die nur dieser Knoten veranstaltet, bleiben hier und
gehen nicht ins Netz. Ohne Einwilligung kannst du Sessions und Fahrer anderer Knoten auch nicht liken, kommentieren,
bewerten, anschreiben oder als Freund anfragen.

### Stufe 1: Bestenlisten und Performance-Board
- **Grundlage:** deine Einwilligung (Art. 6 Abs. 1 lit. a DSGVO), Haken „Ja, ich nehme an den weltweiten Ranglisten
  teil".
- **Was:** dein Anzeigename, Land, Profilbild und je Session die Kennzahlen (Laeufe, Strecke, Zeit auf dem Foil, Pumps,
  Spitzenwerte, Sportart), Startzeit, Ort und Spot, dazu immer die Ausruestung (Foil, Stabilisator, Mast, Brett) und die Bildunterschrift.
- **An wen:** alle Knoten im Pumpfoil-Netz, auch solche, mit denen wir nicht direkt verbunden sind (weitergereicht,
  von uns signiert, unveraenderbar).
- **Zweck:** gemeinsame Bestenlisten, Rekorde und Performance-Board. Federationsweiten Events trittst du je Event selbst
  bei; der Gastgeber bekommt dann, was die Wertung braucht (s. unten).
- **Widerruf** jederzeit durch Entfernen des Hakens — dann schicken wir signierte Loeschmarken und alle Knoten
  entfernen ihre Kopien (meist innerhalb von Minuten). Wieder einschalten geht fruehestens nach einer Stunde.

### Stufe 2: zusaetzlich Spur und Details
- **Was:** zusaetzlich die GPS-Spur und die Laeufe einzeln (Tempo und Pump-Takt je Punkt), Fotos und Video-Links
  (die Ausruestung steht schon in Stufe 1). {puls_txt}
- **An wen:** an alle Knoten, die ueber Stufe-2-Verbindungen erreichbar sind — Knoten, die nur Stufe 1 austauschen,
  bekommen sie nie.
- **Federationsweite Events:** mit Stufe 2 bist du bei laufenden federationsweiten Events automatisch dabei (ausser bei
  Events mit eigenen Zusatzbedingungen); sagst du bei einem Event ab, gilt deine Absage.
- **Grundlage:** deine Einwilligung (Art. 6 Abs. 1 lit. a); Widerruf jederzeit (zurueck auf Stufe 1 oder ganz aus).

### Einschraenken: Privatsphaere im Netz
Wirksam ist immer, was dieser Knoten UND du erlaubst; Vorgabe: Ort und Startzeit an, Puls aus. Die Einschraenkungen gelten fuer alles, was ins
Netz geht, auch fuer Events, Spots und Heatmaps.
- {ort_txt}
- {zeit_txt}
- {puls_ein}

Verschluesselte Sicherungen und Spiegel bei anderen Knoten (Stufen 3 und 4) waehlst du nicht selbst: das vereinbaren die
Betreiber als Auftragsverarbeitung bzw. betreibt derselbe Betreiber fuer sich selbst.

### Federationsweite Events
Machst du mit, schicken wir dem Gastgeber, was die Wertung braucht: Name, Land, Bild, Wertungsklasse und je Session im
Event-Zeitraum die Kennzahlen, Zeiten, Spot, Foil, Laeufe und die Details ohne Puls — verschluesselt nur fuer den
Gastgeber; Knoten dazwischen koennen es nicht lesen. Die Daten zaehlen nur fuer dieses Event.

### Speicherdauer bei anderen Knoten
Andere Knoten speichern nur, solange du zustimmst und die Session bei uns besteht. Loeschst du
eine Session oder dein Konto, geht eine signierte Loeschmarke an alle Knoten, die sie haben.
"""]
    sp = sportarten.lesen(db)
    if sp["raus"] is not None:
        teile.append(f"""
### Sportarten
Ins Netz gehen nur Sessions dieser Sportarten: {", ".join(sp["raus"])}. Wird eine Session spaeter einer anderen Sportart
zugeordnet, ruft dieser Knoten sie im Netz zurueck.
""")
    if weiterleitung.verteiler_an(db):
        teile.append(f"""
### Weiterleitung von Aufnahmen an deine Heimat (wir als Verteiler)
Wenn du bei einem anderen Knoten zuhause bist, dich hier ueber ihn anmeldest und der Weiterleitung zustimmst, nehmen wir
Aufnahmen deiner Uhr bzw. deine Uploads an (Kontoverknuepfungen wie Garmin Connect, Suunto, Polar, COROS gehen nur bei
deinem Heimat-Knoten), werten sie aus und
**leiten sie vollstaendig (Rohdaten, Kennzahlen, Fotos) an deinen Heimat-Knoten weiter**. Danach loeschen wir unsere
Kopie. Wir handeln dabei fuer deinen Heimat-Knoten; Verantwortlicher fuer die weitere Verarbeitung ist dessen Betreiber.
Grundlage: deine Einwilligung (Art. 6 Abs. 1 lit. a). Widerruf jederzeit in den Federation-Einstellungen — dann nehmen wir
nichts mehr fuer dich an. Lehnt deine Heimat eine Aufnahme ab, bleibt sie hier sichtbar, bis du sie loeschst.
""")
    if weiterleitung.annehmen_an(db):
        teile.append("""
### Aufnahmen, die ueber einen anderen Knoten zu uns kommen
Koppelst du deine Uhr bei einem anderen Knoten des Netzes (Verteiler) und stimmst dort der Weiterleitung
zu, liefert er deine Aufnahmen hier ab. Wir verarbeiten sie wie jede andere deiner Aufnahmen. Welche Verteiler das sind,
steht in den Federation-Einstellungen; der Verteiler loescht seine Kopie nach der Ablieferung.
""")
    try:
        from .rest import FedRestAnbieter
        if db.query(FedRestAnbieter.id).first() is not None:
            teile.append("""
### Anbindung von Plattformen (REST-Schnittstelle)
Plattformen, die ihre Fahrer ueber unsere Schnittstelle an das Netz anbinden, uebermitteln uns Aufnahmen und
Einwilligungen ihrer Fahrer. Wir werten aus und geben Ergebnisse und Bestenlisten an die jeweilige Plattform zurueck.
Die Plattform ist fuer die Erhebung bei ihren Fahrern verantwortlich; jede Einwilligung wird bei uns mit Zeitpunkt,
Textfassung und Plattform protokolliert.
""")
    except Exception:  # noqa: BLE001
        pass
    if konfig.kopflos():
        teile.append("""
### Dieser Knoten hat keine eigene Webseite
Nutzer werden ueber Plattformen (REST) angelegt; es gibt keine Registrierung. Auskunft, Berichtigung und Loeschung
laufen ueber die Plattform, bei der du angemeldet bist, oder direkt beim Betreiber (Kontakt im Impressum).
""")
    return "".join(teile)
