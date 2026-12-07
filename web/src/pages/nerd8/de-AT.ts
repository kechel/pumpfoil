import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Vertrauen ohne Zentrale";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Vertrauen ohne Zentrale: Schlüssel, a signierte Serverliste und Belege";
const t: N8 = {
  back: "← Teil 7: Die Federation",
  h1: "Teil 8: Vertrauen ohne Zentrale",
  subtitle: "Schlüssel, a signierte Serverliste und Belege — woher a Knoten weiß, wem er glauben kann",
  intro:
    "Teil 7 hat die Idee zeigt: viele unabhängige Server, eine gemeinsame Auswertung. Daraus folgt a Frage, die jedes Netz beantworten muss: **Wem glaubt a Knoten, wenn’s keine Zentrale gibt?** Wer darf mitmachen, wessen Zahlen zählen, und woher weiß a Knoten, dass a Session wirklich vom Heimatknoten des Fahrers kommt? Die Antwort hat drei Teile: Jeder Knoten hat an **Schlüssel**, a **signierte Serverliste** sagt, welche Schlüssel zum Netz g’hören, und jeder Eintrag tragt an **Beleg** von seinem Heimatknoten.",
  schluessel: {
    h: "Jeder Knoten hat an Schlüssel",
    p: "Beim Einrichten erzeugt jeder Knoten sein eigenes Schlüsselpaar (**Ed25519**). Der private Schlüssel verlässt den Server nie; der öffentliche is seine Identität im Netz.",
    li: [
      "**Jede Anfrage zwischen Servern is signiert** — mit Uhrzeit (±5 Minuten), an den Empfänger gebunden; schreibende Anfragen lassen sich ned wiederholen.",
      "A Absagen kommen signiert zurück (blockiert, kein Partner, auf der Sperrliste). Danach fragt der Absender nur mehr alle 30 Minuten.",
      "Jeder Knoten veröffentlicht a signiertes **Manifest**: Betreiber, Datenschutz-Kontakt, Rechtsraum, Hosting-Land, angebotene Stufen und die angenommene Fassung der Netzvereinbarung.",
    ],
  },
  liste: {
    h: "Die Serverliste und die Wurzelschlüssel",
    p: "Welche Schlüssel zum Netz g’hören, steht in der **Serverliste**. Sie gilt nur mit Unterschriften von **2 der 3 Wurzelschlüssel**. Deren private Teile liegen offline bei getrennten Verwahrern, die öffentlichen Teile stehen fix im Code — so prüft jeder Knoten die Liste selber, niemand muss einem Download-Server vertrauen.",
    li: [
      "Die Liste is a **Verzeichnis** (Server, Schlüssel, Betreiber, Land, Hash vom Manifest) und a **Sperrliste**.",
      "Nur a **höhere Version** ersetzt die aktuelle — a alte Liste lasst sich ned wieder einspielen.",
      "A gelisteter Server wird nur mit **seinem** gelisteten Schlüssel ang’nommen.",
      "A g’sperrter Server kriegt und liefert nix mehr, a ned über andere Knoten, und seine Daten werden überall g’löscht.",
    ],
    p2: "Warum 2 von 3? A einzelner verlorener oder g’stohlener Schlüssel richtet nix an: Er kann allein keine Liste signieren und das Netz ned dran hindern, a neue zu signieren.",
  },
  arbeit: {
    h: "A Arbeitsschlüssel für die Routine",
    p: "Die Wurzelschlüssel werden so selten wie möglich benutzt. Die Dokumente vom Alltag — die **Fassungen der Auswertung** aus Teil 7 und die freigegebenen Code-Stände — signiert a **Arbeitsschlüssel**. Den setzen die Wurzeln in der Serverliste ein, nur für diesen Zweck, und nur sie können ihn tauschen oder entziehen. Wird er entzogen oder lauft er ab, gelten seine Dokumente sofort nimmer.",
  },
  relay: {
    h: "Weiterreichen — ohne dem Boten vertrauen zu müssen",
    p: "Ned jeder Knoten is direkter Partner von jedem anderen. Daten reisen deshalb a **über Knoten dazwischen** (Relay). Der Kniff: Dem Boten muss ma ned vertrauen.",
    li: [
      "Der **Heimatknoten signiert jeden Eintrag** (Beleg). Knoten dazwischen reichen ihn unverändert weiter — sie können nix ändern und nix einschleusen, was die Heimat ned signiert hat.",
      "Der Empfänger prüft die Signatur mit dem Schlüssel vom Heimatknoten **aus der Serverliste**. Abg’legt wird nur, wenn der Beleg gültig is und sagt, dass der Fahrer netzweit teilt.",
      "A später wieder eing’spielter Beleg bleibt ohne Wirkung und wird ned weitergereicht.",
      "Details (Stufe 2) reisen nur über Verbindungen, bei denen beide Seiten Stufe 2 erlauben. Event-Daten von an federationsweiten Event san für den Gastgeber **versiegelt** (X25519, AES-GCM) — Knoten dazwischen können sie ned lesen.",
      "Alle 6 Stunden signiert jede Heimat a Liste von dem, was sie im Netz hat. Was ned draufsteht, löschen die Empfänger; ohne gültige Liste seit 7 Tagen verschwinden die Daten von dieser Heimat.",
    ],
    p2: "Jeder Betreiber entscheidet für seinen Knoten, ob er Daten von anderen überhaupt weiterreicht, und kann an Knoten ganz blockieren.",
  },
  loeschen: {
    h: "A das Löschen reist mit",
    p: "Was weitergegeben worden is, muss sich zurückholen lassen. Deshalb nimmt das Löschen dieselben Wege wie die Daten:",
    li: [
      "Löscht a Fahrer a Session, widerruft er seine Zustimmung oder löscht er sein Konto, schickt der Heimatknoten **signierte Löschmarken**.",
      "Die reisen auf demselben Weg wie die Daten — meistens san die Kopien innerhalb von Minuten überall weg.",
      "Löschmarken werden nur mit an Beleg vom Heimatknoten ang’nommen, genau für diese Art von Löschung.",
    ],
  },
  next: {
    h: "Wie’s weitergeht",
    p: "In Teil 9: was passiert, wenn a Knoten ausfällt — wie a Ersatzserver vom selben Betreiber a laufende Kopie halt und einspringt, und wie Uhren und Apps ihn von selber finden.",
  },
  bild: {
    wurzeln: "Wurzelschlüssel", zweiVonDrei: "2 von 3 signieren · offline verwahrt", liste: "Serverliste", listeInhalt: "Knoten · Schlüssel · Betreiber · Sperrliste",
    arbeit: "Arbeitsschlüssel", arbeitInhalt: "Fassungen der Auswertung · Freigaben", heimat: "Heimatknoten", weiter: "Knoten dazwischen",
    empfaenger: "Empfänger", signiert: "signiert den Eintrag", unveraendert: "reicht unverändert weiter", prueft: "prüft die Signatur",
    schluesselVon: "Schlüssel der Heimat", links: "Wer zum Netz g’hört", rechts: "Wie Daten reisen", cap:
      "Links: Die Wurzelschlüssel signieren die Serverliste, die jeden Knoten mit seinem Schlüssel nennt; für Routine-Dokumente setzen sie an Arbeitsschlüssel ein. Rechts: Der Heimatknoten signiert jeden Eintrag, Knoten dazwischen reichen ihn unverändert weiter, der Empfänger prüft die Signatur mit dem Schlüssel der Heimat aus der Serverliste.",
  },
  g: {
    knoten: "Knoten {x}", anfrage: "Anfrage", zeit: "Uhrzeit ±5 min", an: "an: Knoten B", signatur: "Signatur von A",
    privat: "privater Schlüssel bleibt da", prueft: "prüft mit öffentl. Schlüssel von A", wiederholt: "gleiche Anfrage nochmal → abg’lehnt",
    version: "Version", server: "Server", schluessel: "Schlüssel", betreiber: "Betreiber", land: "Land", gesperrt: "g’sperrt",
    signaturen: "Signaturen", alt: "älter", neu: "neuer", nurHoeher: "nur a höhere Version ersetzt die aktuelle",
    selten: "selten · offline", setztEin: "setzt ein · Zweck · gültig bis", routine: "signiert die Routine",
    fassung: "Fassung der Auswertung", freigabe: "Freigegebener Code-Stand", entzogen: "entzogen → Dokumente ungültig",
    gastgeber: "Event-Gastgeber", versiegelt: "versiegelt für Gastgeber", kannNicht: "kann’s ned lesen", oeffnet: "öffnet und wertet aus",
    loescht: "Fahrer löscht", marke: "signierte Löschmarke", weg: "Kopie g’löscht", minuten: "meistens in Minuten",
    cap1: "Jede Anfrage tragt die Uhrzeit, den Empfänger und die Signatur vom Absender. Der Empfänger prüft sie mit dem öffentlichen Schlüssel vom Absender; a Anfrage, die a zweites Mal eing’spielt wird, wird abg’lehnt.",
    cap2: "Die Serverliste nennt jeden Knoten mit Schlüssel, Betreiber und Land, dazu die g’sperrten. Sie braucht 2 der 3 Wurzel-Signaturen, und nur a höhere Version ersetzt die aktuelle.",
    cap3: "Die Wurzelschlüssel setzen den Arbeitsschlüssel einmal ein, für an Zweck und a Zeitspanne. Er signiert die Routine; wird er entzogen oder lauft er ab, gelten seine Dokumente sofort nimmer.",
    cap4: "Event-Daten san für den Gastgeber-Knoten versiegelt. Knoten dazwischen reichen das versiegelte Paket weiter, können’s aber ned öffnen.",
    cap5: "A Löschung reist als signierte Löschmarke auf denselben Wegen wie die Daten — die Kopien verschwinden überall.",
  },
};
export default t;
