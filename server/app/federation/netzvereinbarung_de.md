# Netzvereinbarung des Pumpfoil-Netzes — Fassung nv-4 (09.12.2026)

Diese Vereinbarung nimmt jeder Betreiber eines Knotens an, bevor sein Knoten in die signierte Serverliste kommt. Die
Annahme steht in seinem Betreiber-Manifest (Fassung, SHA-256 dieses Textes in Deutsch und Englisch, Zeitpunkt), das der
Knoten mit seinem Schlüssel signiert. Deutsche und englische Fassung sind inhaltlich gleich.

## 1. Begriffe

- **Knoten:** ein Server mit der Pumpfoil-Software, benannt nach seinem Hostnamen, mit eigenem Ed25519-Schlüssel.
- **Heimat:** der Knoten, bei dem ein Fahrer sein Konto hat. **Betreiber:** wer einen Knoten betreibt.
- **Serverliste:** Verzeichnis der Knoten mit ihren Schlüsseln, Manifest-Verweisen und Sperren. Sie gilt nur mit
  Signaturen von mindestens zwei der drei Wurzelschlüssel; der Aussteller verwahrt diese offline.
- **Stufen:** 1 Bestenlisten und Kennzahlen, 2 Session-Details, 3 verschlüsseltes Backup, 4 Spiegel, 5 eigener
  Ersatzserver desselben Betreibers.

## 2. Beitritt und Manifest

1. Der Betreiber veröffentlicht ein vollständiges Manifest unter `/fed/v1/manifest`: Name, Kontakt für Datenschutz,
   Rechtsraum, Hosting-Land, angebotene Stufen, AVV-Bereitschaft und — außerhalb von EU/EWR — die Grundlage der
   Übermittlung (Abschnitt 9).
2. Der Schlüssel des Knotens wird auf einem zweiten Weg abgeglichen, bevor er in die Serverliste kommt. Ab dann gilt
   für den Knoten nur der Schlüssel aus der Liste.
3. Ändern sich Angaben des Manifests (Betreiber, Kontakt, Land), aktualisiert der Betreiber es sofort; die Serverliste
   wird mit dem neuen Verweis neu ausgestellt.

## 3. Rollen

- Jeder Betreiber ist für die Daten seiner eigenen Fahrer verantwortlich. Empfängt ein Knoten Daten anderer Knoten
  (Stufe 1 und 2, netzweite Events, Nachrichten, Kommentare), nutzt er sie als eigener Verantwortlicher nur für die
  Zwecke in Abschnitt 4.
- Stufe 3 und 4 (Backup, Spiegel) sind Verarbeitung im Auftrag der Heimat: zwischen verschiedenen Betreibern nur mit
  abgeschlossenem Auftragsverarbeitungsvertrag (AVV); der Knoten sperrt diese Stufen technisch ohne AVV-Vermerk.
- Stufe 5 gibt es nur zwischen Knoten desselben Betreibers; stehen beide in der Serverliste, muss der Betreiber dort
  gleich sein.
- Uhren-Ausweichen: ein Knoten, der Aufnahmen für die Heimat eines Fahrers zwischenlagert, wertet sie nicht aus, gibt
  sie nur an die Heimat ab und löscht sie danach, spätestens nach 30 Tagen.

## 4. Zweck und Grenzen

1. Empfangene Daten dienen nur der Anzeige im Netz: Bestenlisten, Rekorde, Feed, Spot-Karten, Performance-Board,
   Session-Seiten, Teams, federationsweite Events und die Interaktion zwischen Fahrern.
2. Keine Weitergabe an Dritte außerhalb des Netzes, kein Verkauf, keine Werbeprofile, keine Auswertung über einzelne
   Fahrer hinaus, die nicht der Anzeige dient. Die REST-Schnittstelle eines Knotens bedient nur dessen eigenen Betreiber
   (etwa seine App oder Website), nie Dritte. Sie liefert dem Betreiber auch Daten anderer Knoten, aber nur zur Anzeige
   für seine Fahrer nach 4.1, zum Beispiel Bestenlisten, Performance-Board oder Session-Seiten mit Fahrern anderer Knoten.
