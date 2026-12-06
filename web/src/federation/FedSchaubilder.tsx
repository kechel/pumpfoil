// Federation: Schaubilder in eigenen Reitern unter Admin › Federation › Partner (Jan 13.11.2026: „die neuen
// diagramme auch alle im admin federation bereich anzeigen, neu hinzugekommen jeweils in einem eigenen tab").
// Die SVGs sind erzeugt; ihre Inhalte gemeinsam mit
// den Kaesten (FedStufen.tsx, Woerterbuch stufen.k.wer/.rest) gemeinsam pflegen. Stand 01.12.2026, jede Aussage gegen den Code
// geprueft; nur Gebautes, nichts Geplantes. DE und EN deckungsgleich.
import { Card } from "../components/ui";
import { KastenAnsicht, Schaubild, kaesten } from "./FedStufen";
import { useFt } from "./i18n";
import { useFedDe } from "./transparenz";
import einwilligung from "./einwilligung.svg?raw";
import eventablauf from "./eventablauf.svg?raw";
import bruecke from "./bruecke.svg?raw";

function Rahmen({ titel, text, svg, kasten, children }: { titel: string; text: string; svg: string; kasten?: string; children?: React.ReactNode }) {
  const k = kaesten(useFt()).find((x) => x.nr === kasten);
  return (
    <Card className="p-4">
      <h3 className="font-bold">{titel}</h3>
      <p className="mt-1 text-sm text-slate-400">{text}</p>
      <Schaubild svg={svg} />
      {children}
      {k && <div className="mt-3"><KastenAnsicht k={k} /></div>}
    </Card>
  );
}

export function FedEinwilligung() {
  const de = useFedDe();
  return de ? <Rahmen titel="Wer muss wozu zustimmen?" svg={einwilligung} kasten="wer"
    text="Je Datenweg: was der Fahrer entscheidet, was beide Betreiber einstellen, welche Vereinbarung zwischen Betreibern nötig ist und was ein Widerruf bewirkt. Fahrer wählen genau eins — nicht teilnehmen, Stufe 1 oder Stufe 2 — und schränken nur Ort und Spot, genaue Startzeit und Puls ein. Rot = Lücke im Code. Stand 01.12.2026." />
  : <Rahmen titel="Who has to agree to what?" svg={einwilligung} kasten="wer"
    text="Per data path: what the rider decides, what both operators set, which agreement between operators is needed and what a withdrawal does. Riders choose exactly one option — not taking part, level 1 or level 2 — and only restrict location and spot, exact start time and heart rate. Red = gap in the code. As of 1 Dec 2026." />;
}

