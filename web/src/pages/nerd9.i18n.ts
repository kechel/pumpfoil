// Inhalte für die Nerd-Analysen Teil 9 (Legal stuff: Garmin-Daten im Netz). Entwurf 09.12.2026 (Jan: „den gleich neuen
// artikel 'part 9 legal stuff'", „gern auch schoen layouted wie der flyer"); veroeffentlicht 09.12.2026 in 22 Sprachen.
// Rich-Markup: **fett**, `code`, *kursiv*, [label](/pfad oder https://…). Keine geraden Anführungszeichen in Strings.
//
// INHALT belegt aus docs/federation/GARMIN-REGELN.md und server/app/garmin_teilbar.py. Keine Partnernamen; Garmin ist
// hier Thema (Vertragstexte), nicht Partner. Keine Rechtsberatung, nur unsere Lesart — das steht im Text.
import type { Lang } from "../i18n";
import DeAt from "./nerd9/de-AT";
import Gsw from "./nerd9/gsw";
import Fr from "./nerd9/fr";
import It from "./nerd9/it";
import Es from "./nerd9/es";
import Pt from "./nerd9/pt";
import PtPt from "./nerd9/pt-PT";
import Nl from "./nerd9/nl";
import Nb from "./nerd9/nb";
import Fi from "./nerd9/fi";
import Cs from "./nerd9/cs";
import Pl from "./nerd9/pl";
import Ru from "./nerd9/ru";
import Hr from "./nerd9/hr";
import Hu from "./nerd9/hu";
import Ja from "./nerd9/ja";
import Zh from "./nerd9/zh";
import Id from "./nerd9/id";
import Da from "./nerd9/da";
import Sv from "./nerd9/sv";

export interface N9 {
  back: string;
  h1: string;
  subtitle: string;
  intro: string;
  wege: {
    h: string; p: string;
    ciq: { titel: string; tag: string; vertrag: string; li: string[] };
    gc: { titel: string; tag: string; vertrag: string; li: string[] };
    frage: string;
  };
  daten: { h: string; p: string; zeilen: { stufe: string; wer: string; was: string }[]; p2: string };
  bis: { h: string; li: string[] };
  umschalter: { h: string; p: string; beispiel: string };
  garmin: { h: string; p: string };
  hinweis: string;
  bild: {
    uhr: string; app: string; appUnter: string; gc: string; gcUnter: string; server: string; netz: string;
    teilt: string; bleibt: string; eigene: string; cap: string;
  };
}

