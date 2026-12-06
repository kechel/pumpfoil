// Federation: Reiter „Vorschau" unter Admin › Federation › Partner (Jan 20.11.2026: „bau mal die screenshots was
// genau geteilt wird je lvl, was fuer normale sessions und was fuer events und zeige diese auch an in einem neuen tab" —
// „'Vorschau' oder so?" — „die screenshots sollen alles zeigen was moeglich ist mit vollem consent in den privacy
// nutzereinstellungen"). Bilder: echte Partner-Ansichten auf node2 mit einer echten Session, erzeugt mit
// scripts/federation/vorschau-bilder.mjs (Anleitung dort). Inhalte gemeinsam mit FedStufen.tsx (KAESTEN) pflegen.
// Stufe-2-Nutzen (NUTZEN_BILD[2]) ist seit 01.12.2026 aus erfundenen Daten gebaut.
import { Card } from "../components/ui";
import { useFt } from "./i18n";
import { BILD_STAND, GrossBild, NUTZEN_BILD, nutzenText, useFedDe } from "./transparenz";

const BILD = (n: string) => `/federation/vorschau-${n}.webp?v=${BILD_STAND}`;

// Texte Deutsch/Englisch (21.11.2026), Umschaltung wie transparenz.useFedDe; inhaltlich 1:1, bei jeder Aenderung beide pflegen.
// Stand 01.12.2026 (gegen den Code nach Fix-Runde A/E geprueft): drei Wahlen der
// Fahrer (nicht teilnehmen / Stufe 1 / Stufe 2), Felder nur Ort/Startzeit/Puls, Stufe 3/4 keine Fahrer-Wahl, Stufe 5 =
// Hot Swap, Events auch auf Stufe-1-Knoten sichtbar, Event-Daten nach Netz-Privatsphaere, Bild der alten Event-Liste weg.
const T = {
  de: {
    nie: "Nie:",
    titel: "Was ein Partner von einer Session sieht — je Stufe und bei Events",
    herkunft: "Von welchem Server ein Fahrer oder ein Event kommt („@knoten“), sehen nur Admins; die Bilder zeigen die Ansicht eines normalen Nutzers.",
    echt1: "Echte Seiten eines Partner-Servers, gefüllt mit den Daten einer echten Session (Illmensee, 14.11.2026; Profilbild, Fotos, Video-Links und Kommentare im Bild weggelassen), bei ",
    consent: "vollem Consent",
    echt2: ": Stufe 2 und alle drei Felder „Im Netz zeigen“ an (Ort und Spot, genaue Startzeit, Puls) — das ist auch die Vorgabe. Bildunterschrift und Ausrüstung (Foil, Stab, Mast, Brett) gehen immer mit. Schaltet der Fahrer oder sein Server ein Feld aus, fehlt es: ohne Ort kein Ort und kein Spot (die Spur der Stufe 2 liegt dann versetzt), ohne Startzeit nur die volle Stunde, ohne Puls kein Puls. Mit „Uhrzeit verbergen“ steht 12:00 Uhr da.",
    normal: "Normale Sessions",
    s1: { marke: "Stufe 1", titel: "Grundaustausch", wer: "Nur mit „Ja, ich nehme an den weltweiten Ranglisten teil“ (Vorgabe aus), Stufe 1 oder 2 — dann bei allen Servern im Netz. Unter 16 nie.",
      punkte: ["Anzeigename, Land, Profilbild, Supporter-Abzeichen",
        "Datum und Startzeit (minutengenau, ohne Feld „genaue Startzeit“ nur die volle Stunde), Sportart, Ort und Spot (nur mit Feld „Ort und Spot“), Bildunterschrift und Ausrüstung (Foil mit Marke, Modell, Größe, Fläche; Stabilisator, Mastlänge, Brett) immer, ob das Handy am Brett war",
        "Kennzahlen: Läufe, Strecke und Zeit auf dem Foil, Gesamtstrecke, längster Lauf, Höchstwerte, Pumps, längstes Gleiten, Sprints (100/200/300 m, schnellste Minute); dazu, womit die Session ausgewertet wurde",
        "Zahl der Likes und Kommentare; auf der Session-Seite die Kommentare selbst (live von der Heimat, nicht gespeichert)",
        "Liken, kommentieren und bewerten können nur Fahrer, die selbst zugestimmt haben (nie unter 16), und nur, wenn „Interaktionen“ für den Partner an ist",
        "Beim Partner: in Bestenlisten, im Feed, auf der Spot-Karte und so auf der Session-Seite; in der Tagesplatzierung (Performance) nur als Teil des Feldes, ohne Namen",
        "Spot-Karte und Heatmap: nur Zahlen je Spot bzw. Kartenzelle, keine Spur, kein Fahrer — und nur von Fahrern mit Feld „Ort und Spot“",
        "Was der Fahrer selbst hinzufügt: Spot-Beschreibungen (Name, Bild, Text) und Mitgliedschaften in Teams, die die Teamleitung im Netz zeigt (Anzeigename)"],
      nie: "Spur, einzelne Läufe, Fotos, Videos, Puls, Rohdaten, E-Mail, Chats.",
      bild: "Session-Seite beim Partner (Stufe 1)" },
    s2: { marke: "Stufe 2", titel: "Details", wer: "Nur netzweit: im Zustimmungsdialog „Stufe 2“ (vorausgewählt, sobald der Haken gesetzt ist). Dann an alle Server mit Stufe-2-Verbindung, auch weitergereicht — nie an reine Stufe-1-Knoten. Eine Wahl je Partner gibt es nicht.",
      punkte: ["Alles aus Stufe 1, dazu:",
        "Spur auf der Karte, nach Tempo gefärbt (umschaltbar auf Pump-Takt und — wenn „Puls“ an ist — Puls), mit den Stellen der erkannten Pumps und den Sprint-Fenstern jedes Laufs (gezeigt: bester 100-m-Sprint) — bei verborgenem Ort oder ohne Feld „Ort und Spot“ weit versetzt",
        "Jeder Lauf einzeln: Start, Dauer, Strecke, Tempo, Pumps",
        "Uhr bzw. Gerät und Gesamtdauer der Aufnahme",
        "Puls je Spurpunkt (Gesundheitsdatum), wenn der Server „Puls“ im Netz erlaubt und der Fahrer ihn ausdrücklich anhakt (Vorgabe aus) — dann bei jedem Server, der die Details bekommt; ein Server mit Puls aus nimmt auch keinen an",
        "Fotos (verkleinert, ohne Metadaten) und Video-Links — die Ausrüstung steht schon in Stufe 1",
        "Automatische Teilnahme an allen federationsweiten Events ab ihrem Start (siehe unten)"],
      nie: "Rohdaten (Beschleunigung, volles GPS), Fotos in Originalgröße, Zugangsdaten.",
      bild: "Session-Seite beim Partner (Stufe 2) — Fotos und Video-Links kommen auch mit, im Bild weggelassen",
      bildPuls: "Karte nach Puls gefärbt (wenn „Puls“ im Netz an ist, Vorgabe)" },
    s3: { marke: "Stufe 3", titel: "Verschlüsseltes Backup", wer: "Keine Fahrer-Wahl (seit 01.12.2026): Auftragsverarbeitung zwischen Betreibern mit AVV. Die Backup-Seite für Fahrer ist stillgelegt.",
      punkte: ["Gedacht: beim Partner eine verschlüsselte Kopie aller Sessions (mit Rohdaten und Fotos), des Profils und des Kontos, lesbar nur mit der Passphrase des Fahrers",
        "Heute legen Fahrer keine Schlüssel mehr an; ein Partner mit Stufe 3 bekommt deshalb nur, was Stufe 2 bringt (Stufe 3 schließt Stufe 2 ein)"] },
    s4: { marke: "Stufe 4", titel: "Spiegel", wer: "Keine Fahrer-Wahl (seit 01.12.2026): Auftragsverarbeitung zwischen Betreibern mit AVV.",
      punkte: ["Gedacht: alles unverschlüsselt (Rohdaten, Fotos in voller Größe, Profil, E-Mail, Passwort-Hash)",
        "Heute wählen Fahrer das nicht mehr; ein Partner mit Stufe 4 bekommt nur, was Stufe 2 bringt. Einen vollständigen Spiegel gibt es nur als Stufe 5 (gleicher Betreiber)"] },
    s5: { marke: "Stufe 5", titel: "Hot Swap", wer: "Vom Betreiber festgelegt: Ersatzserver desselben Betreibers (gleicher Verantwortlicher, keine Fahrer-Wahl).",
      punkte: ["Laufende Kopie der ganzen Datenbank und aller Dateien dieses Servers — alle Konten, auch ohne Zustimmung zur Federation —, damit der Dienst bei einem Ausfall weiterläuft",
        "Der Ersatz nutzt die Kopie nicht; erst bei einer Übernahme wird er zum Original"] },
    events: "Federationsweite Events",
    eventsText: "Federationsweite Events laufen im ganzen Netz. Reine Stufe-1-Knoten zeigen sie und ihre Bestenlisten, ihre Fahrer können aber nicht mitmachen (Mitmachen nur über Stufe-2-Verbindungen). Wer Stufe 2 gewählt hat, macht ab dem Start automatisch mit; mit Stufe 1 tritt man je Event mit eigenem Klick bei. Abmelden geht je Event bis zu seinem Ende plus Wartezeit und bleibt bestehen. Die Daten, die die Wertung braucht, gehen verschlüsselt an den Gastgeber — nach der Netz-Privatsphäre des Fahrers und des Knotens (ohne Ort kein Spot, Karte versetzt; ohne genaue Startzeit nur die volle Stunde), nie der Puls. Knoten dazwischen reichen sie nur weiter und können sie nicht lesen. Events nur eines Servers gehen nicht ins Netz; jeder Betreiber kann einzelne Events anderer Knoten ausblenden.",
    gast: { marke: "Gastgeber", titel: "Beim Veranstalter des Events", wer: "Nur er öffnet die Event-Daten und nutzt sie nur für dieses Event.",
      punkte: ["Name, Land, Profilbild und Wertungsklasse; Teams nur, wenn ihre Leitung die Team-Bedingungen angenommen hat",
        "Je Session im Zeitraum und in den Sportarten des Events: Kennzahlen, Start- und Endzeit (ohne „genaue Startzeit“ nur die volle Stunde, dann nur Sessions ganz im Zeitraum), Spot mit Lage (nicht ohne „Ort und Spot“ — Spot-Events zählen dann nicht), Foil, ob am Brett, Aufnahmerate und Erkennungsart",
        "Jeder Lauf einzeln mit Zeiten, Strecke, Tempo, Pumps, Gleiten und Sprints — für die Wertung je Lauf",
        "Karte wie bei Stufe 2 (ohne „Ort und Spot“ oder bei verborgenem Ort versetzt); aus der Bestenliste führt der Link direkt auf den gewerteten Lauf und das Sprint-Fenster",
        "Abmelden (bis Ende plus Wartezeit) löscht die Daten dort; das endgültige Ergebnis bleibt öffentlich, auch nach einer Kontolöschung"],
      nie: "Puls, Rohdaten, echte Spur ohne Ort (Feld aus oder verborgen).",
      bild: "Gewertete Session beim Gastgeber (Lauf 3, 100-m-Sprint)" },
    netz: { marke: "Netz", titel: "Auf allen Knoten im Netz (auch reinen Stufe-1-Knoten)", wer: "Sie zeigen das Ergebnis des Gastgebers, Zeile für Zeile mit der Signatur der Heimat prüfbar.",
      punkte: ["Platzierung, Name, Profilbild, Land, Team, Wert, Datum, Wertungsklasse; Link zur gewerteten Session",
        "Keine Event-Daten (die gehen nur an den Gastgeber)",
        "So eine Bestenliste zeigt das Beispielbild bei Stufe 2 („Was es dir bringt“, erfundene Namen)"] },
  },
  en: {
    nie: "Never:",
    titel: "What a partner sees of a session — per level and for events",
    herkunft: "Which server a rider or an event comes from (“@node”) is visible only to admins; the pictures show the view of a normal user.",
    echt1: "Real pages of a partner server, filled with the data of a real session (Illmensee, 14 Nov 2026; profile picture, photos, video links and comments left out of the picture), with ",
    consent: "full consent",
    echt2: ": level 2 and all three “show across the network” fields on (location and spot, exact start time, heart rate) — this is also the default. Caption and equipment (foil, stabilizer, mast, board) always go along. If the rider or their server switches a field off, it is missing: without location no location and no spot (the level-2 track is then shifted), without start time only the full hour, without heart rate no heart rate. With “hide time” it shows 12:00.",
    normal: "Normal sessions",
    s1: { marke: "Level 1", titel: "Basic exchange", wer: "Only with “Yes, I take part in the worldwide rankings” (default off), level 1 or 2 — then on all servers in the network. Never under 16.",
      punkte: ["Display name, country, profile picture, supporter badge",
        "Date and start time (to the minute, without the field “exact start time” only the full hour), sport, location and spot (only with the field “location and spot”), caption and equipment (foil with brand, model, size, area; stabilizer, mast length, board) always, whether the phone was on the board",
        "Key figures: runs, distance and time on the foil, total distance, longest run, top values, pumps, longest glide, sprints (100/200/300 m, fastest minute); plus which analysis computed the session",
        "Number of likes and comments; on the session page the comments themselves (live from the home server, not stored)",
        "Only riders who agreed themselves (never under 16) can like, comment and rate, and only if “interactions” is on for the partner",
        "At the partner: in leaderboards, in the feed, on the spot map and thus on the session page; in the daily ranking (Performance) only as part of the field, without names",
        "Spot map and heatmap: only counts per spot or map cell, no track, no rider — and only from riders with the field “location and spot”",
        "What the rider adds themselves: spot descriptions (name, picture, text) and memberships in teams the team leaders show in the network (display name)"],
      nie: "Track, individual runs, photos, videos, heart rate, raw data, e-mail, chats.",
      bild: "Session page at the partner (level 1)" },
    s2: { marke: "Level 2", titel: "Details", wer: "Network-wide only: “level 2” in the consent dialog (preselected once the checkbox is ticked). Then to all servers with a level-2 connection, also passed on — never to pure level-1 nodes. There is no choice per partner.",
      punkte: ["Everything from level 1, plus:",
        "Track on the map, coloured by speed (switchable to pump rate and — if “heart rate” is on — heart rate), with the positions of the detected pumps and the sprint windows of each run (shown: best 100 m sprint) — shifted far away if the location is hidden or the field “location and spot” is off",
        "Each run individually: start, duration, distance, speed, pumps",
        "Watch or device and total duration of the recording",
        "Heart rate per track point (health data), if the server allows “heart rate” across the network and the rider ticks it explicitly (default off) — then on every server that receives the details; a server with heart rate off doesn’t accept any either",
        "Photos (downsized, without metadata) and video links — the equipment is already in level 1",
        "Automatic participation in all federation-wide events from their start (see below)"],
      nie: "Raw data (acceleration, full GPS), full-size photos, credentials.",
      bild: "Session page at the partner (level 2) — photos and video links come along too, omitted in the picture",
      bildPuls: "Map coloured by heart rate (if “heart rate” is on across the network, the default)" },
    s3: { marke: "Level 3", titel: "Encrypted backup", wer: "Not a rider choice (since 1 Dec 2026): data processing between operators with a DPA. The riders’ backup page is shut down.",
      punkte: ["Intended: an encrypted copy of all sessions (with raw data and photos), the profile and the account at the partner, readable only with the rider’s passphrase",
        "Riders no longer create keys today; a partner with level 3 therefore only gets what level 2 brings (level 3 includes level 2)"] },
    s4: { marke: "Level 4", titel: "Mirror", wer: "Not a rider choice (since 1 Dec 2026): data processing between operators with a DPA.",
      punkte: ["Intended: everything unencrypted (raw data, full-size photos, profile, e-mail, password hash)",
        "Riders no longer choose this today; a partner with level 4 only gets what level 2 brings. A complete mirror only exists as level 5 (same operator)"] },
    s5: { marke: "Level 5", titel: "Hot swap", wer: "Set by the operator: backup server of the same operator (same controller, not a rider choice).",
      punkte: ["Running copy of this server’s whole database and all files — all accounts, also without consent to the federation — so the service keeps running in case of an outage",
        "The backup server does not use the copy; only on a takeover does it become the original"] },
    events: "Federation-wide events",
    eventsText: "Federation-wide events run across the whole network. Pure level-1 nodes show them and their leaderboards, but their riders cannot join (joining only over level-2 connections). Riders with level 2 take part automatically from the start; with level 1 you join each event with your own click. You can leave each event until its end plus the grace period, and leaving stays in force. The data the scoring needs goes encrypted to the host — following the network privacy of the rider and the node (no location: no spot, map shifted; no exact start time: full hour only), never the heart rate. Nodes in between only pass it on and cannot read it. Events of a single server don’t go into the network; every operator can hide individual events of other nodes.",
    gast: { marke: "Host", titel: "At the event's organiser", wer: "Only the organiser opens the event data and uses it only for this event.",
      punkte: ["Name, country, profile picture and class; teams only if their leaders accepted the team terms",
        "Per session within the event's period and sports: key figures, start and end time (without “exact start time” only the full hour, then only sessions entirely within the period), spot with location (not without “location and spot” — spot events then don’t count), foil, whether on the board, recording rate and detection type",
        "Each run individually with times, distance, speed, pumps, glides and sprints — for scoring per run",
        "Map as in level 2 (shifted without “location and spot” or if the location is hidden); from the leaderboard the link leads directly to the scored run and the sprint window",
        "Leaving (until the end plus the grace period) deletes the data there; the final result stays public, even after an account deletion"],
      nie: "Heart rate, raw data, real track without location (field off or hidden).",
      bild: "Scored session at the host (run 3, 100 m sprint)" },
    netz: { marke: "Network", titel: "On all nodes in the network (also pure level-1 nodes)", wer: "They show the host's result, verifiable row by row with the home's signature.",
      punkte: ["Rank, name, profile picture, country, team, value, date, class; link to the scored session",
        "No event data (that goes only to the host)",
        "Such a leaderboard is shown in the example picture at level 2 (“What you get”, made-up names)"] },
  },
};

