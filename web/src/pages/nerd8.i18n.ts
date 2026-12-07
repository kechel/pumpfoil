// Inhalte für die Nerd-Analysen Teil 8 (Federation: Vertrauen und Weiterreichen). Entwurf 07.12.2026 (Jan: „bau direkt
// mal teil 8"); erst Deutsch + Englisch (Rückfall Englisch), weitere Sprachen nach Jans OK.
// Rich-Markup: **fett**, `code`, *kursiv*, [label](/pfad). Keine geraden Anführungszeichen in Strings.
//
// INHALTSREGELN wie Teil 7: nur Gebautes (Quelle: Admin › Federation › Hilfe › Stufen = web/src/federation/i18n/de.ts
// stufen.k.*, server/app/federation/), KEINE Partner- oder Plattformnamen außer pumpfoil.org, nur Technik.
import type { Lang } from "../i18n";
import DeAt from "./nerd8/de-AT";
import Gsw from "./nerd8/gsw";
import Fr from "./nerd8/fr";
import It from "./nerd8/it";
import Es from "./nerd8/es";
import Pt from "./nerd8/pt";
import PtPt from "./nerd8/pt-PT";
import Nl from "./nerd8/nl";
import Nb from "./nerd8/nb";
import Fi from "./nerd8/fi";
import Cs from "./nerd8/cs";
import Pl from "./nerd8/pl";
import Ru from "./nerd8/ru";
import Hr from "./nerd8/hr";
import Hu from "./nerd8/hu";
import Ja from "./nerd8/ja";
import Zh from "./nerd8/zh";
import Id from "./nerd8/id";
import Da from "./nerd8/da";
import Sv from "./nerd8/sv";

export interface N8 {
  back: string;
  h1: string;
  subtitle: string;
  intro: string;
  schluessel: { h: string; p: string; li: string[] };
  liste: { h: string; p: string; li: string[]; p2: string };
  arbeit: { h: string; p: string };
  relay: { h: string; p: string; li: string[]; p2: string };
  loeschen: { h: string; p: string; li: string[] };
  next: { h: string; p: string };
  /** Schaubild: Vertrauenskette links, Weiterreichen rechts */
  bild: {
    wurzeln: string; zweiVonDrei: string; liste: string; listeInhalt: string; arbeit: string; arbeitInhalt: string;
    heimat: string; weiter: string; empfaenger: string; signiert: string; unveraendert: string; prueft: string;
    schluesselVon: string; links: string; rechts: string; cap: string;
  };
  /** Grafiken je Abschnitt (07.12.2026, Jan: „mit ein paar weiteren grafiken an je abschnitt"); {x} = Buchstabe */
  g: {
    knoten: string; anfrage: string; zeit: string; an: string; signatur: string; privat: string; prueft: string; wiederholt: string;
    version: string; server: string; schluessel: string; betreiber: string; land: string; gesperrt: string; signaturen: string;
    alt: string; neu: string; nurHoeher: string;
    selten: string; setztEin: string; routine: string; fassung: string; freigabe: string; entzogen: string;
    gastgeber: string; versiegelt: string; kannNicht: string; oeffnet: string;
    loescht: string; marke: string; weg: string; minuten: string;
    cap1: string; cap2: string; cap3: string; cap4: string; cap5: string;
  };
}