const en: N9 = {
  back: "← Part 8: Trust without a centre",
  h1: "Part 9: Legal stuff",
  subtitle: "Two Garmin licences, two rule sets — what may go into the network, what never does, and why there is a switch",
  intro:
    "Garmin watches reach pumpfoil.org in two ways. Our own **Connect IQ app** records on the watch and uploads directly to us through the phone. Or a rider links **Garmin Connect**, and Garmin sends us the activity file of the same ride. Technically it is the same ride — legally they are two different paths, each under its own Garmin licence. Since Part 7 the results of a ride can travel to other servers of the network. This part explains what that means for Garmin data.",
  wege: {
    h: "Two paths, two licences",
    p: "Both licences ask for a privacy policy, consent and deletion on request. The difference is what they say about passing data on.",
    ciq: {
      titel: "Recorded by our Connect IQ app", tag: "takes part", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "A privacy policy that names what we collect, keep and **pass on** (section I.a).",
        "Location only after opt-in (I.c); data only with the rider’s **express prior consent** and only for that purpose (I.d).",
        "Nothing kept after withdrawal or a deletion request (I.d ii).",
      ],
    },
    gc: {
      titel: "Delivered by Garmin Connect", tag: "on hold", vertrag: "Garmin Connect Developer Program Agreement, Rev H",
      li: [
        "Data from the API only to format, display and use it **in our own application** (4.1).",
        "No interface that passes the data to **third-party platforms** without Garmin’s written approval (5.2 o) — servers of other operators are such platforms.",
        "Wherever the data is shown or passed on, the source stays visible: **Garmin [device model]** (6.4).",
      ],
    },
    frage:
      "One sentence of the Connect IQ licence is open to interpretation: it forbids selling, renting or transferring data about a user’s activities that we **receive from Garmin** (I.d iii). We read it as data that Garmin delivers — not what our own app records on the watch, which the same licence calls data submitted to us and not to Garmin. We are asking Garmin to confirm this.",
  },
  daten: {
    h: "What goes into the network — and what never does",
    p: "Per session, and only with the rider’s opt-in (Part 7). Accelerometer and the raw recordings never leave the home server at level 1 or 2.",
    zeilen: [
      { stufe: "Level 1", wer: "all partner servers", was: "Display name, country, profile picture · start time (or only the full hour) · sport, equipment, place name if allowed, device · numbers from our own analysis: runs, distance and time on the foil, top speed, best run, pumps, flying sprints · a picture of the ride’s shape without map, coordinates or times" },
      { stufe: "Level 2", wer: "servers the rider picks", was: "The runs one by one · the track thinned to at most 600 positions (each run at most 400, with speed), shifted far away if the place is hidden · heart rate per point only with a separate permission" },
      { stufe: "Never", wer: "", was: "Accelerometer and other raw sensor data · the original FIT file · the full-resolution GPS recording · anything for advertising, data sales or AI training" },
    ],
    p2: "The exact list of fields, with the code that enforces it, is public: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Until Garmin has decided",
    li: [
      "Activities from **Garmin Connect** stay on pumpfoil.org (and on our own standby server, same operator). They do not go to servers of other operators.",
      "If **our own app** recorded the same ride as well, the network gets the results of that recording instead — computed and kept up to date next to the Garmin version.",
      "**Local leaderboards and records** on pumpfoil.org use the better recording, as before.",
      "The **network-wide performance board** and **global events** use only the version that may be shared — so every server shows the same numbers.",
      "**FIT files you upload yourself** are your own files: they take part like any other recording.",
    ],
  },
  umschalter: {
    h: "The switch in the session details",
    p: "If a ride exists in both versions and they differ, the session page shows **Data source: Garmin Connect / Pumpfoil app**. Here the better recording counts; the network counts the app recording. The switch shows both, so nobody wonders why the numbers elsewhere are a little different.",
    beispiel: "Example from December 2026: Garmin file 14 runs, app recording 13 runs — same ride, same rider.",
  },
  garmin: {
    h: "What we ask Garmin",
    p: "We are asking Garmin in writing for two things: approval to include Garmin Connect activities in the exchange, with the rider’s consent, the attribution and deletion across the network — and confirmation that recordings of our own app are ours to share with consent. When the answer comes, a single switch on the server changes the rules; no app update is needed.",
  },
  hinweis: "Not legal advice — this is how we read the contracts. Every clause is quoted with its section number in [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin watch", app: "Pumpfoil app", appUnter: "Connect IQ · uploads directly", gc: "Garmin Connect",
    gcUnter: "activity file from Garmin", server: "pumpfoil.org", netz: "Network", teilt: "shared with consent",
    bleibt: "stays until Garmin decides", eigene: "if the app recorded it too: that version",
    cap: "The same ride can reach pumpfoil.org in two ways. Recordings of our Connect IQ app take part in the network with the rider’s consent. Activities from Garmin Connect stay on pumpfoil.org until Garmin has decided — if our app recorded the same ride, the network gets that version instead.",
  },
};

