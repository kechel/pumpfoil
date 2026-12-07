import type { N8 } from "../nerd8.i18n";
/** Menu label (EN "Trust without a centre", DE "Vertrauen ohne Zentrale") */
export const nav = "Vertroue ohni Zentrale";
/** One-line landing link text (EN "Trust without a centre: keys, a signed server list and receipts") */
export const land = "Vertroue ohni Zentrale: Schlüssel, e signierti Serverliste und Beleg";
const t: N8 = {
  back: "← Teil 7: D Federation",
  h1: "Teil 8: Vertroue ohni Zentrale",
  subtitle: "Schlüssel, e signierti Serverliste und Beleg — wohär en Knoten weiss, wem er cha glaube",
  intro:
    "Teil 7 hät d Idee zeigt: vill unabhängigi Server, ei gmeinsami Uswärtig. Drus folgt e Frag, wo jedes Netz beantworte muess: **Wem glaubt en Knoten, wänn’s kei Zentrale git?** Wär dörf mitmache, wem sini Zahle zelled, und wohär weiss en Knoten, dass e Session würkli vom Heimatknoten vom Fahrer chunnt? D Antwort hät drü Teil: Jede Knoten hät en **Schlüssel**, e **signierti Serverliste** seit, weli Schlüssel zum Netz ghöred, und jede Iitrag treit en **Beleg** vo sim Heimatknoten.",
  schluessel: {
    h: "Jede Knoten hät en Schlüssel",
    p: "Bim Iirichte erzüügt jede Knoten sis eigete Schlüsselpaar (**Ed25519**). De privat Schlüssel verlaht de Server nie; de öffentlich isch sini Identität im Netz.",
    li: [
      "**Jedi Aafrag zwüsche Server isch signiert** — mit de Ziit (±5 Minute), a de Empfänger bunde; schriibendi Aafrage chönd nöd widerholt wärde.",
      "Au Absage chömed signiert zrugg (blockiert, kei Partner, uf de Sperrliste). Dänn fragt de Absänder nur no alli 30 Minute.",
      "Jede Knoten veröffentlicht es signierts **Manifest**: Betriiber, Dateschutz-Kontakt, Rächtsruum, Hosting-Land, d Stufe, won er aabüütet, und d Fassig vo de Netzvereinbarig, won er aagnoh hät.",
    ],
  },
  liste: {
    h: "D Serverliste und d Wurzelschlüssel",
    p: "Weli Schlüssel zum Netz ghöred, staht i de **Serverliste**. Si gilt nur mit Unterschrifte vo **2 vo de 3 Wurzelschlüssel**. Iri private Teil liged offline bi getrännte Verwahrer, di öffentliche Teil sind fix im Code — so prüeft jede Knoten d Liste sälber, niemer muess emne Download-Server vertroue.",
    li: [
      "D Liste isch es **Verzeichnis** (Server, Schlüssel, Betriiber, Land, Hash vom Manifest) und e **Sperrliste**.",
      "Nur e **höcheri Version** ersetzt di aktuelli — e alti Liste chamer nöd nomal iispile.",
      "En glischtete Server wird nur mit **sim** glischtete Schlüssel aagnoh.",
      "En gsperrte Server überchunnt und liferet nüüt meh, au nöd über anderi Knoten, und sini Date wärded überall glöscht.",
    ],
    p2: "Werum 2 vo 3? En einzelne verlorene oder gstohlene Schlüssel richtet nüüt aa: Er cha ellei kei Liste signiere und s Netz nöd dra hindere, e neui z signiere.",
  },
  arbeit: {
    h: "En Arbetsschlüssel für d Routine",
    p: "D Wurzelschlüssel bruucht mer so sälte wie mögli. D Dokumänt vom Alltag — d **Fassige vo de Uswärtig** us Teil 7 und di freigäbne Code-Ständ — signiert en **Arbetsschlüssel**. Dä setzed d Wurzle i de Serverliste ii, nur für dä Zwäck, und nur si chönd en tuusche oder entzieh. Wird er entzoge oder lauft er ab, gälted sini Dokumänt sofort nüme.",
  },
  relay: {
    h: "Wiitergä — ohni em Bote müesse z vertroue",
    p: "Nöd jede Knoten isch direkte Partner vo jedem andere. Drum reised Date au **über Knoten dezwüsche** (Relay). De Trick: Em Bote muess mer nöd vertroue.",
    li: [
      "De **Heimatknoten signiert jede Iitrag** (Beleg). Knoten dezwüsche gänd en unveränderet wiiter — si chönd nüüt ändere und nüüt iischmuggle, was d Heimat nöd signiert hät.",
      "De Empfänger prüeft d Signatur mit em Schlüssel vom Heimatknoten **us de Serverliste**. Abgleit wird nur, wänn de Beleg gültig isch und seit, dass de Fahrer netzwiit teilt.",
      "En Beleg, wo spöter nomal iigspilt wird, blibt ohni Würkig und wird nöd wiitergä.",
      "Details (Stufe 2) reised nur über Verbindige, wo beidi Siite Stufe 2 erlaubed. Event-Date vomne federationswiite Event sind für de Gastgäber **versiglet** (X25519, AES-GCM) — Knoten dezwüsche chönd si nöd läse.",
      "Alli 6 Stund signiert jedi Heimat e Liste vo däm, wo si im Netz hät. Was nöd druf staht, lösched d Empfänger; ohni gülti Liste sit 7 Täg verschwinded d Date vo dere Heimat.",
    ],
    p2: "Jede Betriiber entscheidet für sin Knoten, ob er Date vo andere überhaupt wiitergit, und chan en Knoten ganz blockiere.",
  },
  loeschen: {
    h: "Au s Lösche reist mit",
    p: "Was wiitergä worde isch, muess mer zruggholle chöne. Drum nimmt s Lösche di gliiche Wäg wie d Date:",
    li: [
      "Löscht en Fahrer e Session, zieht er sini Zuestimmig zrugg oder löscht er sis Konto, schickt de Heimatknoten **signierti Löschmarke**.",
      "Si reised uf em gliiche Wäg wie d Date — meischtens sind d Kopie innert Minute überall weg.",
      "Löschmarke wärded nur mit emne Beleg vom Heimatknoten aagnoh, genau für die Art vo Löschig.",
    ],
  },
  next: {
    h: "Wie’s wiitergaht",
    p: "I Teil 9: was passiert, wänn en Knoten usfallt — wie en Ersatzserver vom gliiche Betriiber e laufendi Kopie hät und iispringt, und wie Uhre und Apps en vo sälber finded.",
  },
  bild: {
    wurzeln: "Wurzelschlüssel", zweiVonDrei: "2 vo 3 signiered · offline verwahrt", liste: "Serverliste", listeInhalt: "Knoten · Schlüssel · Betriiber · Sperrliste",
    arbeit: "Arbetsschlüssel", arbeitInhalt: "Fassige vo de Uswärtig · Freigabe", heimat: "Heimatknoten", weiter: "Knoten dezwüsche",
    empfaenger: "Empfänger", signiert: "signiert de Iitrag", unveraendert: "git en unveränderet wiiter", prueft: "prüeft d Signatur",
    schluesselVon: "Schlüssel vo de Heimat", links: "Wär zum Netz ghört", rechts: "Wie Date reised", cap:
      "Links: D Wurzelschlüssel signiered d Serverliste, wo jede Knoten mit sim Schlüssel nännt; für Routine-Dokumänt setzed si en Arbetsschlüssel ii. Rächts: De Heimatknoten signiert jede Iitrag, Knoten dezwüsche gänd en unveränderet wiiter, de Empfänger prüeft d Signatur mit em Schlüssel vo de Heimat us de Serverliste.",
  },
  g: {
    knoten: "Knoten {x}", anfrage: "Aafrag", zeit: "Ziit ±5 min", an: "a: Knoten B", signatur: "Signatur vo A",
    privat: "privat Schlüssel blibt da", prueft: "prüeft mit öffentl. Schlüssel vo A", wiederholt: "gliichi Aafrag nomal → abglehnt",
    version: "Version", server: "Server", schluessel: "Schlüssel", betreiber: "Betriiber", land: "Land", gesperrt: "gsperrt",
    signaturen: "Signature", alt: "älter", neu: "neuer", nurHoeher: "nur e höcheri Version ersetzt di aktuelli",
    selten: "sälte · offline", setztEin: "setzt ii · Zwäck · gültig bis", routine: "signiert d Routine",
    fassung: "Fassig vo de Uswärtig", freigabe: "Freigäbne Code-Stand", entzogen: "entzoge → Dokumänt ungültig",
    gastgeber: "Event-Gastgäber", versiegelt: "versiglet für Gastgäber", kannNicht: "chas nöd läse", oeffnet: "macht uf, wertet us",
    loescht: "Fahrer löscht", marke: "signierti Löschmarke", weg: "Kopie glöscht", minuten: "meischtens innert Minute",
    cap1: "Jedi Aafrag treit d Ziit, de Empfänger und d Signatur vom Absänder. De Empfänger prüeft si mit em öffentliche Schlüssel vom Absänder; e Aafrag, wo es zweits Mal iigspilt wird, wird abglehnt.",
    cap2: "D Serverliste nännt jede Knoten mit Schlüssel, Betriiber und Land, derzue di gsperrte. Si bruucht 2 vo de 3 Wurzel-Signature, und nur e höcheri Version ersetzt di aktuelli.",
    cap3: "D Wurzelschlüssel setzed de Arbetsschlüssel eimal ii, für en Zwäck und e Ziitspanne. Er signiert d Routine; wird er entzoge oder lauft er ab, gälted sini Dokumänt sofort nüme.",
    cap4: "Event-Date sind für de Gastgäber-Knoten versiglet. Knoten dezwüsche gänd s versiglete Paket wiiter, chönd s aber nöd ufmache.",
    cap5: "E Löschig reist als signierti Löschmarke uf de gliiche Wäg wie d Date — d Kopie verschwinded überall.",
  },
};
export default t;