export function FedEventAblauf() {
  const de = useFedDe();
  if (!de) return <FedEventAblaufEn />;
  return (
    <Rahmen titel="Ablauf eines federationsweiten Events" svg={eventablauf}
      text="Gebaut 14.11.2026, Stand 01.12.2026. Globale Events eines Knotens sind standardmäßig federationsweit (beim Anlegen abwählbar, nach dem Start nicht mehr umstellbar); knoten-lokale Events und Team-Events bleiben auf dem Knoten.">
      <p className="mt-3 rounded-lg border border-slate-700 p-2 text-sm"><b>Hauptziel:</b> ein federationsweites Event läuft ohne Handarbeit — Teilnahme (Stufe 2 automatisch, Stufe 1 per Klick), automatische Wertung und automatischer Abschluss nach der Wartezeit, sobald jeder Knoten mit Teilnehmern seinen Stand gemeldet hat. „Falsch aufgezeichnet ist falsch aufgezeichnet“ steht in den Teilnahmebedingungen.</p>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
        <li>Der Gastgeber gibt ein signiertes Event-Paket mit Fassung heraus: Titel, Zeitraum, Regeln (Bestenlisten, Spots, ohne von Hand hochgeladene Dateien, Team-Wertung, Summen), Wartezeit, Banner, Teilnahmebedingungen und den Versiegel-Schlüssel. Empfänger ersetzen es nur durch eine höhere Fassung.</li>
        <li>Die Teilnahmebedingungen entstehen vollständig aus den Einstellungen des Events (Bausteine, die genaue Fassung als Hash); einen Zusatztext des Veranstalters gibt es nicht.</li>
        <li>Wertungsrelevantes ist gesperrt, sobald das Event begonnen hat oder der erste Fahrer mitmacht; ein laufendes Event lässt sich auch nicht mehr auf federationsweit umstellen. Titel, Beschreibung und Banner bleiben änderbar.</li>
        <li>Das Event geht an alle Partner und wird bis zu 6 Server weit weitergereicht, signiert vom Gastgeber. Mitmachen geht nur über Stufe-2-Verbindungen; Knoten, die nur über Stufe 1 angebunden sind, zeigen es nur an.</li>
        <li>Stufe 2: ab dem Start automatisch dabei bis zum endgültigen Ergebnis. Stufe 1: je Event per Klick, der Dialog zeigt alle Bedingungen; ohne „Ja“ erteilt derselbe Klick es mit. Wer selbst absagt, bleibt abgesagt — auch vor dem Start und auch mit Stufe 2. Unter 16 und Gast-Konten machen nicht mit (Gäste auf ihrer Heimat).</li>
        <li>Zurück auf Stufe 1 beendet die automatischen Teilnahmen laufender Events; ein Widerruf des „Ja“ meldet von allen noch nicht endgültigen Events ab. Erneut Stufe 2 nimmt wieder auf — außer bei Events, von denen man sich selbst abgemeldet hat.</li>
        <li>Teams zählen in der Team-Wertung nur, wenn ihre Leitung die Team-Bedingungen angenommen hat (nicht das offizielle Team des Knotens); gewertet werden die Mitglieder, die selbst mitmachen.</li>
        <li>An den Gastgeber — und nur an ihn — gehen versiegelt über Stufe-2-Verbindungen alle Sessions im Zeitraum in den Sportarten des Events mit Kennzahlen, Zeiten, Spot, Foil, Läufen und Karte; Server dazwischen können sie nicht lesen. Nie Puls, keine Bewegungsdaten.</li>
        <li>Die Einschränkungen von Fahrer und Knoten gelten auch hier: ohne „Ort und Spot“ kein Spot und die Karte versetzt, für Events mit Spot-Beschränkung geht gar nichts (sie zählen dann nicht); ohne „Genaue Startzeit“ nur die volle Stunde, und es zählen nur Sessions, die ganz im Zeitraum liegen.</li>
        <li>Der Gastgeber zählt eigene Fahrer nur mit „Ja“ und nie unter 16, Fahrer anderer Knoten nur aus ihren Event-Daten. Er zeigt die gewertete Session mit Karte und Läufen (ohne Ort versetzt); die Zeilen eigener Fahrer gehen mit ihrer Netz-Privatsphäre ins Netz.</li>
        <li>Bis zum endgültigen Ergebnis kann das Referee Board des Gastgebers (Admins) Läufe seiner eigenen Fahrer aus der Wertung nehmen; Fahrer des Gastgebers, die in der Wertung stehen, können Läufe anderer dafür melden (bis Ende + Wartezeit). Danach ist das Board für dieses Event gesperrt.</li>
        <li>Nach dem Event-Ende läuft die Wartezeit (je Event 5 Minuten bis 7 Tage, Vorgabe 4 Stunden). Danach wird das Ergebnis endgültig, sobald jeder Knoten mit Teilnehmern seinen Stand bis zum Event-Ende gemeldet hat; fehlt einer oder scheitert die Prüfung, bleibt es vorläufig. Der Admin des Gastgebers kann ohne die fehlenden Knoten abschließen — sie stehen dann im signierten Ergebnis.</li>
        <li>Abmelden geht bis Ende + Wartezeit; der Gastgeber löscht dann die Event-Daten des Fahrers.</li>
        <li>„Endgültig“ ist der vom Gastgeber signierte Endstand: Platzierung, Event, Datum, Name, Nationalität, Wertungsklasse und Wert — unveränderlich. Danach schickt die Heimat für dieses Event nichts mehr.</li>
        <li>Wird ein Konto nach „endgültig“ gelöscht, bleibt das Ergebnis mit Name stehen; nur Profilbild und Session-Links fallen weg. Davor wirkt die Löschung wie eine Abmeldung.</li>
        <li>Einstellungen ändern und ohne fehlende Knoten abschließen dürfen die Admins des Gastgeber-Knotens; wer zuletzt geändert hat, wird vermerkt.</li>
      </ul>
    </Rahmen>
  );
}

