// Federation: ein Event einer Partner-Instanz — globales (nicht ausgeblendet) oder Team-Event eines Teams dort,
// in dem man Mitglied ist. Seit 14.11.2026 dieselbe Seite wie lokal (TeamEventSeite im Modus `fremd`, Jan: „ich will ja
// im prinzip genau die gleiche ansicht wie auf node eins"); die Daten kommen vom Gastgeber, Lokales ist aus.
import { useParams } from "react-router-dom";
import TeamEventSeite from "../pages/TeamEventSeite";

export default function FedEventSeite() {
  const { instanz = "", id = "" } = useParams();
  return <TeamEventSeite fremd={{ instanz, id }} />;
}