const de: N9 = {
  back: "← Teil 8: Vertrauen ohne Zentrale",
  h1: "Teil 9: Legal stuff",
  subtitle: "Zwei Garmin-Lizenzen, zwei Regelwerke — was ins Netz darf, was nie, und warum es einen Umschalter gibt",
  intro:
    "Garmin-Uhren erreichen pumpfoil.org auf zwei Wegen. Unsere eigene **Connect-IQ-App** zeichnet auf der Uhr auf und lädt über das Handy direkt zu uns hoch. Oder ein Fahrer verknüpft **Garmin Connect**, und Garmin schickt uns die Aktivitätsdatei derselben Fahrt. Technisch ist es dieselbe Fahrt — rechtlich sind es zwei Wege mit je einer eigenen Garmin-Lizenz. Seit Teil 7 können die Ergebnisse einer Fahrt zu anderen Servern des Netzes reisen. Hier steht, was das für Garmin-Daten bedeutet.",
  wege: {
    h: "Zwei Wege, zwei Lizenzen",
    p: "Beide Lizenzen verlangen eine Datenschutzerklärung, Zustimmung und Löschung auf Wunsch. Der Unterschied liegt darin, was sie zur Weitergabe sagen.",
    ciq: {
      titel: "Aufgenommen mit unserer Connect-IQ-App", tag: "nimmt teil", vertrag: "Connect IQ License Agreement, Exhibit A",
      li: [
        "Eine Datenschutzerklärung, die nennt, was wir sammeln, aufbewahren und **weitergeben** (Abschnitt I.a).",
        "Standort nur nach Opt-in (I.c); Daten nur mit **ausdrücklicher vorheriger Zustimmung** des Fahrers und nur für diesen Zweck (I.d).",
        "Nach Widerruf oder Löschwunsch nichts mehr behalten (I.d ii).",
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
      "Ein Satz der Connect-IQ-Lizenz lässt Raum für Auslegung: Er verbietet, Daten über die Aktivitäten eines Nutzers zu verkaufen, zu vermieten oder weiterzugeben, die wir **von Garmin erhalten** (I.d iii). Wir lesen das als Daten, die Garmin liefert — nicht als das, was unsere eigene App auf der Uhr aufzeichnet; die Lizenz nennt das selbst Daten, die an uns gehen und nicht an Garmin. Das lassen wir uns von Garmin bestätigen.",
  },
  daten: {
    h: "Was ins Netz geht — und was nie",
    p: "Je Session und nur mit Zustimmung des Fahrers (Teil 7). Beschleunigung und die Rohaufnahmen verlassen in Stufe 1 und 2 nie den Heimatserver.",
    zeilen: [
      { stufe: "Stufe 1", wer: "alle Partner-Server", was: "Anzeigename, Land, Profilbild · Startzeit (oder nur die volle Stunde) · Sportart, Ausrüstung, Ortsname wenn erlaubt, Gerät · Zahlen aus unserer eigenen Auswertung: Läufe, Strecke und Zeit auf dem Foil, Höchsttempo, bester Lauf, Pumps, fliegende Sprints · ein Bild der Fahrtform ohne Karte, Koordinaten und Zeiten" },
      { stufe: "Stufe 2", wer: "Server, die der Fahrer wählt", was: "Die Läufe einzeln · die Spur, ausgedünnt auf höchstens 600 Positionen (je Lauf höchstens 400, mit Tempo), weit versetzt bei verborgenem Ort · Puls je Punkt nur mit eigener Erlaubnis" },
      { stufe: "Nie", wer: "", was: "Beschleunigung und andere Sensor-Rohdaten · die originale FIT-Datei · die GPS-Aufzeichnung in voller Auflösung · irgendetwas für Werbung, Datenverkauf oder KI-Training" },
    ],
    p2: "Die genaue Feldliste samt dem Code, der sie durchsetzt, ist öffentlich: [docs/federation](https://github.com/kechel/pumpfoil/tree/main/docs/federation).",
  },
  bis: {
    h: "Bis Garmin entschieden hat",
    li: [
      "Aktivitäten aus **Garmin Connect** bleiben auf pumpfoil.org (und auf unserem eigenen Ersatzserver, derselbe Betreiber). Sie gehen nicht an Server anderer Betreiber.",
      "Hat **unsere eigene App** dieselbe Fahrt mit aufgezeichnet, bekommt das Netz stattdessen die Ergebnisse dieser Aufnahme — neben der Garmin-Fassung gerechnet und aktuell gehalten.",
      "**Lokale Bestenlisten und Rekorde** auf pumpfoil.org nehmen wie bisher die bessere Aufnahme.",
      "Das **netzweite Performance-Board** und **globale Events** nehmen nur die Fassung, die geteilt werden darf — damit jeder Server dieselben Zahlen zeigt.",
      "**Selbst hochgeladene FIT-Dateien** sind deine eigenen Dateien: Sie nehmen teil wie jede andere Aufnahme.",
    ],
  },
  umschalter: {
    h: "Der Umschalter in den Session-Details",
    p: "Gibt es eine Fahrt in beiden Fassungen und unterscheiden sie sich, zeigt die Session-Seite **Datenquelle: Garmin Connect / Pumpfoil-App**. Hier zählt die bessere Aufnahme, im Netz die Aufnahme der App. Der Umschalter zeigt beide, damit sich niemand wundert, warum die Zahlen woanders etwas anders sind.",
    beispiel: "Beispiel aus dem Dezember 2026: Garmin-Datei 14 Läufe, Aufnahme der App 13 Läufe — dieselbe Fahrt, derselbe Fahrer.",
  },
  garmin: {
    h: "Was wir Garmin fragen",
    p: "Wir bitten Garmin schriftlich um zwei Dinge: die Genehmigung, Aktivitäten aus Garmin Connect mit Zustimmung des Fahrers, Quellenangabe und netzweiter Löschung in den Austausch aufzunehmen — und die Bestätigung, dass Aufnahmen unserer eigenen App mit Zustimmung geteilt werden dürfen. Kommt die Antwort, ändert ein einziger Schalter am Server die Regeln; ein App-Update braucht es dafür nicht.",
  },
  hinweis: "Keine Rechtsberatung — so lesen wir die Verträge. Jede Klausel steht mit Abschnittsnummer in [GARMIN-REGELN.md](https://github.com/kechel/pumpfoil/blob/main/docs/federation/GARMIN-REGELN.md).",
  bild: {
    uhr: "Garmin-Uhr", app: "Pumpfoil-App", appUnter: "Connect IQ · lädt direkt hoch", gc: "Garmin Connect",
    gcUnter: "Aktivitätsdatei von Garmin", server: "pumpfoil.org", netz: "Netz", teilt: "geteilt mit Zustimmung",
    bleibt: "bleibt, bis Garmin entscheidet", eigene: "hat die App mit aufgezeichnet: diese Fassung",
    cap: "Dieselbe Fahrt kann pumpfoil.org auf zwei Wegen erreichen. Aufnahmen unserer Connect-IQ-App nehmen mit Zustimmung des Fahrers am Netz teil. Aktivitäten aus Garmin Connect bleiben auf pumpfoil.org, bis Garmin entschieden hat — hat unsere App dieselbe Fahrt aufgezeichnet, bekommt das Netz stattdessen diese Fassung.",
  },
};

// Uebersetzungen in nerd9/<sprache>.ts (09.12.2026); dort auch Menue- und Startseiten-Text (nav, land)
export const NERD9: Partial<Record<Lang, N9>> = { en, de, "de-AT": DeAt, "gsw": Gsw, "fr": Fr, "it": It, "es": Es, "pt": Pt, "pt-PT": PtPt, "nl": Nl, "nb": Nb, "fi": Fi, "cs": Cs, "pl": Pl, "ru": Ru, "hr": Hr, "hu": Hu, "ja": Ja, "zh": Zh, "id": Id, "da": Da, "sv": Sv };