const en: N8 = {
  back: "← Part 7: The Federation",
  h1: "Part 8: Trust without a centre",
  subtitle: "Keys, a signed server list and receipts — how nodes know whom to believe",
  intro:
    "Part 7 showed the idea: many independent servers, one shared analysis. That raises a question every network has to answer: **without a central server, whom does a node believe?** Who may join, whose numbers count, and how can a node be sure that a session really comes from the rider’s home node? The answer has three parts: every node has a **key**, a **signed server list** says which keys belong to the network, and every entry carries a **receipt** from its home node.",
  schluessel: {
    h: "Every node has a key",
    p: "When a node is set up it creates its own key pair (**Ed25519**). The private key never leaves the server; the public key is its identity in the network.",
    li: [
      "**Every request between servers is signed** — with the time (±5 minutes), bound to the receiving server; writing requests cannot be replayed.",
      "Refusals are signed too (blocked, not a partner, on the block list). After that the sender only asks again every 30 minutes.",
      "Every node publishes a signed **manifest**: operator, privacy contact, jurisdiction, hosting country, the levels it offers and the version of the network agreement it accepted.",
    ],
  },
  liste: {
    h: "The server list and the root keys",
    p: "Which keys belong to the network is written in the **server list**. It is only valid with signatures from **2 of 3 root keys**. Their private parts are kept offline by separate custodians; the public parts are built into the code — so every node checks the list itself, nobody has to trust a download server.",
    li: [
      "The list is a **directory** (server, key, operator, country, hash of the manifest) and a **block list**.",
      "Only a **higher version** replaces the current one — an old list cannot be played back.",
      "A listed server is only accepted with **its** listed key.",
      "A blocked server gets nothing and delivers nothing, not even via other nodes, and its data is deleted everywhere.",
    ],
    p2: "Why 2 of 3? A single lost or stolen key breaks nothing: it can neither sign a list alone nor stop the network from signing a new one.",
  },
  arbeit: {
    h: "A working key for the routine",
    p: "The root keys are used as rarely as possible. Day-to-day documents — the **versions of the analysis** from part 7 and the released code versions — are signed by a **working key**. The roots appoint it in the server list, for this purpose only, and only the roots can replace or revoke it. Is it revoked or expired, its documents stop counting immediately.",
  },
  relay: {
    h: "Passing data on — without having to trust the messenger",
    p: "Not every node is a direct partner of every other node. Data therefore also travels **through nodes in between** (relay). The trick: the messenger does not need to be trusted.",
    li: [
      "The **home node signs every entry** (a receipt). Nodes in between pass it on unchanged — they can neither alter it nor slip in anything the home did not sign.",
      "The receiver checks the signature against the home node’s key **from the server list**. It only stores an entry if the receipt is valid and says the rider shares it network-wide.",
      "A receipt replayed later has no effect and is not passed on.",
      "Details (level 2) only travel over connections where both sides allow level 2. Event data for a federation-wide event is **sealed** for the hosting node (X25519, AES-GCM) — nodes in between cannot read it.",
      "Every 6 hours each home signs a list of what it has in the network. What is not on it, receivers delete; without a valid list for 7 days, that home’s data disappears.",
    ],
    p2: "Every operator decides for its own node whether it passes on data from others at all, and can block a node completely.",
  },
  loeschen: {
    h: "Deleting travels too",
    p: "What was passed on must be retrievable. That is why deletion takes the same paths as the data:",
    li: [
      "If a rider deletes a session, withdraws consent or deletes the account, the home node sends **signed deletion markers**.",
      "They travel the same way as the data — usually the copies are gone everywhere within minutes.",
      "Deletion markers are only accepted with a receipt from the home node, exactly for this kind of deletion.",
    ],
  },
  next: {
    h: "What comes next",
    p: "In part 9: what happens when a node fails — how a standby server of the same operator keeps a running copy and steps in, and how watches and apps find it on their own.",
  },
  bild: {
    wurzeln: "Root keys", zweiVonDrei: "2 of 3 sign · kept offline", liste: "Server list", listeInhalt: "nodes · keys · operators · block list",
    arbeit: "Working key", arbeitInhalt: "analysis versions · releases", heimat: "Home node", weiter: "Node in between",
    empfaenger: "Receiving node", signiert: "signs the entry", unveraendert: "passes it on unchanged", prueft: "checks the signature",
    schluesselVon: "key of the home node", links: "Who belongs to the network", rechts: "How data travels", cap:
      "Left: the root keys sign the server list, which names every node with its key; for routine documents they appoint a working key. Right: the home node signs every entry, nodes in between pass it on unchanged, the receiver checks the signature with the home node’s key from the server list.",
  },
  g: {
    knoten: "Node {x}", anfrage: "Request", zeit: "time ±5 min", an: "to: node B", signatur: "signature of A",
    privat: "private key stays here", prueft: "checks with A’s public key", wiederholt: "same request again → refused",
    version: "Version", server: "Server", schluessel: "Key", betreiber: "Operator", land: "Country", gesperrt: "blocked",
    signaturen: "signatures", alt: "older", neu: "newer", nurHoeher: "only a higher version replaces the current one",
    selten: "rarely · offline", setztEin: "appoints · purpose · valid until", routine: "signs the routine",
    fassung: "Analysis version", freigabe: "Released code version", entzogen: "revoked → documents invalid",
    gastgeber: "Event host", versiegelt: "sealed for the host", kannNicht: "cannot read it", oeffnet: "opens and scores",
    loescht: "Rider deletes", marke: "signed deletion marker", weg: "copy deleted", minuten: "usually within minutes",
    cap1: "Every request carries the time, the receiver and the sender’s signature. The receiver checks it with the sender’s public key; a request played back a second time is refused.",
    cap2: "The server list names every node with its key, operator and country, plus the blocked ones. It needs 2 of the 3 root signatures, and only a higher version replaces the current one.",
    cap3: "The root keys appoint the working key once, for a purpose and a period. It signs the routine; revoked or expired, its documents stop counting at once.",
    cap4: "Event data is sealed for the hosting node. Nodes in between pass the sealed packet on, but cannot open it.",
    cap5: "A deletion travels as a signed marker along the same paths as the data — the copies disappear everywhere.",
  },
};

