// Inhalte für die Nerd-Analysen Teil 7 (Federation — die Grundlagen). Entwurf 07.12.2026, Inhalt von Jan bestätigt;
// erst Deutsch + Englisch (Rückfall Englisch), weitere Sprachen nach Jans OK zur Seite.
// Rich-Markup: **fett**, `code`, *kursiv*, [label](/pfad). Keine geraden Anführungszeichen in Strings.
//
// INHALTSREGELN: nur Gebautes beschreiben (Quelle: Admin › Federation › Hilfe › Stufen, docs/federation/). KEINE Partner-
// oder Plattformnamen außer pumpfoil.org (Jan 07.12.: „kein Wort zu <Partner>, nirgendwo in dem Artikel") — neutral
// „ein Verband, ein Verein, ein App-Anbieter". Die Kacheln (web/public/nerd7/) sind die Overlays der Werbevideos, aber nur
// die ohne Partner darin.
import type { Lang } from "../i18n";
import DeAt from "./nerd7/de-AT";
import Gsw from "./nerd7/gsw";
import Fr from "./nerd7/fr";
import It from "./nerd7/it";
import Es from "./nerd7/es";
import Pt from "./nerd7/pt";
import PtPt from "./nerd7/pt-PT";
import Nl from "./nerd7/nl";
import Nb from "./nerd7/nb";
import Fi from "./nerd7/fi";
import Cs from "./nerd7/cs";
import Pl from "./nerd7/pl";
import Ru from "./nerd7/ru";
import Hr from "./nerd7/hr";
import Hu from "./nerd7/hu";
import Ja from "./nerd7/ja";
import Zh from "./nerd7/zh";
import Id from "./nerd7/id";
import Da from "./nerd7/da";
import Sv from "./nerd7/sv";

export interface N7 {
  back: string;
  h1: string;
  subtitle: string;
  intro: string;
  why: { h: string; p: string; li: string[] };
  algo: { h: string; p: string; li: string[]; p2: string };
  nodes: { h: string; p: string; li: string[] };
  rest: { h: string; p: string; li: string[]; p2: string };
  consent: { h: string; p: string; li: string[] };
  next: { h: string; p: string };
  /** Alternativtexte der Kacheln (die Kacheln selbst sind englisch) */
  /** Schaubild Betreiber/Plattform/REST/Knoten; {x} = Buchstabe */
  bild: { betreiber: string; weitere: string; app: string; rest: string; knoten: string; direkt: string; auswertung: string; legende: string[]; cap: string };
  alt: { dream: string; email: string; anyApp: string; nothingChanges: string; oneTick: string; gdpr: string };
}

