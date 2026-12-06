// Transparenz an jeder Zustimmung und jeder Betreiber-Einstellung (Jan 12.11.2026: „dokumentieren an allen
// relevanten stellen, insbesondere auch da wo nutzer irgendwas zustimmen oder betreiber irgendwas einstellen was das
// veraendert, da geht es um rechtsverstoesse und datenschutz wenn das nicht klar kommuniziert ist").
// ENTWURF — rechtlich pruefen lassen, bevor fremde Betreiber/echte Nutzer dazukommen .
// Jeder Text nennt: welche Daten, an wen (Instanz-Namen), wie lange, wie widerrufen, was der Widerruf bewirkt.
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { fedGet } from "./fed";
import { useCloseOnBack } from "../lib/useCloseOnBack";
import { useI18n } from "../i18n";
import { FtFett, useFt, type FtFunc } from "./i18n";

// Seit 06.12.2026 nur noch fuer Admin-Teile (bleiben Deutsch/Englisch, Entscheidung 21.11.2026): Fahrer-Texte laufen ueber das
// Federation-Woerterbuch (i18n/index.tsx, useFt) in allen App-Sprachen. Frueher (21.11.2026): Deutsch fuer de/gsw,
// sonst Englisch — wie die uebrigen Federation-Texte (fed.ts); die weiteren Sprachen kommen, wenn es oeffentlich wird.
// Die Textfassung (TEXT_FASSUNG) gilt fuer beide Sprachen gemeinsam: inhaltlich gleich, bei jeder Aenderung beide anpassen.
export function useFedDe(): boolean {
  const { lang } = useI18n();
  return lang.startsWith("de") || lang === "gsw";
}

// Textfassungen (AUFTRAG-4 R3): muessen zu server/app/federation/register.FASSUNGEN passen (Test). Wird ein Zustimmungstext
// geaendert (seit 06.12.2026 im Woerterbuch i18n/de.ts + en.ts: consent.*, event.b.*, event.teamBed*, fed.freundLive):
// hier UND dort hochzaehlen. Die Fassung gilt fuer den deutschen (massgeblichen) und englischen Text; Uebersetzungen in
// weitere Sprachen sind Lesehilfen und zaehlen nichts hoch (server/app/federation/texte.py, „RECHTLICHE FASSUNG").
export const TEXT_FASSUNG = {
  netzweit: "netzweit-16",
  stufe: "stufe-10",
  live: "live-1",
  event: "event-bausteine-3",
  team: "team-2",
  team_netz: "team-netz-2",
  puls: "puls-3",
  netz: "netz-8",
  details_netzweit: "details-netzweit-11",
  weiterleitung: "weiterleitung-1",
} as const;

/** Team im Netz (27.11.2026): steht im Beitritts-Dialog jedes Teams (immer, wie der Satz zu öffentlichen Bestenlisten) —
 *  wer beitritt, akzeptiert, dass die Teamleitung über die Verteilung im Netz entscheidet. {jetzt} = aktueller Stand.
 *  Text: consent.teamNetz (i18n/<sprache>.ts). */

/** Livegang (02.12.2026, Fassung netzweit-11): steht bei der Zustimmung, solange dieser Server noch mit keinem Server eines
 *  anderen Betreibers verbunden ist (GET /api/fed/global „verbunden" leer) — Transparenz-Pflicht: Empfänger werden genannt,
 *  sobald es welche gibt (Einstellungen › Federation › Netz bzw. „Wo liegen meine Daten"). Text: consent.netzweit.ohnePartner,
 *  wortgleich in server/app/federation/texte/<sprache>.json. */

/** Verteiler (20.11.2026): Gast koppelt hier Uhr/Konten, Aufnahmen gehen vollständig an die Heimat. Text: consent.weiterleitung. */