const de: N8 = {
  back: "← Teil 7: Die Federation",
  h1: "Teil 8: Vertrauen ohne Zentrale",
  subtitle: "Schlüssel, eine signierte Serverliste und Belege — woher ein Knoten weiß, wem er glauben kann",
  intro:
    "Teil 7 hat die Idee gezeigt: viele unabhängige Server, eine gemeinsame Auswertung. Daraus folgt eine Frage, die jedes Netz beantworten muss: **Wem glaubt ein Knoten, wenn es keine Zentrale gibt?** Wer darf mitmachen, wessen Zahlen zählen, und woher weiß ein Knoten, dass eine Session wirklich vom Heimatknoten des Fahrers kommt? Die Antwort hat drei Teile: Jeder Knoten hat einen **Schlüssel**, eine **signierte Serverliste** sagt, welche Schlüssel zum Netz gehören, und jeder Eintrag trägt einen **Beleg** seines Heimatknotens.",
  schluessel: {
    h: "Jeder Knoten hat einen Schlüssel",
    p: "Beim Einrichten erzeugt jeder Knoten sein eigenes Schlüsselpaar (**Ed25519**). Der private Schlüssel verlässt den Server nie; der öffentliche ist seine Identität im Netz.",
    li: [
      "**Jede Anfrage zwischen Servern ist signiert** — mit Uhrzeit (±5 Minuten), an den Empfänger gebunden; schreibende Anfragen lassen sich nicht wiederholen.",
      "Auch Absagen kommen signiert zurück (blockiert, kein Partner, auf der Sperrliste). Danach fragt der Absender nur noch alle 30 Minuten.",
      "Jeder Knoten veröffentlicht ein signiertes **Manifest**: Betreiber, Datenschutz-Kontakt, Rechtsraum, Hosting-Land, angebotene Stufen und die angenommene Fassung der Netzvereinbarung.",
    ],
  },
  liste: {
    h: "Die Serverliste und die Wurzelschlüssel",
    p: "Welche Schlüssel zum Netz gehören, steht in der **Serverliste**. Sie gilt nur mit Unterschriften von **2 der 3 Wurzelschlüssel**. Deren private Teile liegen offline bei getrennten Verwahrern, die öffentlichen Teile stehen fest im Code — so prüft jeder Knoten die Liste selbst, niemand muss einem Download-Server vertrauen.",
    li: [
      "Die Liste ist ein **Verzeichnis** (Server, Schlüssel, Betreiber, Land, Hash des Manifests) und eine **Sperrliste**.",
      "Nur eine **höhere Version** ersetzt die aktuelle — eine alte Liste lässt sich nicht wieder einspielen.",
      "Ein gelisteter Server wird nur mit **seinem** gelisteten Schlüssel angenommen.",
      "Ein gesperrter Server bekommt und liefert nichts mehr, auch nicht über andere Knoten, und seine Daten werden überall gelöscht.",
    ],
    p2: "Warum 2 von 3? Ein einzelner verlorener oder gestohlener Schlüssel richtet nichts an: Er kann allein keine Liste signieren und das Netz nicht daran hindern, eine neue zu signieren.",
  },
  arbeit: {
    h: "Ein Arbeitsschlüssel für die Routine",
    p: "Die Wurzelschlüssel werden so selten wie möglich benutzt. Die Dokumente des Alltags — die **Fassungen der Auswertung** aus Teil 7 und die freigegebenen Code-Stände — signiert ein **Arbeitsschlüssel**. Ihn setzen die Wurzeln in der Serverliste ein, nur für diesen Zweck, und nur sie können ihn tauschen oder entziehen. Wird er entzogen oder läuft er ab, gelten seine Dokumente sofort nicht mehr.",
  },
  relay: {
    h: "Weiterreichen — ohne dem Boten vertrauen zu müssen",
    p: "Nicht jeder Knoten ist direkter Partner jedes anderen. Daten reisen deshalb auch **über Knoten dazwischen** (Relay). Der Kniff: Dem Boten muss man nicht vertrauen.",
    li: [
      "Der **Heimatknoten signiert jeden Eintrag** (Beleg). Knoten dazwischen reichen ihn unverändert weiter — sie können nichts ändern und nichts einschleusen, was die Heimat nicht signiert hat.",
      "Der Empfänger prüft die Signatur mit dem Schlüssel des Heimatknotens **aus der Serverliste**. Abgelegt wird nur, wenn der Beleg gültig ist und sagt, dass der Fahrer netzweit teilt.",
      "Ein später wieder eingespielter Beleg bleibt ohne Wirkung und wird nicht weitergereicht.",
      "Details (Stufe 2) reisen nur über Verbindungen, bei denen beide Seiten Stufe 2 erlauben. Event-Daten eines federationsweiten Events sind für den Gastgeber **versiegelt** (X25519, AES-GCM) — Knoten dazwischen können sie nicht lesen.",
      "Alle 6 Stunden signiert jede Heimat eine Liste dessen, was sie im Netz hat. Was nicht draufsteht, löschen die Empfänger; ohne gültige Liste seit 7 Tagen verschwinden die Daten dieser Heimat.",
    ],
    p2: "Jeder Betreiber entscheidet für seinen Knoten, ob er Daten anderer überhaupt weiterreicht, und kann einen Knoten ganz blockieren.",
  },
  loeschen: {
    h: "Auch das Löschen reist mit",
    p: "Was weitergegeben wurde, muss sich zurückholen lassen. Deshalb nimmt das Löschen dieselben Wege wie die Daten:",
    li: [
      "Löscht ein Fahrer eine Session, widerruft er seine Zustimmung oder löscht er sein Konto, schickt der Heimatknoten **signierte Löschmarken**.",
      "Sie reisen auf demselben Weg wie die Daten — meist sind die Kopien innerhalb von Minuten überall weg.",
      "Löschmarken werden nur mit einem Beleg des Heimatknotens angenommen, genau für diese Art von Löschung.",
    ],
  },
  next: {
    h: "Wie es weitergeht",
    p: "In Teil 9: was passiert, wenn ein Knoten ausfällt — wie ein Ersatzserver desselben Betreibers eine laufende Kopie hält und einspringt, und wie Uhren und Apps ihn von selbst finden.",
  },
  bild: {
    wurzeln: "Wurzelschlüssel", zweiVonDrei: "2 von 3 signieren · offline verwahrt", liste: "Serverliste", listeInhalt: "Knoten · Schlüssel · Betreiber · Sperrliste",
    arbeit: "Arbeitsschlüssel", arbeitInhalt: "Fassungen der Auswertung · Freigaben", heimat: "Heimatknoten", weiter: "Knoten dazwischen",
    empfaenger: "Empfänger", signiert: "signiert den Eintrag", unveraendert: "reicht unverändert weiter", prueft: "prüft die Signatur",
    schluesselVon: "Schlüssel der Heimat", links: "Wer zum Netz gehört", rechts: "Wie Daten reisen", cap:
      "Links: Die Wurzelschlüssel signieren die Serverliste, die jeden Knoten mit seinem Schlüssel nennt; für Routine-Dokumente setzen sie einen Arbeitsschlüssel ein. Rechts: Der Heimatknoten signiert jeden Eintrag, Knoten dazwischen reichen ihn unverändert weiter, der Empfänger prüft die Signatur mit dem Schlüssel der Heimat aus der Serverliste.",
  },
  g: {
    knoten: "Knoten {x}", anfrage: "Anfrage", zeit: "Uhrzeit ±5 min", an: "an: Knoten B", signatur: "Signatur von A",
    privat: "privater Schlüssel bleibt hier", prueft: "prüft mit dem öffentlichen Schlüssel von A", wiederholt: "dieselbe Anfrage noch einmal → abgelehnt",
    version: "Version", server: "Server", schluessel: "Schlüssel", betreiber: "Betreiber", land: "Land", gesperrt: "gesperrt",
    signaturen: "Signaturen", alt: "älter", neu: "neuer", nurHoeher: "nur eine höhere Version ersetzt die aktuelle",
    selten: "selten · offline", setztEin: "setzt ein · Zweck · gültig bis", routine: "signiert die Routine",
    fassung: "Fassung der Auswertung", freigabe: "Freigegebener Code-Stand", entzogen: "entzogen → Dokumente ungültig",
    gastgeber: "Gastgeber des Events", versiegelt: "versiegelt für den Gastgeber", kannNicht: "kann es nicht lesen", oeffnet: "öffnet und wertet",
    loescht: "Fahrer löscht", marke: "signierte Löschmarke", weg: "Kopie gelöscht", minuten: "meist innerhalb von Minuten",
    cap1: "Jede Anfrage trägt Uhrzeit, Empfänger und die Signatur des Absenders. Der Empfänger prüft sie mit dessen öffentlichem Schlüssel; dieselbe Anfrage ein zweites Mal wird abgelehnt.",
    cap2: "Die Serverliste nennt jeden Knoten mit Schlüssel, Betreiber und Land, dazu die gesperrten. Sie braucht 2 der 3 Wurzel-Signaturen, und nur eine höhere Version ersetzt die aktuelle.",
    cap3: "Die Wurzelschlüssel setzen den Arbeitsschlüssel einmal ein, für einen Zweck und eine Frist. Er signiert die Routine; entzogen oder abgelaufen, gelten seine Dokumente sofort nicht mehr.",
    cap4: "Event-Daten sind für den Gastgeber versiegelt. Knoten dazwischen reichen das versiegelte Paket weiter, können es aber nicht öffnen.",
    cap5: "Eine Löschung reist als signierte Marke auf denselben Wegen wie die Daten — die Kopien verschwinden überall.",
  },
};

// Uebersetzungen in nerd8/<sprache>.ts (07.12.2026); dort auch Menue- und Startseiten-Text (nav, land)
export const NERD8: Partial<Record<Lang, N8>> = { en, de, "de-AT": DeAt, "gsw": Gsw, "fr": Fr, "it": It, "es": Es, "pt": Pt, "pt-PT": PtPt, "nl": Nl, "nb": Nb, "fi": Fi, "cs": Cs, "pl": Pl, "ru": Ru, "hr": Hr, "hu": Hu, "ja": Ja, "zh": Zh, "id": Id, "da": Da, "sv": Sv };
