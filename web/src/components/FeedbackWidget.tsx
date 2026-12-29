import { supporterNeu } from "../lib/supporter";
import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { MailIcon, CloseIcon } from "./Icons";
import { MicButton } from "./MicButton";
import { useT } from "../i18n";
import { useCloseOnBack } from "../lib/useCloseOnBack";

const MAX_DATEIEN = 3;   // gleiche Grenze wie im Server
const MAX = 2000;   // = server/app/api/feedback.py MAX_LEN

// Global sichtbares Feedback-Widget: kleiner Tab am rechten Rand (vertikal zentriert),
// öffnet ein Panel mit Textfeld. Speichert die aktuelle URL mit.
//
// Von überall öffnen (optional mit vorbelegtem Text):
//   window.dispatchEvent(new CustomEvent("open-feedback", { detail: "Ketos KOBUN 111 fehlt" }))
// Grund für den Umweg über ein Event: das Widget hängt global in App.tsx, Seiten haben keine
// Referenz darauf. Gebraucht wird das da, wo eine Lücke auffällt (fehlende Marke im Katalog) —
// sonst schreiben Nutzer erst nach Tagen per Mail, wie es zweimal passiert ist.
export function FeedbackWidget() {
  const t = useT();
  const loc = useLocation();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  // Vorlage aus „fehlt etwas?" (MissingHint): unveraendert abgeschickt kam sie zweimal leer an (Nutzermeldung
  // 25.11.2026) — Senden erst, wenn etwas dazugeschrieben wurde.
  const [vorlage, setVorlage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  // Anhaenge: Screenshots oder Logs. Bewusst erst NACH dem Text hochgeladen — der Text ist die
  // Meldung, die Datei die Beigabe. Bricht der Upload ab, ist die Meldung trotzdem da.
  const [dateien, setDateien] = useState<File[]>([]);
  const [fehler, setFehler] = useState("");
  useCloseOnBack(open, () => setOpen(false));
   // Swipe/Zurück schließt das Panel (wie Abbrechen)

  useEffect(() => {
    function onOpen(e: Event) {
      const pre = (e as CustomEvent<string | undefined>).detail;
      if (pre) { setText((t0) => (t0.trim() ? t0 : pre.slice(0, MAX))); setVorlage(pre.trim()); }
      setOpen(true);
    }
    window.addEventListener("open-feedback", onOpen);
    return () => window.removeEventListener("open-feedback", onOpen);
  }, []);

  function send() { submitText(text); }
  const nurVorlage = (raw: string) => !!vorlage && raw.trim() === vorlage;
  function submitText(raw: string) {
    const v = raw.trim();
    if (!v || nurVorlage(v)) return;
    setBusy(true);
    setFehler("");
    api.submitFeedback(v.slice(0, MAX), loc.pathname + loc.search)
      .then(async (r) => {
        supporterNeu();
        for (const f of dateien.slice(0, MAX_DATEIEN)) {
          try { await api.feedbackAttachment(r.id, f); }
          catch (e: any) { setFehler(e?.message?.replace(/^\d+:\s*/, "") || t("feedback.attachFailed")); }
        }
        setSent(true);
        setText("");
        setVorlage(null);
        setDateien([]);
        setTimeout(() => { setOpen(false); setSent(false); }, 1400);
      })
      .catch(() => {})
      .finally(() => setBusy(false));
  }

  return (
    <>
      {/* Tab am rechten Rand */}
      <button
        onClick={() => setOpen(true)}
        aria-label={t("feedback.open")}
        title={t("feedback.open")}
        className="fixed right-0 top-1/2 z-[1500] -translate-y-1/2 rounded-l-xl bg-brand-500 px-2 py-3 text-slate-950 shadow-lg transition-transform hover:px-3"
      >
        <MailIcon className="h-5 w-5" />
      </button>

      {open && (
        <div className="fixed inset-0 z-[1600] flex items-center justify-end bg-black/40" onClick={() => setOpen(false)}>
          <div
            className="m-3 w-full max-w-sm rounded-2xl border border-slate-700 bg-slate-900 p-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-1 flex items-center justify-between">
              <h3 className="font-semibold text-slate-100">{t("feedback.title")}</h3>
              <button onClick={() => setOpen(false)} aria-label="Close" className="text-slate-400 hover:text-slate-200"><CloseIcon className="h-4 w-4" /></button>
            </div>
            <p className="mb-3 text-xs text-slate-400">{t("feedback.intro")}</p>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value.slice(0, MAX))}
              maxLength={MAX}
              rows={4}
              placeholder={t("feedback.placeholder")}
              autoFocus
              className="w-full resize-none rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
            />
            {/* Anhaenge: Bilder oder Logs. Die Auswahl ist bewusst schlicht — wer einen Fehler
                zeigen will, hat den Screenshot schon in der Hand. `accept` filtert die Auswahl
                vor, die verbindliche Pruefung macht ohnehin der Server. */}
            <div className="mt-2">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700">
                <input
                  type="file"
                  multiple
                  accept="image/*,.txt,.log,.json,.csv,.ips,.crash,.xml,.yml,.yaml"
                  className="hidden"
                  onChange={(e) => {
                    const neu = Array.from(e.target.files ?? []);
                    setDateien((alt) => [...alt, ...neu].slice(0, MAX_DATEIEN));
                    e.target.value = "";
                  }}
                />
                {t("feedback.attach")}
              </label>
              {dateien.length > 0 && (
                <ul className="mt-1.5 space-y-1">
                  {dateien.map((f, i) => (
                    <li key={i} className="flex items-center gap-2 text-[11px] text-slate-400">
                      <span className="min-w-0 flex-1 truncate">{f.name}</span>
                      <span className="tabular-nums">{Math.round(f.size / 1024)} kB</span>
                      <button onClick={() => setDateien((a) => a.filter((_, j) => j !== i))}
                        className="text-slate-500 hover:text-slate-300" aria-label={t("common.remove")}>×</button>
                    </li>
                  ))}
                </ul>
              )}
              {fehler && <p className="mt-1 text-[11px] text-rose-400">{fehler}</p>}
            </div>
            {nurVorlage(text) && <p className="mt-2 text-sm text-amber-700 dark:text-amber-300">{t("feedback.fillTemplate")}</p>}
            <div className="mt-2 flex items-center justify-between">
              <span className="text-[11px] tabular-nums text-slate-500">{text.length}/{MAX}</span>
              <div className="flex items-center gap-2">
                <MicButton value={text} onChange={(v) => setText(v.slice(0, MAX))} onSubmit={(v) => submitText(v)} disabled={busy} title={t("feedback.title")} />
                {sent ? (
                  <span className="text-sm text-emerald-700 dark:text-emerald-400">{t("feedback.sent")}</span>
                ) : (
                  <button
                    onClick={send}
                    disabled={busy || !text.trim() || nurVorlage(text)}
                    className="rounded-xl bg-brand-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-brand-400 disabled:opacity-50"
                  >
                    {busy ? "…" : t("feedback.send")}
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