const en: N7 = {
  back: "← Part 6: Pumps and glides",
  h1: "Part 7: The Federation",
  subtitle: "Many servers, one analysis — how a platform becomes a network",
  intro:
    "Until now everything ran through a single server: pumpfoil.org. That is convenient, but it has a catch: server, keys and data all hang on one place. If it fails, everything stops. And a club or another app that wants to join has to send its riders to us. The **Pumpfoil Federation** turns this around: pumpfoil.org is no longer *the* platform, but the **first node** in a network of many.",
  why: {
    h: "What it is about",
    p: "One goal comes first: **a shared leaderboard whose numbers are truly comparable** — no matter which server someone rides on, which watch they use or which app they record with. On top of that:",
    li: [
      "**No single point of failure.** If a server goes down, the community loses one node, not the network.",
      "**Data sovereignty.** The data of a club or provider lives on its own server, not with us.",
      "**Open code.** Everything is on GitHub under the AGPL. Every node runs exactly this code, and changes have to be published — the code base stays one.",
    ],
  },
  algo: {
    h: "The same analysis for everyone",
    p: "A ranking is only fair if every run is detected and measured the same way. That is why **every node computes with exactly the same algorithm** — the run detection, pump and glide detection and the sprints from parts 2 to 6.",
    li: [
      "A **fingerprint** is computed over the source code, models and tables of the analysis. Every node reports its fingerprint, and every network entry carries it.",
      "Which version applies is written in a **signed list**. A new version is announced **7 days ahead**; during that time all nodes pre-compute in the background and switch on the same day. Nothing changes during a running event.",
      "An entry computed with a different analysis does not count in shared rankings once the transition period is over.",
    ],
    p2: "So nobody can produce records with a more *generous* detection — not even by accident.",
  },
  nodes: {
    h: "Nodes run by different operators",
    p: "A **node** is a complete pumpfoil server: database, analysis, accounts, leaderboards. Every operator — an association, a club, an app provider — runs its own.",
    li: [
      "Every rider has **exactly one home node**. That is where their recordings arrive, where they are analysed and where the raw data stays. **Raw GPS data and acceleration values never leave the home node.**",
      "Which servers belong to the network is written in a **signed server list**. It is only valid with signatures from 2 of 3 root keys, kept offline by separate custodians. A server that delivers nonsense is removed via the block list — as a whole.",
      "Every operator is responsible for its own riders, including under the GDPR. There is no central database and no shared account back end.",
    ],
  },
  rest: {
    h: "Connecting via REST: the app stays, the node computes",
    p: "Not every provider wants its own web front end. A training app has its riders, its design, its watch integration — and should still be able to take part. That is what the node’s **REST interface** is for:",
    li: [
      "The app sends the recording (FIT, GPX or TCX) to **its own node**.",
      "The node **analyses it** — with the same detection as every other node — and returns runs, distances, pumps and sprints.",
      "If the rider has agreed, the node **transfers** the results to the network: signed, according to their privacy settings, and with deletion markers when they delete something.",
    ],
    p2: "So the app neither has to rebuild the analysis nor speak the network protocol. It stays what it is; analysis and network are handled by the node. A node can even run **headless** for this — without any public website, just the interface.",
  },
  consent: {
    h: "Nothing without consent",
    p: "Only what the rider explicitly releases goes to the network. The default is: **not taking part**.",
    li: [
      "**Level 1:** figures per session for the worldwide leaderboards and the Performance Board.",
      "**Level 2:** additionally runs, track and photos, visible on partner servers.",
      "Location, exact start time and heart rate can be switched off individually (heart rate is off from the start). Nothing leaves for riders under 16.",
      "A withdrawal takes effect immediately: signed deletion markers pull the data back from every server.",
    ],
  },
  next: {
    h: "What comes next",
    p: "In the next parts: how the servers trust each other (signatures, server list, root keys), how data is passed on through nodes that are not direct partners, and how a standby server steps in when a node fails.",
  },
  bild: {
    betreiber: "Operator {x}", weitere: "more operators", app: "App {x}", rest: "REST API", knoten: "Node {x}",
    direkt: "Web · apps · watches", auswertung: "pumpfoil.org analysis",
    legende: ["Raw data stays with its operator — only results are shared.", "Every node runs the same analysis.", "Analysis updates are versioned and rolled out in advance for fixed effective dates."],
    cap: "Each operator runs its own node, and every node runs the same pumpfoil.org analysis. Apps connect via the REST API, the node does the analysis and talks to the network. pumpfoil.org has no separate app in between: web, apps and watches talk to the node directly.",
  },
  alt: {
    dream: "Our dream: all platforms, one leaderboard. Pump foiling goes decentralized.",
    email: "In one sentence: like e-mail, for pump foiling. Different providers, one network.",
    anyApp: "Shared leaderboards: ride any app, rank together. Riders from different platforms in one ranking.",
    nothingChanges: "Nothing changes unless you say yes. Your account, your apps, your sessions stay where they are.",
    oneTick: "Your choice, level 1: one tick and you are on the board — the consent dialog with level 1 and level 2.",
    gdpr: "Your data: GDPR is hard, we made it easy for you. Nothing is shared without your yes.",
  },
};