function Bild({ name, titel, src, unter }: { name?: string; titel: string; src?: string; unter?: string }) {
  return (
    <figure className="rounded-xl border border-slate-700 p-2">
      <figcaption className="mb-1.5 text-sm font-semibold">{titel}</figcaption>
      <GrossBild src={src ?? BILD(name ?? "")} alt={titel} />
      {unter && <p className="mt-1.5 text-xs text-slate-400">{unter}</p>}
    </figure>
  );
}

/** „Was es bringt" je Stufe (Jan 21.11.2026) — hervorgehoben, damit es nicht wie eine weitere Datenansicht aussieht. */
function Nutzen({ n }: { n: 1 | 2 }) {
  const NUTZEN = nutzenText(useFt());   // Text wie im Zustimmungsdialog (Woerterbuch)
  return (
    <figure className="rounded-xl border border-brand-500/60 bg-brand-500/5 p-2">
      <figcaption className="mb-1.5 text-sm font-semibold">{NUTZEN[n].titel}</figcaption>
      <GrossBild src={NUTZEN_BILD[n]} alt={NUTZEN[n].titel} />
      <p className="mt-1.5 text-xs text-slate-400">{NUTZEN[n].unter}</p>
    </figure>
  );
}

function Abschnitt({ marke, titel, wer, punkte, nie, children }: { marke: string; titel: string; wer: string; punkte: string[];
  nie?: string; children?: React.ReactNode }) {
  const t = useFedDe() ? T.de : T.en;
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-lg bg-brand-500 px-2 py-0.5 text-xs font-bold text-slate-950">{marke}</span>
        <h3 className="font-bold">{titel}</h3>
      </div>
      <p className="mt-1 text-sm text-slate-400">{wer}</p>
      <div className="mt-3 grid gap-4 lg:grid-cols-[minmax(0,22rem)_1fr]">
        {children ? <div className="space-y-3">{children}</div> : null}
        <div className={children ? "" : "lg:col-span-2"}>
          <ul className="list-disc space-y-1 pl-5 text-sm">{punkte.map((p) => <li key={p}>{p}</li>)}</ul>
          {nie && <p className="mt-2 text-sm text-slate-400"><b>{t.nie}</b> {nie}</p>}
        </div>
      </div>
    </Card>
  );
}

