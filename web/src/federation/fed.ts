// Federation: kleine Helfer fuer die Federation-Seiten.
// Texte: Federation-Woerterbuch web/src/federation/i18n (useFt, alle App-Sprachen, seit 06.12.2026).
import { getToken } from "../lib/api";
import { useEffect, useState } from "react";

export async function fedGet<T>(pfad: string): Promise<T> {
  const tok = getToken();
  const r = await fetch(pfad, { headers: tok ? { Authorization: `Bearer ${tok}` } : {} });
  if (!r.ok) throw new Error(fehlerText((await r.json().catch(() => ({}))).detail) || `HTTP ${r.status}`);
  return r.json();
}

// detail kann ein Objekt sein (signierte Absage einer Heimat: {text, absage, sig}) — nie „[object Object]" zeigen
export function fehlerText(d: unknown): string {
  if (!d) return "";
  if (typeof d === "string") return d;
  if (typeof d === "object" && typeof (d as { text?: unknown }).text === "string") return (d as { text: string }).text;
  return "";
}

// Federation-DM: Schatten-Konto des Partner-Fahrers holen und die normale DM-Oberflaeche oeffnen.
export async function fedNachricht(heimat: string, remoteId: string, sessionUuid?: string) {
  const { openDmOverlay } = await import("../components/DmWidget");
  // Ohne Instanz (Nicht-Admins kennen sie nicht): ueber die Session aufloesen
  const r = await fedPost<{ user_id: number }>("/api/fed/dm-ziel", sessionUuid ? { session_uuid: sessionUuid } : { heimat, remote_id: remoteId });
  openDmOverlay(r.user_id);
}

export async function fedPost<T>(pfad: string, body: unknown, method: "POST" | "PUT" | "PATCH" | "DELETE" = "POST"): Promise<T> {
  const tok = getToken();
  const r = await fetch(pfad, {
    method,
    headers: { "Content-Type": "application/json", ...(tok ? { Authorization: `Bearer ${tok}` } : {}) },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(fehlerText((await r.json().catch(() => ({}))).detail) || `HTTP ${r.status}`);
  // Einwilligung geaendert -> Interaktion.tsx fragt den Stand neu (Review A13, 01.12.2026)
  if (pfad === "/api/fed/global") window.dispatchEvent(new Event("fed-zustimmung"));
  return r.json();
}

// Ist auf dieser Instanz die Federation an? (/api/fed/* antwortet sonst 404) — einmal je Seitenaufruf gefragt.
let fedAktivStand: boolean | undefined;
export function useFedAktiv(): boolean {
  const [a, setA] = useState(!!fedAktivStand);
  useEffect(() => {
    if (fedAktivStand !== undefined) { setA(fedAktivStand); return; }
    fetch("/api/fed/ich", { headers: getToken() ? { Authorization: `Bearer ${getToken()}` } : {} })
      .then((r) => { fedAktivStand = r.status !== 404; setA(fedAktivStand); }).catch(() => {});
  }, []);
  return a;
}
