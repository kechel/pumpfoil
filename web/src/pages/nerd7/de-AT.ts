import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (like nav.nerd6 "Pumps and glides"; EN "The Federation", DE "Die Federation") */
export const nav = "Die Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "Die Federation: viele Server, eine Auswertung — wie aus einer Plattform a Netz wird";
const t: N7 = {
  back: "← Teil 6: Pumps und Gleiten",
  h1: "Teil 7: Die Federation",
  subtitle: "Viele Server, eine Auswertung — wie aus einer Plattform a Netz wird",
  intro:
    "Bisher is alles über an einzigen Server g’laufen: pumpfoil.org. Das is bequem, hat aber an Haken: Server, Schlüssel und Daten hängen an einer Stelle. Fällt die aus, steht alles. Und a Verein oder a andere App, die mitmachen will, muss ihre Fahrer zu uns schicken. Die **Pumpfoil Federation** dreht das um: pumpfoil.org is ned mehr *die* Plattform, sondern der **erste Knoten** in einem Netz aus vielen.",
  why: {
    h: "Worum’s geht",
    p: "Ein Ziel steht über allem: **eine gemeinsame Bestenliste, deren Zahlen wirklich vergleichbar san** — egal, auf welchem Server wer fahrt, mit welcher Uhr und über welche App. Dazu kommt:",
    li: [
      "**Kein einzelner Ausfallpunkt.** Fällt a Server aus, verliert die Community an Knoten, ned das Netz.",
      "**Datenhoheit.** Die Daten von an Verein oder Anbieter liegen auf dessen eigenem Server, ned bei uns.",
      "**Offener Code.** Alles steht unter AGPL auf GitHub. Jeder Knoten lauft mit genau diesem Code, Änderungen müssen veröffentlicht werden — die Codebasis bleibt eine.",
    ],
  },
  algo: {
    h: "Gleiche Auswertung für alle",
    p: "A Rangliste is nur fair, wenn jeder Lauf auf dieselbe Weise erkannt und g’messen wird. Deshalb rechnet **jeder Knoten mit exakt demselben Algorithmus** — Lauferkennung, Pump- und Gleiterkennung und Sprints aus den Teilen 2 bis 6.",
    li: [
      "Über Quellcode, Modelle und Tabellen der Auswertung wird a **Fingerabdruck** gebildet. Jeder Knoten meldet ihn, jeder Netz-Eintrag tragt ihn mit.",
      "Welche Fassung gilt, steht in einer **signierten Liste**. A neue Fassung wird mit **7 Tagen Vorlauf** angekündigt. In der Zeit rechnen alle Knoten im Hintergrund vor und schalten am selben Tag um. In laufenden Events wird nie umg’stellt.",
      "A Eintrag, der mit einer anderen Auswertung g’rechnet worden is, zählt nach der Übergangszeit nimmer in gemeinsamen Wertungen.",
    ],
    p2: "So kann niemand mit einer *großzügigeren* Erkennung Rekorde erzeugen — a ned aus Versehen.",
  },
  nodes: {
    h: "Knoten bei verschiedenen Betreibern",
    p: "A **Knoten** is a vollständiger Pumpfoil-Server: Datenbank, Auswertung, Konten, Bestenlisten. Jeder Betreiber — a Verband, a Verein, a App-Anbieter — betreibt seinen eigenen.",
    li: [
      "Jeder Fahrer hat **genau einen Heimatknoten**. Dort landen seine Aufnahmen, dort werden sie ausgewertet, dort liegen die Rohdaten. **GPS-Rohdaten und Beschleunigungswerte verlassen den Heimatknoten ned.**",
      "Welche Server zum Netz g’hören, steht in einer **signierten Serverliste**. Sie gilt nur mit Unterschriften von 2 der 3 Wurzelschlüssel, die offline bei getrennten Verwahrern liegen. A Server, der Blödsinn liefert, fliegt über die Sperrliste raus — als Ganzes.",
      "Jeder Betreiber is für seine Fahrer selbst verantwortlich, a nach DSGVO. Es gibt keine zentrale Datenbank und kein gemeinsames Konto-Backend.",
    ],
  },
  rest: {
    h: "Anbindung per REST: die App bleibt, der Knoten rechnet",
    p: "Ned jeder Anbieter will a eigene Weboberfläche. A Trainings-App hat ihre Fahrer, ihr Design, ihre Uhren-Anbindung — sie soll trotzdem mitmachen können. Dafür gibt’s die **REST-Schnittstelle** vom Knoten:",
    li: [
      "Die App schickt die Aufzeichnung (FIT, GPX oder TCX) an **ihren eigenen Knoten**.",
      "Der Knoten **wertet sie aus** — mit derselben Erkennung wie jeder andere Knoten — und gibt Läufe, Strecken, Pumps und Sprints zurück.",
      "Hat der Fahrer zugestimmt, **überträgt der Knoten** die Ergebnisse ins Netz: signiert, nach seinen Privatsphäre-Einstellungen, mit Löschmarken, wenn er was löscht.",
    ],
    p2: "Die App muss also weder die Analyse nachbauen noch das Netzprotokoll sprechen. Sie bleibt, was sie is; Auswertung und Netz übernimmt der Knoten. A Knoten kann dafür a **kopflos** laufen — ganz ohne öffentliche Webseite, nur mit Schnittstelle.",
  },
  consent: {
    h: "Nix ohne Zustimmung",
    p: "Ins Netz geht nur, was der Fahrer ausdrücklich freigibt. Die Vorgabe is: **ned teilnehmen**.",
    li: [
      "**Stufe 1:** Kennzahlen je Session für die weltweiten Bestenlisten und das Performance Board.",
      "**Stufe 2:** zusätzlich Läufe, Spur und Fotos, sichtbar auf Partnerservern.",
      "Ort, genaue Startzeit und Puls san einzeln abschaltbar; Puls is von vornherein aus. Unter 16 geht nix hinaus.",
      "A Widerruf wirkt sofort: Signierte Löschmarken holen die Daten auf allen Servern zurück.",
    ],
  },
  next: {
    h: "Wie’s weitergeht",
    p: "In den nächsten Teilen: wie die Server einander vertrauen (Signaturen, Serverliste, Wurzelschlüssel), wie Daten über Knoten weitergereicht werden, die keine direkten Partner san, und wie a Ersatzserver einspringt, wenn a Knoten ausfällt.",
  },
  bild: {
    betreiber: "Betreiber {x}", weitere: "weitere Betreiber", app: "App {x}", rest: "REST-API", knoten: "Knoten {x}",
    direkt: "Web · Apps · Uhren", auswertung: "pumpfoil.org-Auswertung",
    legende: ["Rohdaten bleiben beim Betreiber — geteilt werden nur Ergebnisse.", "Jeder Knoten rechnet mit derselben Auswertung.", "Updates der Auswertung san versioniert und werden vorab zu fixen Stichtagen ausg’rollt."],
    cap: "Jeder Betreiber betreibt seinen eigenen Knoten, und jeder Knoten rechnet mit derselben pumpfoil.org-Auswertung. Apps binden sich per REST-API an, der Knoten wertet aus und redet mit dem Netz. Bei pumpfoil.org gibt’s keine App dazwischen: Web, Apps und Uhren reden direkt mit dem Knoten.",
  },
  alt: {
    dream: "Unser Traum: alle Plattformen, eine Bestenliste. Pumpfoilen wird dezentral.",
    email: "In einem Satz: wie E-Mail, nur fürs Pumpfoilen. Verschiedene Anbieter, a Netz.",
    anyApp: "Gemeinsame Bestenlisten: mit jeder App fahren, gemeinsam in die Wertung. Fahrer verschiedener Plattformen in einer Rangliste.",
    nothingChanges: "Nix ändert sich, solang du ned Ja sagst. Dein Konto, deine Apps, deine Sessions bleiben, wo sie san.",
    oneTick: "Deine Wahl, Stufe 1: a Hakerl, und du stehst auf der Liste — der Zustimmungsdialog mit Stufe 1 und Stufe 2.",
    gdpr: "Deine Daten: DSGVO is schwer, wir machen’s dir leicht. Nix wird ohne dein Ja geteilt.",
  },
};
export default t;
