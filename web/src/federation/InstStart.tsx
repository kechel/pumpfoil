// Instanz-Auftritt: eigene Startseite fuer Gaeste — Logo, Bloecke (Seiten der Art „start", nach pos),
// Anmelden/Registrieren, Fusszeile mit Impressum. Ersetzt die eingebaute pumpfoil.org-Landing, wenn eingeschaltet.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import Markdown from "./Markdown";
import { titelIn, useAuftritt } from "./auftritt";

export default function InstStart() {
  const a = useAuftritt();
  const { t, lang } = useI18n();
  const [bloecke, setBloecke] = useState<{ slug: string; titel: string; md: string }[]>([]);
  useEffect(() => {
    if (!a) return;
    const starts = a.seiten.filter((s) => s.art === "start").sort((x, y) => x.pos - y.pos);
    Promise.all(starts.map((s) => fetch(`/api/inst/seite/${s.slug}?lang=${lang}`).then((r) => r.json()).catch(() => null)))
      .then((xs) => setBloecke(xs.filter(Boolean)));
  }, [a, lang]);
  if (!a) return null;
  const logo = a.design.logo_dunkel;
  return (
    <div className="mx-auto max-w-3xl p-6" style={{ paddingTop: "calc(1.5rem + env(safe-area-inset-top))" }}>
      <header className="mb-8 flex items-center justify-between gap-4">
        {logo ? <img src={logo} alt={a.name} className="h-10 max-w-none" /> : <span className="text-2xl font-bold">{a.name || "Pumpfoil"}</span>}
        <div className="flex gap-2">
          <Link to="/login" className="rounded-xl border border-slate-600 px-4 py-2 text-sm">{t("login.login")}</Link>
          <Link to="/login" className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950">{t("login.register")}</Link>
        </div>
      </header>
      {bloecke.map((b) => (
        <section key={b.slug} className="mb-8 rounded-xl border border-slate-800 bg-slate-900/40 p-5">
          {b.titel && <h2 className="mb-2 text-xl font-bold">{b.titel}</h2>}
          <Markdown md={b.md} className="text-slate-200" />
        </section>
      ))}
      <nav className="mb-6 flex flex-wrap gap-3 text-sm">
        {a.seiten.filter((s) => s.art === "seite" || s.art === "nerd").map((s) => (
          <Link key={s.slug} to={`/seite/${s.slug}`} className="underline">{titelIn(s.titel, lang)}</Link>
        ))}
      </nav>
      <footer className="border-t border-slate-800 pt-4 text-xs text-slate-400">
        <Link to="/impressum" className="hover:text-slate-200">{t("nav.imprint")}</Link>
      </footer>
    </div>
  );
}
