import type { N9 } from "../nerd9.i18n";
/** Menu label (EN "Legal stuff", DE "Legal stuff") */
export const nav = "Legal stuff";
/** One-line landing link text (EN "Legal stuff: two Garmin licences, what goes into the network and what never does") */
export const land = "Legal stuff: zwei Garmin-Lizenzen, was ins Netz geht und was nie";
const t: N9 = {
  back: "← Teil 8: Vertrauen ohne Zentrale",
  h1: "Teil 9: Legal stuff",
  subtitle: "Zwei Garmin-Lizenzen, zwei Regelwerke — was ins Netz darf, was nie, und warum’s an Umschalter gibt",
  intro:
    "Garmin-Uhren erreichen pumpfoil.org auf zwei Wegen. Unsere eigene **Connect-IQ-App** zeichnet auf der Uhr auf und lädt übers Handy direkt zu uns hinauf. Oder a Fahrer verknüpft **Garmin Connect**, und Garmin schickt uns die Aktivitätsdatei derselben Fahrt. Technisch is es dieselbe Fahrt — rechtlich sind es zwei Wege mit je einer eigenen Garmin-Lizenz. Seit Teil 7 können die Ergebnisse einer Fahrt zu anderen Servern des Netzes reisen. Hier steht, was das für Garmin-Daten bedeutet.",
  wege: {
    h: "Zwei Wege, zwei Lizenzen",
    p: "Beide Lizenzen verlangen a Datenschutzerklärung, Zustimmung und Löschung auf Wunsch. Der Unterschied liegt darin, was sie zur Weitergabe sagen.",
    ciq: {
      titel: "Aufgenommen mit unserer Connect-IQ-App", tag: "nimmt teil", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "A Datenschutzerklärung, die nennt, was wir sammeln, aufbewahren und **weitergeben** (Abschnitt I.a).",
        "Standort nur nach Opt-in (I.c); Daten nur mit **ausdrücklicher vorheriger Zustimmung** des Fahrers und nur für diesen Zweck (I.d).",
        "Nach Widerruf oder Löschwunsch nix mehr behalten (I.d ii).",
      ],
    },
    gc: {
      titel: "Geliefert von Garmin Connect", tag: "zurückgestellt", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Daten aus der Schnittstelle nur, um sie **in unserer eigenen Anwendung** aufzubereiten, anzuzeigen und zu nutzen (4.1).",
        "Keine Schnittstelle, die die Daten an **Plattformen Dritter** gibt, ohne schriftliche Genehmigung von Garmin (5.2 o) — Server anderer Betreiber sind solche Plattformen.",
        "Wo die Daten gezeigt oder weitergegeben werden, bleibt die Quelle sichtbar: **Garmin [Gerät]** (6.4).",
      ],
    },
    frage:
      "A Satz der Connect-IQ-Lizenz lässt Raum für Auslegung: Er verbietet, Daten über die Aktivitäten eines Nutzers zu verkaufen, zu vermieten oder weiterzugeben, die wir **von Garmin erhalten** (I.d iii). Wir lesen das als Daten, die Garmin liefert — nicht als das, was unsere eigene App auf der Uhr aufzeichnet; die Lizenz nennt das selbst Daten, die an uns gehen und nicht an Garmin. Das lassen wir uns von Garmin bestätigen.",
  },
  daten: {
    h: "Was ins Netz geht — und was nie",
    p: "Je Session und nur mit Zustimmung des Fahrers (Teil 7). Beschleunigung und die Rohaufnahmen verlassen in Stufe 1 und 2 nie den Heimatserver.",
    zeilen: [
      { stufe: "Stufe 1", wer: "alle Partner-Server", was: "Anzeigename, Land, Profilbild · Startzeit (oder nur die volle Stunde) · Sportart, Ausrüstung, Ortsname wenn erlaubt, Gerät · Zahlen aus unserer eigenen Auswertung: Läufe, Strecke und Zeit auf dem Foil, Höchsttempo, bester Lauf, Pumps, fliegende Sprints · a Bild der Fahrtform ohne Karte, Koordinaten und Zeiten" },
      { stufe: "Stufe 2", wer: "Server, die der Fahrer wählt", was: "Die Läufe einzeln · die Spur, ausgedünnt auf höchstens 600 Positionen (je Lauf höchstens 400, mit Tempo), weit versetzt bei verborgenem Ort · Puls je Punkt nur mit eigener Erlaubnis" },
      { stufe: "Nie", wer: "", was: "Beschleunigung und andere Sensor-Rohdaten · die originale FIT-Datei · die GPS-Aufzeichnung in voller Auflösung · irgendwas für Werbung, Datenverkauf oder KI-Training" },
    ],
    p2: "Die genaue Feldliste samt dem Code, der sie durchsetzt, is öffentlich: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Bis Garmin entschieden hat",
    li: [
      "Aktivitäten aus **Garmin Connect** bleiben auf pumpfoil.org (und auf unserem eigenen Ersatzserver, derselbe Betreiber). Sie gehen nicht an Server anderer Betreiber.",
      "Hat **unsere eigene App** dieselbe Fahrt mit aufgezeichnet, kriegt das Netz stattdessen die Ergebnisse dieser Aufnahme — neben der Garmin-Fassung gerechnet und aktuell gehalten.",
      "**Lokale Bestenlisten und Rekorde** auf pumpfoil.org nehmen wie bisher die bessere Aufnahme.",
      "Das **netzweite Performance-Board** und **globale Events** nehmen nur die Fassung, die geteilt werden darf — damit jeder Server dieselben Zahlen zeigt.",
      "**Selbst hochgeladene FIT-Dateien** sind deine eigenen Dateien: Sie nehmen teil wie jede andere Aufnahme.",
    ],
  },
  umschalter: {
    h: "Der Umschalter in den Session-Details",
    p: "Gibt’s a Fahrt in beiden Fassungen und unterscheiden sie sich, zeigt die Session-Seite **Datenquelle: Garmin Connect / Pumpfoil-App**. Hier zählt die bessere Aufnahme, im Netz die Aufnahme der App. Der Umschalter zeigt beide, damit sich keiner wundert, warum die Zahlen woanders a bisserl anders sind.",
    beispiel: "Beispiel aus dem Dezember 2026: Garmin-Datei 14 Läufe, Aufnahme der App 13 Läufe — dieselbe Fahrt, derselbe Fahrer.",
  },
  garmin: {
    h: "Was wir Garmin fragen",
    p: "Wir bitten Garmin schriftlich um zwei Dinge: die Genehmigung, Aktivitäten aus Garmin Connect mit Zustimmung des Fahrers, Quellenangabe und netzweiter Löschung in den Austausch aufzunehmen — und die Bestätigung, dass Aufnahmen unserer eigenen App mit Zustimmung geteilt werden dürfen. Kommt die Antwort, ändert a einziger Schalter am Server die Regeln; a App-Update braucht’s dafür nicht.",
  },
  hinweis: "Keine Rechtsberatung — so lesen wir die Verträge. Jede Klausel steht mit Abschnittsnummer in [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-Uhr", app: "Pumpfoil-App", appUnter: "Connect IQ · lädt direkt hinauf", gc: "Garmin Connect",
    gcUnter: "Aktivitätsdatei von Garmin", server: "pumpfoil.org", netz: "Netz", teilt: "geteilt mit Zustimmung",
    bleibt: "bleibt, bis Garmin entscheidet", eigene: "hat die App mit aufgezeichnet: diese Fassung",
    cap: "Dieselbe Fahrt kann pumpfoil.org auf zwei Wegen erreichen. Aufnahmen unserer Connect-IQ-App nehmen mit Zustimmung des Fahrers am Netz teil. Aktivitäten aus Garmin Connect bleiben auf pumpfoil.org, bis Garmin entschieden hat — hat unsere App dieselbe Fahrt aufgezeichnet, kriegt das Netz stattdessen diese Fassung.",
  },
};
export default t;
