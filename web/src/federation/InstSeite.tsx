// Instanz-Auftritt: eine Markdown-Seite der Instanz (/seite/:slug) — Nerd-Artikel, Blog, eigene Seiten.
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Spinner } from "../components/ui";
import { useI18n } from "../i18n";
import { ZurueckPfeil } from "../components/ZurueckPfeil";
import Markdown from "./Markdown";

export default function InstSeite() {
  const { slug } = useParams();
  const { lang } = useI18n();
  const [s, setS] = useState<{ titel: string; md: string } | null>(null);
  const [fehlt, setFehlt] = useState(false);
  useEffect(() => {
    setS(null); setFehlt(false);
    fetch(`/api/inst/seite/${encodeURIComponent(slug || "")}?lang=${lang}`).then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((d) => { setS(d); document.title = d.titel; }).catch(() => setFehlt(true));
  }, [slug, lang]);
  if (fehlt) return <div className="p-6">404</div>;
  if (!s) return <Spinner />;
  return (
    <article className="mx-auto max-w-3xl p-6">
      <h1 className="mb-2 flex items-center gap-2 text-2xl font-bold"><ZurueckPfeil />{s.titel}</h1>
      <Markdown md={s.md} className="text-slate-200" />
    </article>
  );
}