3. Es gilt, was signiert ankommt: Einträge werden nicht verändert und nur mit gültigem Beleg der Heimat angenommen.
4. Herkunftsangaben bleiben sichtbar: Die mitgelieferten Felder Gerät und Quelle zeigt jeder Knoten unverändert auf der
   Session-Seite („Aufgenommen mit … auf …“) und gibt sie mit, wenn er Daten weiterreicht (REST, Export, Bilder). Wo er
   Daten von Geräten eines Herstellers zeigt, hält er dessen Regeln zur Quellenangabe ein, für Garmin-Uhren etwa
   „Garmin [Gerät]“. Kein Knoten entfernt oder verändert diese Angaben.

## 5. Einwilligung und Technik

- Daten eines Fahrers gehen nur mit seinem Ja hinaus; ohne Ja gibt es keine Interaktion über Servergrenzen.
- Unter 16 verlässt nichts den Knoten (außer an einen Ersatzserver desselben Betreibers).
- Puls nur mit ausdrücklichem Haken des Fahrers; Ort und genaue Startzeit nach seiner Wahl. Jeder Knoten hält diese
  Wahl auch für Daten ein, die er weiterreicht oder anzeigt.

## 6. Löschen

1. Löschmarken setzt jeder Knoten beim nächsten Abgleich um, spätestens nach 72 Stunden.
2. Fehlt für eine Herkunft 7 Tage lang eine gültige Bestandsliste, löscht der Knoten ihre Daten.
3. Beim Austritt, beim Blockieren und bei einer Sperre über die Serverliste löscht der Knoten alle Daten der
   betroffenen Knoten; der austretende Knoten löscht alle Daten fremder Fahrer.

## 7. Gemeinsame Auswertung

Alle Knoten rechnen mit der Auswertung der jeweils gültigen Fassung (Ankündigung in der Serverliste, mindestens 7 Tage
Vorlauf, nicht während eines laufenden federationsweiten Events, 30 Tage Übergang). Abweichende Auswertungen zählen in
gemeinsamen Wertungen nicht.

## 8. Sicherheit und Pannen

1. TLS ist Pflicht; der Knoten folgt der Härtungs-Checkliste (KNOTEN-HAERTEN.md). Der private Knotenschlüssel verlässt
   den Knoten nie.
2. Updates nur aus Paketen, die in der signierten Paketliste freigegeben sind (paket-pruefen.py).
3. Eine Datenpanne, die Daten von Fahrern anderer Knoten betrifft, meldet der Betreiber deren Heimaten über den
   Datenschutz-Kontakt in ihrem Manifest binnen 24 Stunden nach Kenntnis.

## 9. Knoten außerhalb von EU/EWR

1. Rechtsraum und Hosting-Land stehen im Manifest. Liegt eines davon außerhalb von EU/EWR, ist die Grundlage der
   Übermittlung Pflichtangabe: Angemessenheitsbeschluss, Standardvertragsklauseln, verbindliche interne Vorschriften
   oder eine beschriebene andere Grundlage. Ohne diese Angabe speichert der Knoten kein Manifest und kommt nicht in die
   Serverliste.
2. Die Grundlage muss bestehen, bevor Daten fließen; der Betreiber hält den Nachweis für die Betreiber der anderen
   Knoten bereit.
3. Fahrer sehen in der Netz-Ansicht und bei den Empfängern ihrer Daten „Server in <Land>, außerhalb der EU“.

## 10. Betroffene und Moderation

1. Jeder Knoten hat Impressum und Datenschutzerklärung mit den Abschnitten zur Federation.
2. Anfragen zu Daten fremder Fahrer (Auskunft, Löschung, Berichtigung) leitet ein Knoten an deren Heimat weiter und
   setzt deren Löschmarken um.
3. Kommentare und Nachrichten liegen bei dem Knoten, auf dem sie stehen, und werden dort moderiert.

## 11. Sperre, Austritt, Änderungen

1. Der Aussteller der Serverliste kann einen Knoten oder Schlüssel im Notfall sofort sperren. Der Betreiber kann
   jederzeit austreten (Abschnitt 6.3).
2. Eine neue Fassung dieser Vereinbarung wird mit neuer Kennung veröffentlicht und gilt für einen Knoten erst mit seiner
   Annahme im Manifest. Wer sie 30 Tage nach Veröffentlichung nicht angenommen hat, kann aus der Serverliste genommen
   werden.