export default function FedVorschau() {
  const t = useFedDe() ? T.de : T.en;
  return (
    <div className="space-y-4">
      <Card className="p-4">
        <h3 className="font-bold">{t.titel}</h3>
        <p className="mt-1 text-sm text-slate-400">{t.herkunft}</p>
        <p className="mt-1 text-sm text-slate-400">{t.echt1}<b>{t.consent}</b>{t.echt2}</p>
      </Card>

      <h2 className="pt-2 text-lg font-bold">{t.normal}</h2>
      <Abschnitt marke={t.s1.marke} titel={t.s1.titel} wer={t.s1.wer} punkte={t.s1.punkte} nie={t.s1.nie}>
        <Bild name="s1" titel={t.s1.bild} />
        <Nutzen n={1} />
      </Abschnitt>
      <Abschnitt marke={t.s2.marke} titel={t.s2.titel} wer={t.s2.wer} punkte={t.s2.punkte} nie={t.s2.nie}>
        <Bild name="s2" titel={t.s2.bild} />
        <Bild name="s2-puls" titel={t.s2.bildPuls} />
        <Nutzen n={2} />
      </Abschnitt>
      <Abschnitt marke={t.s3.marke} titel={t.s3.titel} wer={t.s3.wer} punkte={t.s3.punkte} />
      <Abschnitt marke={t.s4.marke} titel={t.s4.titel} wer={t.s4.wer} punkte={t.s4.punkte} />
      <Abschnitt marke={t.s5.marke} titel={t.s5.titel} wer={t.s5.wer} punkte={t.s5.punkte} />

      <h2 className="pt-2 text-lg font-bold">{t.events}</h2>
      <Card className="p-4 text-sm text-slate-400">{t.eventsText}</Card>
      <Abschnitt marke={t.gast.marke} titel={t.gast.titel} wer={t.gast.wer} punkte={t.gast.punkte} nie={t.gast.nie}>
        <Bild name="event-session" titel={t.gast.bild} />
      </Abschnitt>
      {/* Bild vorschau-event-liste.webp entfernt (01.12.2026): aufgenommen auf /federation/events, die es seit 21.11. nicht
          mehr gibt, Kopftext inhaltlich ueberholt — die Bestenliste zeigt jetzt das erfundene Beispiel NUTZEN_BILD[2]. */}
      <Abschnitt marke={t.netz.marke} titel={t.netz.titel} wer={t.netz.wer} punkte={t.netz.punkte} />
    </div>
  );
}
