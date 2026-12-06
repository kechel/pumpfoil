// Instanz-Auftritt: Menueeintraege fuer die eigenen Seiten und Artikel der Instanz.
import { NavLink } from "react-router-dom";
import { useI18n } from "../i18n";
import { titelIn, useAuftritt } from "./auftritt";

export default function InstMenue() {
  const a = useAuftritt();
  const { lang } = useI18n();
  const seiten = (a?.seiten || []).filter((s) => s.art === "seite" || s.art === "nerd").sort((x, y) => x.pos - y.pos);
  if (!seiten.length) return null;
  return (
    <>
      {seiten.map((s) => (
        <NavLink key={s.slug} to={`/seite/${s.slug}`}
          className={({ isActive }) => `mt-1 flex items-center gap-1.5 px-3 text-xs ${isActive ? "font-semibold text-brand-400" : "text-slate-400 hover:text-slate-300"}`}>
          {s.art === "nerd" ? "↳ " : ""}{titelIn(s.titel, lang)}
        </NavLink>
      ))}
    </>
  );
}