const de: N7 = {
  back: "← Teil 6: Pumps und Gleiten",
  h1: "Teil 7: Die Federation",
  subtitle: "Viele Server, eine Auswertung — wie aus einer Plattform ein Netz wird",
  intro:
    "Bisher lief alles über einen einzigen Server: pumpfoil.org. Das ist bequem, hat aber einen Haken: Server, Schlüssel und Daten hängen an einer Stelle. Fällt sie aus, steht alles. Und ein Verein oder eine andere App, die mitmachen will, muss ihre Fahrer zu uns schicken. Die **Pumpfoil Federation** dreht das um: pumpfoil.org ist nicht mehr *die* Plattform, sondern der **erste Knoten** in einem Netz aus vielen.",
  why: {
    h: "Worum es geht",
    p: "Ein Ziel steht über allem: **eine gemeinsame Bestenliste, deren Zahlen wirklich vergleichbar sind** — egal, auf welchem Server jemand fährt, mit welcher Uhr und über welche App. Dazu kommt:",
    li: [
      "**Kein einzelner Ausfallpunkt.** Fällt ein Server, verliert die Community einen Knoten, nicht das Netz.",
      "**Datenhoheit.** Die Daten eines Vereins oder Anbieters liegen auf dessen eigenem Server, nicht bei uns.",
      "**Offener Code.** Alles steht unter AGPL auf GitHub. Jeder Knoten läuft mit genau diesem Code, Änderungen müssen veröffentlicht werden — die Codebasis bleibt eine.",
    ],
  },
  algo: {
    h: "Gleiche Auswertung für alle",
    p: "Eine Rangliste ist nur fair, wenn jeder Lauf auf dieselbe Weise erkannt und gemessen wird. Deshalb rechnet **jeder Knoten mit exakt demselben Algorithmus** — Lauferkennung, Pump- und Gleiterkennung und Sprints aus den Teilen 2 bis 6.",
    li: [
      "Über Quellcode, Modelle und Tabellen der Auswertung wird ein **Fingerabdruck** gebildet. Jeder Knoten meldet ihn, jeder Netz-Eintrag trägt ihn mit.",
      "Welche Fassung gilt, steht in einer **signierten Liste**. Eine neue Fassung wird mit **7 Tagen Vorlauf** angekündigt. In der Zeit rechnen alle Knoten im Hintergrund vor und schalten am selben Tag um. In laufenden Events wird nie umgestellt.",
      "Ein Eintrag, der mit einer anderen Auswertung gerechnet wurde, zählt nach der Übergangszeit nicht mehr in gemeinsamen Wertungen.",
    ],
    p2: "So kann niemand mit einer *großzügigeren* Erkennung Rekorde erzeugen — auch nicht aus Versehen.",
  },
  nodes: {
    h: "Knoten bei verschiedenen Betreibern",
    p: "Ein **Knoten** ist ein vollständiger Pumpfoil-Server: Datenbank, Auswertung, Konten, Bestenlisten. Jeder Betreiber — ein Verband, ein Verein, ein App-Anbieter — betreibt seinen eigenen.",
    li: [
      "Jeder Fahrer hat **genau einen Heimatknoten**. Dort landen seine Aufnahmen, dort werden sie ausgewertet, dort liegen die Rohdaten. **GPS-Rohdaten und Beschleunigungswerte verlassen den Heimatknoten nicht.**",
      "Welche Server zum Netz gehören, steht in einer **signierten Serverliste**. Sie gilt nur mit Unterschriften von 2 der 3 Wurzelschlüssel, die offline bei getrennten Verwahrern liegen. Ein Server, der Unsinn liefert, fliegt über die Sperrliste raus — als Ganzes.",
      "Jeder Betreiber ist für seine Fahrer selbst verantwortlich, auch nach DSGVO. Es gibt keine zentrale Datenbank und kein gemeinsames Konto-Backend.",
    ],
  },
  rest: {
    h: "Anbindung per REST: die App bleibt, der Knoten rechnet",
    p: "Nicht jeder Anbieter will eine eigene Weboberfläche. Eine Trainings-App hat ihre Fahrer, ihr Design, ihre Uhren-Anbindung — sie soll trotzdem mitmachen können. Dafür gibt es die **REST-Schnittstelle** des Knotens:",
    li: [
      "Die App schickt die Aufzeichnung (FIT, GPX oder TCX) an **ihren eigenen Knoten**.",
      "Der Knoten **wertet sie aus** — mit derselben Erkennung wie jeder andere Knoten — und gibt Läufe, Strecken, Pumps und Sprints zurück.",
      "Hat der Fahrer zugestimmt, **überträgt der Knoten** die Ergebnisse ins Netz: signiert, nach seinen Privatsphäre-Einstellungen, mit Löschmarken, wenn er etwas löscht.",
    ],
    p2: "Die App muss also weder die Analyse nachbauen noch das Netzprotokoll sprechen. Sie bleibt, was sie ist; Auswertung und Netz übernimmt der Knoten. Ein Knoten kann dafür auch **kopflos** laufen — ganz ohne öffentliche Webseite, nur mit Schnittstelle.",
  },
  consent: {
    h: "Nichts ohne Zustimmung",
    p: "Ins Netz geht nur, was der Fahrer ausdrücklich freigibt. Die Vorgabe ist: **nicht teilnehmen**.",
    li: [
      "**Stufe 1:** Kennzahlen je Session für die weltweiten Bestenlisten und das Performance Board.",
      "**Stufe 2:** zusätzlich Läufe, Spur und Fotos, sichtbar auf Partnerservern.",
      "Ort, genaue Startzeit und Puls sind einzeln abschaltbar; Puls ist von vornherein aus. Unter 16 geht nichts hinaus.",
      "Ein Widerruf wirkt sofort: Signierte Löschmarken holen die Daten auf allen Servern zurück.",
    ],
  },
  next: {
    h: "Wie es weitergeht",
    p: "In den nächsten Teilen: wie die Server einander vertrauen (Signaturen, Serverliste, Wurzelschlüssel), wie Daten über Knoten weitergereicht werden, die keine direkten Partner sind, und wie ein Ersatzserver einspringt, wenn ein Knoten ausfällt.",
  },
  bild: {
    betreiber: "Betreiber {x}", weitere: "weitere Betreiber", app: "App {x}", rest: "REST-API", knoten: "Knoten {x}",
    direkt: "Web · Apps · Uhren", auswertung: "pumpfoil.org-Auswertung",
    legende: ["Rohdaten bleiben beim Betreiber — geteilt werden nur Ergebnisse.", "Jeder Knoten rechnet mit derselben Auswertung.", "Updates der Auswertung sind versioniert und werden vorab zu festen Stichtagen ausgerollt."],
    cap: "Jeder Betreiber betreibt seinen eigenen Knoten, und jeder Knoten rechnet mit derselben pumpfoil.org-Auswertung. Apps binden sich per REST-API an, der Knoten wertet aus und spricht mit dem Netz. Bei pumpfoil.org gibt es keine App dazwischen: Web, Apps und Uhren sprechen direkt mit dem Knoten.",
  },
  alt: {
    dream: "Unser Traum: alle Plattformen, eine Bestenliste. Pumpfoilen wird dezentral.",
    email: "In einem Satz: wie E-Mail, nur fürs Pumpfoilen. Verschiedene Anbieter, ein Netz.",
    anyApp: "Gemeinsame Bestenlisten: mit jeder App fahren, gemeinsam in die Wertung. Fahrer verschiedener Plattformen in einer Rangliste.",
    nothingChanges: "Nichts ändert sich, solange du nicht Ja sagst. Dein Konto, deine Apps, deine Sessions bleiben, wo sie sind.",
    oneTick: "Deine Wahl, Stufe 1: ein Haken, und du stehst auf der Liste — der Zustimmungsdialog mit Stufe 1 und Stufe 2.",
    gdpr: "Deine Daten: DSGVO ist schwer, wir machen es dir leicht. Nichts wird ohne dein Ja geteilt.",
  },
};

// Uebersetzungen in nerd7/<sprache>.ts (07.12.2026); dort auch Menue- und Startseiten-Text (nav, land)
export const NERD7: Partial<Record<Lang, N7>> = { en, de, "de-AT": DeAt, "gsw": Gsw, "fr": Fr, "it": It, "es": Es, "pt": Pt, "pt-PT": PtPt, "nl": Nl, "nb": Nb, "fi": Fi, "cs": Cs, "pl": Pl, "ru": Ru, "hr": Hr, "hu": Hu, "ja": Ja, "zh": Zh, "id": Id, "da": Da, "sv": Sv };