// Englische Fassung des Event-Ablaufs — inhaltlich 1:1 wie oben, bei jeder Aenderung beide pflegen
function FedEventAblaufEn() {
  return (
    <Rahmen titel="Flow of a federation-wide event" svg={eventablauf}
      text="Built 14 Nov 2026, as of 1 Dec 2026. Global events of a node are federation-wide by default (can be unticked when created, cannot be switched after the start); node-only events and team events stay on the node.">
      <p className="mt-3 rounded-lg border border-slate-700 p-2 text-sm"><b>Main goal:</b> a federation-wide event runs without manual work — joining (level 2 automatic, level 1 by click), automatic scoring and automatic closing after the grace period, as soon as every node with participants has reported its state. “Recorded wrong is recorded wrong” is stated in the terms of participation.</p>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
        <li>The host hands out a signed, versioned event package: title, period, rules (leaderboards, spots, no manually uploaded files, team ranking, sums), grace period, banner, terms of participation and the sealing key. Receivers only replace it with a higher version.</li>
        <li>The terms of participation are generated entirely from the event's settings (building blocks, the exact version as a hash); there is no extra text from the organiser.</li>
        <li>Everything relevant to scoring is locked once the event has started or the first rider joins; a running event can no longer be switched to federation-wide either. Title, description and banner stay editable.</li>
        <li>The event goes to all partners and is relayed up to 6 servers, signed by the host. Joining only works over level-2 connections; nodes connected only over level 1 just show it.</li>
        <li>Level 2: automatically in from the start until the final result. Level 1: per event by click, the dialog shows every term; without the “yes” the same click gives it. Whoever leaves themselves stays out — also before the start and also with level 2. Under 16 and guest accounts cannot join (guests join on their home).</li>
        <li>Going back to level 1 ends the automatic participations in running events; withdrawing the “yes” leaves all events that are not yet final. Switching level 2 on again brings you back in — except for events you left yourself.</li>
        <li>Teams count in the team ranking only if their leaders accepted the team terms (not the node's official team); the members who join themselves are scored.</li>
        <li>To the host — and only to the host — go, sealed over level-2 connections, all sessions within the period in the event's sports with key figures, times, spot, foil, runs and map; servers in between cannot read them. Never heart rate, no motion data.</li>
        <li>The restrictions of rider and node apply here too: without “location and spot” no spot and the map shifted, and nothing goes to events limited to spots (they don't count then); without “exact start time” only the full hour, and only sessions entirely within the period count.</li>
        <li>The host counts its own riders only with the “yes” and never under 16, riders of other nodes only from their event data. It shows the counted session with map and runs (shifted without location); rows of its own riders go to the network with their network privacy.</li>
        <li>Until the final result the host's referee board (admins) can take runs of the host's own riders out of the scoring; host riders who are in the ranking can flag runs of others for it (until end + grace period). After that the board is locked for this event.</li>
        <li>After the event end the grace period runs (per event 5 minutes to 7 days, default 4 hours). Then the result becomes final as soon as every node with participants has reported its state up to the event end; if one is missing or the check fails, it stays provisional. The host's admin can close without the missing nodes — they are then named in the signed result.</li>
        <li>Leaving is possible until end + grace period; the host then deletes the rider's event data.</li>
        <li>“Final” is the end result signed by the host: rank, event, date, name, nationality, class and value — unchangeable. After that the home sends nothing more for this event.</li>
        <li>If an account is deleted after “final”, the result stays with the name; only the picture and session links are removed. Before that, deletion acts like leaving.</li>
        <li>Changing the settings and closing without missing nodes is up to the admins of the host node; who changed last is recorded.</li>
      </ul>
    </Rahmen>
  );
}

export function FedBruecke() {
  const de = useFedDe();
  return de ? <Rahmen titel="REST-Brücke: Anbieter mit eigenem Knoten" svg={bruecke} kasten="rest"
    text="Gebaut ab 19.11.2026, Stufe 1 und 2 vollständig seit 01.12.2026, Team-Events und eigene Messungen ohne Datei seit 02.12.2026. Die Plattform des Anbieters spricht nur mit ihrem eigenen Knoten; der nimmt wie jeder andere an der Federation teil. Für REST-Fahrer gelten dieselben drei Wahlen und Einschränkungen wie im Web; Stufe 3/4 gibt es über REST nicht. REST gehört dem Betreiber des Knotens und sieht alle lokalen Fahrer. Seit 02.12.2026 bekommt der Anbieter die Nachrichten an seine Fahrer und kann ihnen ein eigenes Konto verschaffen." />
  : <Rahmen titel="REST bridge: provider with its own node" svg={bruecke} kasten="rest"
    text="Built from 19 Nov 2026, levels 1 and 2 complete since 1 Dec 2026, team events and own measurements without a file since 2 Dec 2026. The provider's platform talks only to its own node; that node takes part in the federation like any other. REST riders have the same three choices and restrictions as in the web; levels 3/4 do not exist over REST. REST belongs to the node's operator and sees all local riders. Since 2 Dec 2026 the provider receives the messages to its riders and can get them their own account." />;
}