/** Stufe 2 netzweit (20.11.2026): Details an alle Server, die über Stufe-2-Verbindungen erreichbar sind.
 *  details-netzweit-10 (01.12.2026, Zielbild „drei Wahlen"): ein Satz je Aussage; Puls nach dem Haken „Puls" (nicht „nie");
 *  automatische Teilnahme an federationsweiten Events ohne Ausnahme für Zusatzbedingungen (fedweit: zusatz_text immer leer);
 *  Absage haftet; Gerät und Dauer genannt (stufe2.ERLAUBT_DETAILS).
 *  details-netzweit-11 (01.12.2026): keine „Ausrüstung" mehr (Jan: reist nicht mit — stufe2._medien schickt sie seitdem
 *  nicht; der Foil steht in Stufe 1); Abmelden bis Ende + Wartezeit (so sperrt fedweit._endgueltig); Puls nur ausdruecklich (Vorgabe aus).
 *  Text: consent.detailsNetzweit. */

/** AUFTRAG-5 E7: Netz-Privatsphaere je Feld (seit 01.12.2026 Vorgabe: zeigen, Wahl im Zustimmungsdialog). Je Feld: lokal / im Netz.
 *  netz-5 (01.12.2026, Review B2): die Felder gelten auch fuer Event-Daten — Startzeit aus: nur Sessions ganz im Zeitraum.
 *  netz-6 (01.12.2026, Review B3): Ort aus auch fuer Spot-Karten/Heatmaps (netzprivat.ort_ids) und Spur versetzt; Puls nie in Event-Daten.
 *  netz-7 (01.12.2026, Jan): Puls nicht vorausgewaehlt (Art. 9 DSGVO, ausdrueckliche Einwilligung) — netzprivat.VORGABE_FAHRER.
 *  netz-8 (03.12.2026, Jan): vierter Haken „Bild der Fahrt" (formbild.py), vorbelegt wie die Vorgabe des Knotens. */
export type NetzFeldText = { feld: "ort" | "uhrzeit" | "puls"; was: string; lokal: string; netzAus: string; netzAn?: string };
/** Texte consent.netz.<feld>.* — 01.12.2026: Puls als Feld wie die anderen (vorher ein Haken je Partner, PULS_TEXT); Jan: „puls
 *  gehoert mit in die checkliste". */
export function netzFelderText(ft: FtFunc): NetzFeldText[] {
  return [
    { feld: "ort", was: ft("consent.netz.ort.was"), lokal: ft("consent.netz.ort.lokal"), netzAus: ft("consent.netz.ort.netzAus") },
    { feld: "uhrzeit", was: ft("consent.netz.uhrzeit.was"), lokal: ft("consent.netz.uhrzeit.lokal"), netzAus: ft("consent.netz.uhrzeit.netzAus") },
    { feld: "puls", was: ft("consent.netz.puls.was"), lokal: ft("consent.netz.puls.lokal"), netzAus: ft("consent.netz.puls.netzAus"),
      netzAn: ft("consent.netz.puls.netzAn") },
  ];
}


// PULS_TEXT (Haken je Partner, puls-2) am 01.12.2026 entfernt: Puls ist ein Feld der Netz-Privatsphaere (NETZ_FELDER_TEXT).
// Die Fassung „puls" bleibt fuer die Register-Eintraege „widerrufen" alter Haken (register.freigaben_je_partner_umstellen).

/** Bilder vor Text (Jan 20.11.2026: „screenshots … auf denen man die sessions-details oder meta-daten sieht mit genau
 *  dem was bei einer session freigegeben wuerde … die ewigen textzeilen dann erst danach … oder in einem aufklappbaren
 *  'details' abschnitt"; „einmal lvl1 und einmal lvl2"). Aufnahmen: echte Partner-Ansicht /federation/session/<uuid>
 *  auf node2 mit Jans Illmensee-Session (27.06.2026, Jan: „nimm einfach eine session von mir am illmensee"). Neu aufnehmen,
 *  wenn sich die Partner-Session-Ansicht (SessionDetail im Fed-Modus) sichtbar aendert: scripts/federation/freigabe-bilder.mjs. */
// Stand der Bilder: bei jeder Neuaufnahme hochsetzen — der Server schickt kein Cache-Control, Browser zeigten sonst unter
// derselben Adresse das alte Bild weiter (Jan 21.11.2026: Stufe-2-Bild auf node4 noch mit YouTube-Link).
export const BILD_STAND = "2026-12-03a";   // 03.12.2026: Stufe 1 mit Uhr und Bild der Fahrtform (aus erfundenen Daten); vorher   // 02.12.2026: Stufe 1 mit Ausruestung, Stufe 2 mit Sprint-Schalter (Session 21673); vorher 2026-12-01a nutzen-s2 erfunden (B17)
export const FREIGABE_BILD = { 1: `/federation/freigabe-stufe1.webp?v=${BILD_STAND}`, 2: `/federation/freigabe-stufe2.webp?v=${BILD_STAND}` } as const;
// Bildtexte: transparenz.bild<n>.titel/.unter, Nutzen: transparenz.nutzen<n>.* (i18n/<sprache>.ts)

