// Relay-Stufe 2 (Jan 12.11.2026): „entweder will ich in den globalen bestenlisten stehen, oder eben nicht. das
// wuerden wir dann auch mit einem popup beim login abfragen wenn das noch nicht gesetzt ist" — „im popup sollte beides
// stehen und der federation-link die globalen events auf dem node includieren".
// Erscheint einmal, solange /api/fed/global „fed_global: null" meldet (nicht bei Gaesten anderer Instanzen) — und nur, wenn
// der Server „abfrage: true" meldet (FED_ABFRAGE=1, seit 02.12.2026; Vorgabe aus).
import { useEffect, useState } from "react";
import { getToken } from "../lib/api";
import { fedGet, fedPost, useFedAktiv } from "./fed";
import { NetzweitDialog } from "./NetzweitWahl";
import { useFt } from "./i18n";

type Stand = { fed_global: boolean | null; global_events_aus: boolean; gast: string | null | boolean; abfrage: boolean };

// 01.12.2026 (Zielbild „drei Wahlen"): nur noch Titel und Einleitung — alles Weitere zeigt NetzweitDialog. Die alten
// Schluessel (ja/jaText/nein/neinText/events/bilder …) waren ungenutzt und inhaltlich ueberholt („eigenes Mitmachen je
// Event", „direkte Partner", „Stufe 2 je Partner") und sind entfernt.
// Titel/Einleitung: consent.netzweit.titel / .text (wortgleich auf dem Server, server/app/federation/texte/).

export default function FedGlobalAbfrage() {
  const aktiv = useFedAktiv();
  const ft = useFt();
  const [stand, setStand] = useState<Stand | null>(null);
  useEffect(() => {
    if (!aktiv || !getToken()) return;
    fedGet<Stand>("/api/fed/global").then(setStand).catch(() => {});
  }, [aktiv]);
  // Livegang (Jan 02.12.2026: „bei umstellung noch ohne den erzwungenen consent-dialog bei login, das kommt dann mit 1-2
  // wochen verzug erst"): nur mit FED_ABFRAGE=1 am Server. Fehlt das Feld, gilt es als false — nie ein Dialog
  // (seit 06.12.2026; vorher zeigte ein aelterer Server ohne das Feld den Dialog).
  if (!stand || stand.gast || stand.fed_global !== null || stand.abfrage !== true) return null;
  // Jan 21.11.2026: dieselbe Ansicht wie in den Einstellungen (NetzweitWahl), Vorgabe AUS. Wer ohne Haken schliesst,
  // hat entschieden (fed_global = false) — dann geht nichts an andere Server, und das Popup kommt nicht wieder.
  return <NetzweitDialog titel={ft("consent.netzweit.titel")} text={ft("consent.netzweit.text")}
    beimSchliessen={(s) => s.fed_global === null ? fedPost("/api/fed/global", { fed_global: false }, "PUT").catch(() => {}) : undefined}
    onFertig={(ja) => setStand({ ...stand, fed_global: ja })} />;
}
