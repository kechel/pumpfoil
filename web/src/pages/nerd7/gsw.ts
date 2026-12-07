import type { N7 } from "../nerd7.i18n";
/** Menu label for this article (like nav.nerd6 "Pumps and glides"; EN "The Federation", DE "Die Federation") */
export const nav = "D Federation";
/** One-line link text on the landing page (EN "The Federation: many servers, one analysis — how a platform becomes a network") */
export const land = "D Federation: vill Server, ei Uswärtig — wie us ere Plattform es Netz wird";
const t: N7 = {
  back: "← Teil 6: Pumps und Glite",
  h1: "Teil 7: D Federation",
  subtitle: "Vill Server, ei Uswärtig — wie us ere Plattform es Netz wird",
  intro:
    "Bis jetzt isch alles über en einzige Server gloffe: pumpfoil.org. Das isch bequem, hät aber en Haken: Server, Schlüssel und Date hanged a eim Ort. Fallt dä us, staht alles still. Und en Verein oder en anderi App, wo mitmache wott, muess iri Fahrer zu üs schicke. D **Pumpfoil Federation** drähjt das um: pumpfoil.org isch nüme *d* Plattform, sondern de **erscht Knoten** imne Netz us vilne.",
  why: {
    h: "Um was es gaht",
    p: "Eis Ziel staht über allem: **e gmeinsami Bestelischte, wo d Zahle würkli vergliichbar sind** — egal, uf welem Server öpper fahrt, mit welere Uhr und über weli App. Dezue chunnt:",
    li: [
      "**Kei einzelne Usfallpunkt.** Fallt en Server us, verlüürt d Community en Knoten, nöd s Netz.",
      "**Datehoheit.** D Date vomne Verein oder Aabieter liged uf däm sim eigete Server, nöd bi üs.",
      "**Offne Code.** Alles staht under AGPL uf GitHub. Jede Knoten lauft mit genau däm Code, Änderige müend veröffentlicht wärde — d Codebasis blibt ei.",
    ],
  },
  algo: {
    h: "Di gliich Uswärtig für alli",
    p: "E Rangliste isch nur fair, wänn jede Lauf uf di gliich Art erkännt und gmässe wird. Drum rächnet **jede Knoten mit exakt em gliiche Algorithmus** — Lauferkennig, Pump- und Gliterkennig und d Sprints us de Teil 2 bis 6.",
    li: [
      "Über de Quellcode, d Modell und d Tabälle vo de Uswärtig wird en **Fingerabdruck** gmacht. Jede Knoten meldet en, jede Netz-Iitrag treit en mit.",
      "Weli Fassig gilt, staht ire **signierte Liste**. E neui Fassig wird mit **7 Täg Vorlauf** aakündet. I dere Ziit rächned alli Knoten im Hintergrund vor und schalted am gliiche Tag um. Imne laufende Event wird nie umgstellt.",
      "En Iitrag, wo mit ere andere Uswärtig grächnet worde isch, zellt nach de Übergangsziit nüme i gmeinsame Wärtige.",
    ],
    p2: "So chan niemer mit ere *grosszügigere* Erkennig Rekord mache — au nöd us Versehe.",
  },
  nodes: {
    h: "Knoten bi verschiedene Betriiber",
    p: "En **Knoten** isch en vollständige Pumpfoil-Server: Datebank, Uswärtig, Konte, Bestelischte. Jede Betriiber — en Verband, en Verein, en App-Aabieter — betriibt sin eigete.",
    li: [
      "Jede Fahrer hät **genau ein Heimatknoten**. Det landed sini Ufnahme, det wärded si usgwärtet, det liged d Rohdate. **GPS-Rohdate und Beschlünigungswärt verlönd de Heimatknoten nie.**",
      "Weli Server zum Netz ghöred, staht ire **signierte Serverliste**. Si gilt nur mit Unterschrifte vo 2 vo de 3 Wurzelschlüssel, wo offline bi getrännte Verwahrer liged. En Server, wo Seich liferet, flügt über d Sperrliste use — als Ganzes.",
      "Jede Betriiber isch für sini Fahrer sälber verantwortlich, au nach DSGVO. Es git kei zentrali Datebank und keis gmeinsams Konto-Backend.",
    ],
  },
  rest: {
    h: "Aabindig per REST: d App blibt, de Knoten rächnet",
    p: "Nöd jede Aabieter wott e eigeti Weboberflächi. E Trainings-App hät iri Fahrer, ires Design, iri Uhre-Aabindig — si söll glich chöne mitmache. Dezue git’s d **REST-Schnittstell** vom Knoten:",
    li: [
      "D App schickt d Ufzeichnig (FIT, GPX oder TCX) a **ire eigete Knoten**.",
      "De Knoten **wärtet si us** — mit de gliiche Erkennig wie jede ander Knoten — und git Läuf, Strecke, Pumps und Sprints zrugg.",
      "Wänn de Fahrer zuegstimmt hät, **überträit de Knoten** d Ergebnis is Netz: signiert, nach sine Privatsphäre-Iistellige, mit Löschmarke, wänn er öppis löscht.",
    ],
    p2: "D App muess also weder d Analyse nachebaue no s Netzprotokoll rede. Si blibt, was si isch; Uswärtig und Netz übernimmt de Knoten. En Knoten chan derfür au **chopflos** laufe — ganz ohni öffentlichi Websiite, nur mit de Schnittstell.",
  },
  consent: {
    h: "Nüüt ohni Zuestimmig",
    p: "Is Netz gaht nur, was de Fahrer usdrücklich freigit. D Vorgab isch: **nöd mitmache**.",
    li: [
      "**Stufe 1:** Kennzahle pro Session für d weltwiite Bestelischte und s Performance Board.",
      "**Stufe 2:** zuesätzlich Läuf, Spur und Fotos, sichtbar uf Partnerserver.",
      "Ort, gnaui Startziit und Puls chasch einzeln abschalte; de Puls isch vo Aafang a us. Under 16 gaht nüüt use.",
      "En Widerruef würkt sofort: Signierti Löschmarke holed d Date uf allne Server zrugg.",
    ],
  },
  next: {
    h: "Wie’s wiitergaht",
    p: "I de nächschte Teil: wie d Server enand vertroued (Signature, Serverliste, Wurzelschlüssel), wie Date über Knoten wiitergä wärded, wo kei direkti Partner sind, und wie en Ersatzserver iispringt, wänn en Knoten usfallt.",
  },
  bild: {
    betreiber: "Betriiber {x}", weitere: "wiiteri Betriiber", app: "App {x}", rest: "REST-API", knoten: "Knoten {x}",
    direkt: "Web · Apps · Uhre", auswertung: "pumpfoil.org-Uswärtig",
    legende: ["Rohdate bliibed bim Betriiber — teilt wärded nur Ergebnis.", "Jede Knoten rächnet mit de gliiche Uswärtig.", "Updates vo de Uswärtig sind versioniert und wärded vorab uf fixi Stichtäg usgrollt."],
    cap: "Jede Betriiber betriibt sin eigete Knoten, und jede Knoten rächnet mit de gliiche pumpfoil.org-Uswärtig. Apps bindet sich per REST-API aa, de Knoten wärtet us und redt mit em Netz. Bi pumpfoil.org git’s kei App dezwüsche: Web, Apps und Uhre reded direkt mit em Knoten.",
  },
  alt: {
    dream: "Üse Traum: alli Plattforme, ei Bestelischte. Pumpfoile wird dezentral.",
    email: "Imne Satz: wie E-Mail, nur fürs Pumpfoile. Verschiedeni Aabieter, eis Netz.",
    anyApp: "Gmeinsami Bestelischte: mit jedere App fahre, zäme i d Wärtig. Fahrer vo verschiedene Plattforme ire Rangliste.",
    nothingChanges: "Nüüt änderet sich, solang du nöd Ja seisch. Dis Konto, dini Apps, dini Sessions bliibed, wo si sind.",
    oneTick: "Dini Wahl, Stufe 1: es Häkli, und du stahsch uf de Liste — de Zuestimmigsdialog mit Stufe 1 und Stufe 2.",
    gdpr: "Dini Date: DSGVO isch schwär, mir mached’s dir eifach. Nüüt wird ohni dis Ja teilt.",
  },
};
export default t;