/** Vorschaubild, das groß in einem Popup aufgeht statt in einem neuen Tab (Jan 21.11.2026: „die bilder sollen auch nicht
 *  in einem tab oeffnen sondern einem popup"). Lange Bilder lassen sich im Popup scrollen; zu per Klick, Esc oder Zurück. */
export function GrossBild({ src, alt, className = "w-full rounded-lg" }: { src: string; alt: string; className?: string }) {
  const [offen, setOffen] = useState(false);
  const ft = useFt();
  useCloseOnBack(offen, () => setOffen(false));
  useEffect(() => {
    if (!offen) return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") setOffen(false); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [offen]);
  return (
    <>
      <button type="button" onClick={() => setOffen(true)} title={ft("transparenz.viewLarge")} className="block w-full cursor-zoom-in">
        <img src={src} alt={alt} loading="lazy" className={className} />
      </button>
      {offen && createPortal(
        <div className="fixed inset-0 z-[2100] overflow-y-auto bg-black/80 p-4" role="dialog" aria-modal="true" aria-label={alt}
             onClick={() => setOffen(false)}>
          <button type="button" onClick={() => setOffen(false)} aria-label={ft("transparenz.close")}
                  className="fixed right-3 top-3 z-10 rounded-full bg-slate-900/90 px-3 py-1 text-lg font-bold text-slate-100">×</button>
          <img src={src} alt={alt} className="mx-auto w-full max-w-xl cursor-zoom-out rounded-xl" />
        </div>, document.body)}
    </>
  );
}

/** „Was es dir bringt" (Jan 21.11.2026): Stufe 1 = Tagesplätze im Performance-Board gegen das ganze Netz. Echte Ansicht
 *  von pumpfoil.org mit Jans Konto (die Testknoten haben zum Teil simulierte Sessions); scripts/federation/nutzen-bilder.mjs.
 *  Stufe 2 (01.12.2026, Review B17): ERFUNDENES Bild ohne echte Fahrer (Namen ausgedacht, Initialen statt Profilfotos),
 *  aus erfundenen Daten gebaut — nie wieder echte Fahrer in Bildern, die in jedem Knoten-Bundle stecken. */
export const NUTZEN_BILD = { 1: `/federation/nutzen-s1.webp?v=${BILD_STAND}`, 2: `/federation/nutzen-s2.webp?v=${BILD_STAND}` } as const;
export function nutzenText(ft: FtFunc) {
  return { 1: { titel: ft("transparenz.nutzen1.titel"), unter: ft("transparenz.nutzen1.unter") },
    2: { titel: ft("transparenz.nutzen2.titel"), unter: ft("transparenz.nutzen2.unter") } } as const;
}

/** Auswahl ueber den beiden Spalten (Jan 21.11.2026): „( ) nur basisdaten je session (Performance Board) | (*) incl.
 *  Session-Track und Laeufen (keine Pulsdaten!)". Seit 01.12.2026 ist Puls ein eigener Haken der Netz-Privatsphaere
 *  (Jan: „einfach federation weit oder eben nicht") — deshalb hier ohne Klammer. */
// 01.12.2026 (Jan): Stufe 2 schliesst die federationsweiten Events ein (automatisch), Stufe 1 tritt ihnen je Event selbst bei.
// „federationsweit" statt „global": Events nur eines Servers gehen seit Review B1 nicht ins Netz.
// Texte: consent.wahl1 / consent.wahl2 (wortgleich auf dem Server)

export function FreigabeBilder({ stufen = [1, 2], hervor, wahl, onWahl, gesperrt, genau, zwischen }: { stufen?: (1 | 2)[]; hervor?: 1 | 2;
  wahl?: 1 | 2; onWahl?: (n: 1 | 2) => void; gesperrt?: boolean; genau?: Partial<Record<1 | 2, React.ReactNode>>;
  zwischen?: React.ReactNode }) {
  const ft = useFt();
  const BILD = { 1: { titel: ft("transparenz.bild1.titel"), unter: ft("transparenz.bild1.unter") },
    2: { titel: ft("transparenz.bild2.titel"), unter: ft("transparenz.bild2.unter") } };
  const NUTZEN = nutzenText(ft), WAHL = { 1: ft("consent.wahl1"), 2: ft("consent.wahl2") };
  // ein Knopf klappt beide Spalten zugleich auf (Jan 21.11.2026: „nur noch einen show more button fuer beide spalten")
  const [offen, setOffen] = useState(false);
  const bilder = (n: 1 | 2) => (
    <>
      <figcaption className="mb-1.5 text-sm font-semibold">{BILD[n].titel}</figcaption>
      <GrossBild src={FREIGABE_BILD[n]} alt={BILD[n].titel} />
      <p className="mt-1.5 text-xs text-slate-400">{BILD[n].unter}</p>
      {/* „Was es bringt" je Stufe (Jan 21.11.2026; Stufe 2: „das aequivalent … fehlt noch … event-banner vom
          advents-special und flying sprint event"). */}
      <div className="mt-3 border-t border-slate-700 pt-2">
        <p className="mb-1.5 text-sm font-semibold">{NUTZEN[n].titel}</p>
        <GrossBild src={NUTZEN_BILD[n]} alt={NUTZEN[n].titel} />
        <p className="mt-1.5 text-xs text-slate-400">{NUTZEN[n].unter}</p>
      </div>
      {/* Genaue Angaben (welche Daten, an wen, wie lange, Widerruf) je Stufe hier statt in eigenen Abschnitten darunter
          (Jan 21.11.2026: „der zweite abschnitt unten drunter? ist der noetig?") */}
      {genau?.[n] && <div className="mt-3 border-t border-slate-700 pt-2 text-sm">{genau[n]}</div>}
    </>
  );
  // In der Auswahl (Dialog/Einstellungen) Bilder zugeklappt, damit „Fertig" ohne Scrollen sichtbar ist; Gewaehltes mit
  // Markenrahmen (Jan 21.11.2026: „brand-farbe als rahmen um das ausgewaehlte und auch die screenshots aufklappbar").
  return (
    <div className={`grid gap-3 ${stufen.length > 1 ? "sm:grid-cols-2" : ""}`}>
      {stufen.map((n) => {
        // gesperrt: ohne Haken trotzdem ansehbar, Auswahl erst mit Haken (Jan 21.11.2026: „details-anzeigen soll auch
        // ohne haken moeglich sein natuerlich")
        const aktiv = !gesperrt && (wahl ?? hervor) === n;
        return (
          <figure key={n} className={`rounded-xl p-2 ${onWahl
            ? (aktiv ? "border-2 border-brand-500 ring-2 ring-brand-500/30" : "border-2 border-slate-700")
            : (aktiv ? "border border-brand-500" : "border border-slate-700")}`}>
            {onWahl ? (
              <>
                <label className={`flex items-start gap-2 rounded-lg p-2 font-semibold ${gesperrt ? "cursor-default opacity-60" : "cursor-pointer"} ${aktiv
                  ? "bg-brand-500/15 ring-1 ring-brand-500" : "bg-slate-800/60"}`}>
                  <input type="radio" name="netzweit-umfang" className="mt-1 accent-brand-500" checked={!gesperrt && wahl === n}
                    disabled={gesperrt} onChange={() => onWahl(n)} />
                  <span>{WAHL[n]}</span>
                </label>
                {offen && <div className="mt-2">{bilder(n)}</div>}
              </>
            ) : bilder(n)}
          </figure>
        );
      })}
      {/* zwischen Auswahl und „Beispiele" (Jan 01.12.2026: die Felder Ort/Uhrzeit/Puls „passt besser zwischen buttons und
          show examples and details") */}
      {zwischen && <div className={stufen.length > 1 ? "sm:col-span-2" : ""}>{zwischen}</div>}
      {onWahl && (
        <button type="button" onClick={() => setOffen(!offen)}
          className={`${stufen.length > 1 ? "sm:col-span-2" : ""} rounded-lg border border-slate-700 py-1.5 text-sm font-semibold text-brand-600 dark:text-brand-300`}>
          {offen ? (ft("transparenz.showLess")) : (ft("transparenz.showExamplesAndDetails"))}
        </button>
      )}
    </div>
  );
}

/** Der lange Text erst nach den Bildern, aufklappbar. */
export function TextDetails({ children, titel }: { children: React.ReactNode; titel?: string }) {
  const ft = useFt();
  titel = titel ?? (ft("transparenz.inDetailWhichDataTo"));
  return (
    <details className="mt-2 rounded-lg border border-slate-700 p-2 text-sm">
      <summary className="cursor-pointer font-semibold">{titel}</summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}

/** Zustimmung mit Bild statt window.confirm (dort gehen keine Bilder). */
export function ZustimmDialog({ titel, stufe, text, onJa, onNein }: { titel: string; stufe: 1 | 2; text: string; onJa: () => void; onNein: () => void }) {
  // Portal: die Card hat backdrop-blur — das macht sie zum Bezugsrahmen fuer fixed, der Dialog saesse sonst in der Karte
  const ft = useFt();
  return createPortal(
    <div className="fixed inset-0 z-[2000] flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" onClick={onNein}>
      <div className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-5 text-slate-100 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <h2 className="mb-3 text-lg font-bold">{titel}</h2>
        <FreigabeBilder stufen={[stufe]} hervor={stufe} />
        <TextDetails><p className="text-slate-300">{text}</p></TextDetails>
        <div className="mt-4 flex gap-2">
          <button onClick={onNein} className="flex-1 rounded-xl border border-slate-600 py-2 font-semibold">{ft("transparenz.cancel")}</button>
          <button onClick={onJa} className="flex-1 rounded-xl bg-brand-500 py-2 font-semibold text-slate-950">{ft("transparenz.share")}</button>
        </div>
      </div>
    </div>
,
    document.body,
  );
}

export type Empfaenger = { instanz: string; direkt: string[]; zwillinge: string[]; netz: string[] };

export function useEmpfaenger(): Empfaenger | null {
  const [e, setE] = useState<Empfaenger | null>(null);
  useEffect(() => { fedGet<Empfaenger>("/api/fed/empfaenger").then(setE).catch(() => {}); }, []);
  return e;
}

// Keine Serverlisten im Einwilligungstext: die aendern sich jederzeit (Jan 21.11.2026: „die liste muss weg")

/** Relay-Stufe 2: was „netzweit in den Bestenlisten stehen" bedeutet (= Stufe 1).
 *  netzweit-16 (03.12.2026): Uhr/verknuepfte Plattform ausdruecklich, Wahl Stufe 1 nennt Ausruestung, Uhr, Bild der Fahrt
 *  netzweit-15 (03.12.2026): Bild der Fahrtform (nur Linie, ohne Karte/Koordinaten/Zeiten; Ebenen Sprint/Carves) in Stufe 1
 *  netzweit-14 (03.12.2026): Aufnahmegeraet und bei Plattform-Aufnahmen deren Name + Zeichnung der Fahrt in Stufe 1
 *  netzweit-13 (02.12.2026): Likes/Kommentare/Meldungen netzweit gesynct — Kommentare an alle Server, ohne Ja nur anonyme
 *  Likes (Zahl) und Meldungen (Pseudonym).
 *  netzweit-8 (01.12.2026, Zielbild „drei Wahlen"): nur Ort/Startzeit/Puls waehlbar, Foil und Bildunterschrift immer;
 *  keine Stufe je Server mehr; Interaktion ueber Servergrenzen nur mit Ja; Events nur dieses Servers bleiben hier. */
export function NetzweitText({ e }: { e: Empfaenger | null }) {
  const ft = useFt();
  // Absaetze consent.netzweit.genau1–5 (wortgleich auf dem Server, dort ohne **); {instanzDativ}: Rueckfall im Dativ
  const v = { instanz: e?.instanz ?? ft("transparenz.dieserServer"), instanzDativ: e?.instanz ?? ft("transparenz.diesemServer") };
  return (
    <div className="space-y-1.5 text-sm text-slate-300">
      {([ft("consent.netzweit.genau1", v), ft("consent.netzweit.genau2", v), ft("consent.netzweit.genau3", v),
        ft("consent.netzweit.genau4", v), ft("consent.netzweit.genau5", v)]).map((p, i) => <p key={i}><FtFett text={p} /></p>)}
    </div>
  );
}


// STUFE_ERKLAERUNG (Stufe 2–4 je Partner, stufe-8) am 01.12.2026 entfernt: je Partner gibt es keine Fahrer-Wahl mehr —
// Stufe 2 gilt nur netzweit (DETAILS_NETZWEIT_TEXT), Stufe 3/4 sind Auftragsverarbeitung zwischen Betreibern. Die Fassung
// „stufe" (stufe-9) bleibt fuer die Register-Eintraege „widerrufen" alter Freigaben je Partner.

/** Betreiber: was „Stufe max." für die Nutzer bedeutet + AVV-Hinweis (Jan 12.11.2026: Stufe 1+2 ohne AVV, ab 3 AVV nötig).
 *  01.12.2026: Fahrer waehlen nicht je Partner — Stufe 2 der Fahrer gilt netzweit, Stufe 3/4 ist keine Fahrer-Wahl
 *  (stufe2.ziele: Partner mit wirksamer Stufe >= 2 bekommen die Details aller Fahrer mit Stufe 2). */
export function StufeMaxText({ n, instanz }: { n: number; instanz: string }) {
  const de = useFedDe();
  const ft = useFt();
  return (
    <span className="block text-xs text-slate-400">
      {de
        ? (n <= 1 ? `Nur Grundaustausch: ${instanz} bekommt Namen und Kennzahlen der Fahrer, die der Federation zugestimmt haben, keine Details.`
          : `Nimmt ${instanz} Stufe 2 an, bekommt es zusätzlich die Details aller Fahrer, die Stufe 2 gewählt haben (die Wahl gilt netzweit, nicht je Server).${n >= 3 ? " Stufe 3/4 ist keine Wahl der Fahrer." : ""} `)
        : (n <= 1 ? `Basic exchange only: ${instanz} gets names and figures of the riders who agreed to the federation, no details.`
          : `If ${instanz} accepts level 2, it also gets the details of all riders who chose level 2 (the choice is network-wide, not per server).${n >= 3 ? " Levels 3/4 are not a rider choice." : ""} `)}
      {n >= 3 && <span className="ml-1 rounded bg-amber-500/20 px-1.5 py-0.5 font-semibold text-amber-700 dark:text-amber-300"
        title={ft("transparenzAdmin.fromLevel3OnThe")}>
        {ft("transparenzAdmin.dpaRequired")}</span>}
    </span>
  );
}

export const ADMIN_BESTAETIGUNG = {
  stufeHoch: (instanz: string, n: number) => `Stufe max. für ${instanz} auf ${n}?\n\nNimmt ${instanz} Stufe 2 an, bekommt es die Session-Details (Läufe, Spur, Fotos) aller Fahrer dieser Instanz, die Stufe 2 gewählt haben; die Wahl der Fahrer gilt netzweit, nicht je Server.${n >= 3 ? ` ${n === 3 ? "Verschlüsselte Backups sind" : "Ein unverschlüsselter Spiegel ist"} Auftragsverarbeitung zwischen den Betreibern, keine Wahl der Fahrer.\n\nAb Stufe 3 ist bei fremden Betreibern ein Auftragsverarbeitungsvertrag (AVV) nötig — erst abschließen, dann erhöhen.` : ""}`,
  stufeRunter: (instanz: string, n: number) => `Stufe max. für ${instanz} auf ${n} senken?\n\nWas hier von ${instanz} über Stufe ${n} liegt, wird im nächsten Abgleich gelöscht: ${n < 2 ? "Session-Details, " : ""}${n < 3 ? "verschlüsselte Backups, " : ""}Spiegel (außer Stufe 5). Die Daten bleiben auf ${instanz} selbst erhalten.`,
  interaktionenAn: (instanz: string) => `Likes, Kommentare und Meldungen zwischen den Nutzern dieser Instanz und ${instanz} erlauben?\n\nNur Fahrer, die der Federation zugestimmt haben (nie unter 16). Kommentare deiner Nutzer an Sessions von ${instanz} liegen dann dort (Name, Bild, Text) und werden dort moderiert.`,
  zwillingJa: (instanz: string, original: string, wirkung: string) => `${instanz} als Zwilling von ${original} bestätigen?\n\nAb dann gelten für ${instanz} dieselbe Stufe und dieselben Schalter wie für ${original}, und die Freigaben deiner Nutzer für ${original} gehen auch an ${instanz} (${wirkung}). Nur bestätigen, wenn beide Server demselben Betreiber gehören.`,
  relayZahlenAus: "Zahlen-Relay ausschalten?\n\nDiese Instanz gibt dann nur noch ihre eigenen Summen weiter; Partner hinter ihr sehen andere Netz-Zahlen.",
  sportarten: "Sportarten im Austausch ändern?\n\nEngere Auswahl beim Geben: Sessions anderer Sportarten werden im ganzen Netz zurückgerufen. Engere Auswahl beim Annehmen: fremde Sessions anderer Sportarten werden hier gelöscht. Weitere Auswahl beim Annehmen: der Abgleich mit allen Partnern beginnt neu.",
  relayDatenAn: "Daten-Relay einschalten?\n\nDiese Instanz reicht dann Namen und Session-Kennzahlen von Fahrern ANDERER Instanzen weiter — nur von Fahrern, die bei ihrer Heimat ausdrücklich zugestimmt haben, jeweils signiert von der Heimat.",
};

export const ADMIN_BESTAETIGUNG_EN: typeof ADMIN_BESTAETIGUNG = {
  stufeHoch: (instanz: string, n: number) => `Set max. level for ${instanz} to ${n}?\n\nIf ${instanz} accepts level 2, it gets the session details (runs, track, photos) of all riders of this instance who chose level 2; the riders' choice is network-wide, not per server.${n >= 3 ? ` ${n === 3 ? "Encrypted backups are" : "An unencrypted mirror is"} data processing between the operators, not a rider choice.\n\nFrom level 3 on, a data processing agreement (DPA) is required with operators other than yourself — sign it first, then raise the level.` : ""}`,
  stufeRunter: (instanz: string, n: number) => `Lower max. level for ${instanz} to ${n}?\n\nWhatever ${instanz} holds from here above level ${n} will be deleted at the next sync: ${n < 2 ? "session details, " : ""}${n < 3 ? "encrypted backups, " : ""}mirror (except level 5). The data stays on ${instanz} itself.`,
  interaktionenAn: (instanz: string) => `Allow likes, comments and reports between the users of this instance and ${instanz}?\n\nOnly riders who agreed to the federation (never under 16). Comments by your users on sessions of ${instanz} are then stored there (name, picture, text) and moderated there.`,
  zwillingJa: (instanz: string, original: string, wirkung: string) => `Confirm ${instanz} as twin of ${original}?\n\nFrom then on the same level and the same switches apply to ${instanz} as to ${original}, and your users' shares for ${original} also go to ${instanz} (${wirkung}). Only confirm if both servers belong to the same operator.`,
  relayZahlenAus: "Turn off figures relay?\n\nThis instance then only passes on its own totals; partners behind it see different network figures.",
  sportarten: "Change sports in the exchange?\n\nNarrower selection when giving: sessions of other sports are recalled across the whole network. Narrower selection when accepting: other servers' sessions of other sports are deleted here. Wider selection when accepting: the sync with all partners starts over.",
  relayDatenAn: "Turn on data relay?\n\nThis instance then passes on names and session figures of riders from OTHER instances — only of riders who explicitly consented at their home server, each signed by their home server.",
};

/** Betreiber-Bestätigungen in der Kontosprache (de/gsw: Deutsch, sonst Englisch). */
export function useAdminBestaetigung(): typeof ADMIN_BESTAETIGUNG {
  return useFedDe() ? ADMIN_BESTAETIGUNG : ADMIN_BESTAETIGUNG_EN;
}

/** Fahrer-Texte in der Kontosprache (Federation-Woerterbuch, alle App-Sprachen). */
export function useFedTexte() {
  const ft = useFt();
  return { ft, DETAILS_NETZWEIT_TEXT: ft("consent.detailsNetzweit"), WEITERLEITUNG_TEXT: ft("consent.weiterleitung"),
    NETZ_FELDER_TEXT: netzFelderText(ft) };
}
