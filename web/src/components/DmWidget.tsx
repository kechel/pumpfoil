import { uiLocale } from "../lib/time";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { passtZu } from "../lib/suche";
import { api, BotMsg, BotRoom, ChatRoom, DmUser } from "../lib/api";
import { istSelbstPop } from "../lib/selfPop";
import { Avatar } from "./ui";
import { BellIcon, CameraIcon, ChatBubbleIcon, CheckIcon, CloseIcon, DoubleCheckIcon, EditIcon, FlagIcon, LocationIcon, MaximizeIcon, MinimizeIcon, TrashIcon } from "./Icons";
import { FotoStapel } from "./FotoStapel";
import { Chat } from "./Chat";
import { useT } from "../i18n";
import { fedPost, useFedEvents } from "../federation/fed";   // Partner-Fahrer in der Personensuche
import { getToken } from "../lib/api";
import { useFt } from "../federation/i18n";

// Zentrales Chat-Overlay (rechts unten, feste Position). Zwei Tabs:
//   „Meine"      – eigene DMs + Spot-Chats (Personensuche startet DMs)
//   „Spot-Chats" – alle Spot-Chats zum Stöbern, aktivste zuerst (Suche filtert Spots)
// Von überall per openChatOverlay(scope,label) direkt in einen Scope springbar (Event unten).
type Active = { scope: string; name: string | null; otherId: number; avatar: string | null; blocked: boolean };
type SpotRow = { scope: string; label: string; url: string; messages: number };

const GLOBAL_SCOPE = "global:main";   // fester globaler Community-Chat (alle sind drin)

// Chat-Overlay von außerhalb öffnen und direkt in einen Scope springen (z. B. Spot-Chat-Button).
export function openChatOverlay(scope: string, label: string) {
  window.dispatchEvent(new CustomEvent("pumpfoil:open-chat", { detail: { scope, label } }));
}

// 1:1-Chat mit einer Person von aussen oeffnen (Foiler-Seite, Jan 01.10.2026: „oben rechts noch einen
// Button 'open chat' … so aehnlich wie in spot ansichten"). Ueber die User-ID statt ueber den Scope:
// so holt das Overlay Name, Profilbild und Blockier-Status wie bei der Personensuche.
export function openDmOverlay(userId: number) {
  window.dispatchEvent(new CustomEvent("pumpfoil:open-dm", { detail: { userId } }));
}

export function DmWidget() {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"mine" | "spots" | "bot">("mine");
  const [rooms, setRooms] = useState<ChatRoom[]>([]);
  // Bot-Audit: drittes Tab, NUR für Admins. Rein lesend — hier wird nichts gepostet, damit
  // niemand versehentlich unter dem Namen des Assistenten schreibt.
  const [isAdmin, setIsAdmin] = useState(false);
  const [botRooms, setBotRooms] = useState<BotRoom[] | null>(null);
  const [botOpen, setBotOpen] = useState<BotRoom | null>(null);
  const [botMsgs, setBotMsgs] = useState<BotMsg[] | null>(null);
  // Schnelle Korrektur einer Bot-Nachricht (Jan, 23.11.2026): id + Entwurf der gerade bearbeiteten Nachricht.
  const [botEdit, setBotEdit] = useState<{ id: number; text: string } | null>(null);
  const [allSpots, setAllSpots] = useState<SpotRow[]>([]);
  const [active, setActive] = useState<Active | null>(null);
  const [q, setQ] = useState("");
  const [results, setResults] = useState<DmUser[]>([]);
  // Federation (03.12.2026): Fahrer anderer Server ohne Schatten-Konto hier — Klick legt es an und oeffnet die DM
  const [fedResults, setFedResults] = useState<{ fid: number; display_name: string; avatar_url: string | null }[]>([]);
  const [fedOhneJa, setFedOhneJa] = useState(false);   // ohne „Ja … weltweite Ranglisten": Hinweis statt stummer Leere
  const ft = useFt();
  const fedNetz = useFedEvents();   // Netz ruht: kein Hinweis auf Fahrer anderer Server
  // Verschiebbares Popup (nur Desktop; Nutzer-Feedback: verdeckt sonst Statistiken). Position NUR im
  // Speicher (kein localStorage) — Reload = zurück auf die Ausgangsposition (Rettungsanker,
  // falls man sich verschoben hat). Clamp hält die Titelzeile IMMER im Viewport (Fenster ist
  // 66vh hoch; y so begrenzen, dass die Oberkante nie über den oberen Rand rutscht).
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null);
  // Vollbild auf dem Desktop (Jan, 29.09.2026) — mobil ist das Overlay ohnehin immer Vollbild,
  // deshalb gibt es den Knopf erst ab `md`. Nur im Speicher, wie die Position: beim naechsten
  // Oeffnen startet es wieder als kleines Fenster.
  const [gross, setGross] = useState(false);
  // Deckt das Overlay das ganze Fenster ab (Desktop-Vollbild, mobil immer), soll die Seite
  // dahinter nicht mitscrollen (Jan, 29.09.2026: „scrollt der hintergrund / body noch wenn man im
  // chat selber oben oder unten angekommen ist"). Die Scrollbereiche selbst tragen zusaetzlich
  // `overscroll-contain`, damit auch das kleine Fenster die Seite nicht mitzieht.
  useEffect(() => {
    if (!open) return;
    const deckend = () => gross || window.innerWidth < 768;
    const el = document.documentElement;
    const vorher = el.style.overflow;
    const setzen = () => { el.style.overflow = deckend() ? "hidden" : vorher; };
    setzen();
    window.addEventListener("resize", setzen);
    return () => { window.removeEventListener("resize", setzen); el.style.overflow = vorher; };
  }, [open, gross]);
  const dragRef = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null);
  const startDrag = (e: React.PointerEvent) => {
    if (window.innerWidth < 768 || gross) return;   // mobil bzw. Vollbild: kein Drag
    // Auch Links nicht schlucken: das Profilbild im Kopf ist ein role="link" — mit Pointer-Capture kam sein Klick nie an
    // (Jan, 25.10.2026: Hand-Cursor, aber der Klick verschob nur das Fenster).
    if ((e.target as HTMLElement).closest("button,input,a,[role=link]")) return;
    const cur = pos ?? { x: 16, y: 80 };   // Default = right-4 / bottom-20
    dragRef.current = { sx: e.clientX, sy: e.clientY, ox: cur.x, oy: cur.y };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onDrag = (e: React.PointerEvent) => {
    const d = dragRef.current;
    if (!d) return;
    const x = Math.max(0, Math.min(window.innerWidth - 358, d.ox + (d.sx - e.clientX)));
    const y = Math.max(0, Math.min(Math.round(window.innerHeight * 0.34) - 16, d.oy + (d.sy - e.clientY)));
    setPos({ x, y });
  };
  const endDrag = () => { dragRef.current = null; };
  const [blocked, setBlocked] = useState<Set<number>>(new Set());
  const [blockedUsers, setBlockedUsers] = useState<DmUser[]>([]);   // zum Entblocken (Namen/Avatare)
  const [showBlocked, setShowBlocked] = useState(false);

  // Ungelesen-Zähler über alle Räume (DMs + Spot-Chats, in denen man drin ist).
  const unreadTotal = rooms.reduce((s, r) => s + r.unread, 0);

  const loadRooms = () => api.chatRooms().then(setRooms).catch(() => {});
  useEffect(() => { loadRooms(); const iv = setInterval(loadRooms, 15000); return () => clearInterval(iv); }, []);

  // Admin-Flag einmalig holen; nur dann existiert das Bot-Tab überhaupt.
  useEffect(() => { api.getProfile().then((p) => setIsAdmin(!!p.is_admin)).catch(() => {}); }, []);
  // Bot-Räume erst laden, wenn das Tab wirklich geöffnet wird (kein Pollen im Hintergrund).
  useEffect(() => {
    if (tab !== "bot" || !isAdmin) return;
    api.chatBotRooms()
      .then((d) => { setBotRooms(d.rooms); })
      .catch(() => { setBotRooms([]); });
  }, [tab, isAdmin]);
  const botSpeichern = () => {
    if (!botEdit || !botEdit.text.trim()) return;
    const { id, text } = botEdit;
    api.chatBotEdit(id, text)
      .then((d) => { setBotMsgs((ms) => ms?.map((m) => m.id === id ? { ...m, text: d.text } : m) ?? ms); setBotEdit(null); })
      .catch((e) => alert(String(e?.message || e)));
  };
  const botLoeschen = (m: BotMsg) => {
    if (!confirm(t("dm.botDeleteConfirm"))) return;
    api.chatBotDelete(m.id)
      .then(() => setBotMsgs((ms) => ms?.filter((x) => x.id !== m.id) ?? ms))
      .catch((e) => alert(String(e?.message || e)));
  };
  const openBotRoom = (r: BotRoom) => {
    setBotOpen(r); setBotMsgs(null); setBotEdit(null);
    api.chatBotMessages(r.scope).then(setBotMsgs).catch(() => setBotMsgs([]));
  };
  useEffect(() => {
    if (!open) return;
    loadRooms();
    api.chatBlocks().then((b) => { setBlocked(new Set(b.map((x) => x.id))); setBlockedUsers(b); }).catch(() => {});
    api.chatAllSpots().then(setAllSpots).catch(() => {});
  }, [open]);

  // Von außen öffnen (Spot-Chat-Buttons, „Meine Chats" auf Home): direkt in den Scope springen.
  useEffect(() => {
    const h = (e: Event) => {
      const d = (e as CustomEvent<{ scope: string; label?: string }>).detail;
      if (!d?.scope) return;
      setOpen(true);
      setActive({ scope: d.scope, name: d.label ?? "", otherId: 0, avatar: null, blocked: false });
    };
    window.addEventListener("pumpfoil:open-chat", h);
    const dm = (e: Event) => {
      const id = (e as CustomEvent<{ userId: number }>).detail?.userId;
      if (!id) return;
      setOpen(true);
      api.chatDmOpen(id).then((r) => setActive({ scope: r.scope, name: r.other.name, otherId: r.other.id,
                                                avatar: r.other.avatar_url, blocked: r.blocked })).catch(() => {});
    };
    window.addEventListener("pumpfoil:open-dm", dm);
    return () => { window.removeEventListener("pumpfoil:open-chat", h); window.removeEventListener("pumpfoil:open-dm", dm); };
  }, []);

  // 1:1-Chat nur ueber den Scope geoeffnet (`openChatOverlay("dm:a-b")`, z. B. ein Chat ohne Nachrichten): dann fehlen
  // Gegenueber, Profilbild und Link zur Profilseite im Kopf (Jan, 25.10.2026). Aus dem Scope nachholen — `chatDmOpen` mit
  // der eigenen ID scheitert, mit der anderen liefert er genau diesen Scope.
  useEffect(() => {
    if (!active || active.otherId || !active.scope.startsWith("dm:")) return;
    const ids = active.scope.slice(3).split("-").map(Number).filter((n) => n > 0);
    let aus = false;
    (async () => {
      for (const id of ids) {
        try {
          const r = await api.chatDmOpen(id);
          if (aus) return;
          if (r.scope === active.scope && r.other) {
            setActive((a) => a && a.scope === r.scope
              ? { ...a, name: a.name || r.other.name, otherId: r.other.id, avatar: r.other.avatar_url, blocked: r.blocked } : a);
            return;
          }
        } catch { /* eigene ID oder kein Zugriff: naechste probieren */ }
      }
    })();
    return () => { aus = true; };
  }, [active?.scope, active?.otherId]);

  // Globale Suche (unabhängig vom Tab): findet Personen (→ DM) UND Spots. Personensuche
  // nur Anzeigename, leicht entprellt; Spots werden clientseitig gefiltert (spotsShown).
  useEffect(() => {
    if (!q.trim()) { setResults([]); setFedResults([]); setFedOhneJa(false); return; }
    const id = setTimeout(() => {
      api.chatSearchUsers(q.trim()).then(setResults).catch(() => {});
      const tok = getToken();
      fetch(`/api/fed/personen?q=${encodeURIComponent(q.trim())}`, { headers: tok ? { Authorization: `Bearer ${tok}` } : {} })
        .then(async (r) => {
          setFedOhneJa(r.headers.get("Fed-Hinweis") === "ohne_ja");
          const j = r.ok ? await r.json() : [];
          setFedResults(Array.isArray(j) ? j : []);
        }).catch(() => { setFedResults([]); setFedOhneJa(false); });
    }, 250);
    return () => clearTimeout(id);
  }, [q]);

  const openDm = (userId: number) =>
    api.chatDmOpen(userId).then((r) => {
      setActive({ scope: r.scope, name: r.other.name, otherId: r.other.id, avatar: r.other.avatar_url, blocked: r.blocked });
      setQ(""); setResults([]);
    }).catch(() => {});

  const openRoom = (r: ChatRoom) =>
    setActive({ scope: r.scope, name: r.other?.name ?? r.label, otherId: r.other?.id ?? 0,
                avatar: r.other?.avatar_url ?? null, blocked: r.other ? blocked.has(r.other.id) : false });

  const openScope = (scope: string, label: string) =>
    setActive({ scope, name: label, otherId: 0, avatar: null, blocked: false });

  const switchTab = (tb: "mine" | "spots" | "bot") => {
    setTab(tb); setQ(""); setResults([]);
    if (tb !== "bot") { setBotOpen(null); setBotMsgs(null); }
  };

  // Mobile: Zurück-/Swipe-Geste schließt das Overlay wie ein Popup — erst den offenen Chat
  // (zurück zur Liste), dann das Panel; erst danach verlässt man die Seite.
  //
  // WICHTIG: EIN History-Marker JE UI-EBENE (1 = Liste offen, 2 = Chat offen), gesetzt IMMER
  // beim Tiefer-Gehen — NIE im popstate-Handler. Ein pushState AUS dem popstate-Handler heraus
  // ist auf iOS-PWAs unzuverlässig (wird verschluckt); dadurch fehlte beim zweiten Zurück der
  // Marker und die App beendete sich, statt das Panel zu schließen. Jetzt liegen beide Marker
  // vorab auf dem Stack -> jedes Zurück konsumiert genau eine Ebene.
  const depthRef = useRef(0);       // Anzahl unserer Marker auf dem History-Stack
  // Profil aus dem VOLLBILD-Chat oeffnen (Handy < 768 px oder „gross"; Nutzer-Feedback 18.11.2026: Tipp auf Profilbild
  // tat auf dem Handy scheinbar nichts — das Profil ging HINTER dem Overlay auf). Erst Chat schliessen und unsere
  // History-Marker abraeumen, DANN navigieren (im popstate, s. onPop) — sonst laege das Profil ueber toten Markern und
  // Zurueck braeuchte drei Schritte. Im kleinen Desktop-Fenster bleibt es wie bisher (Profil dahinter, Chat bleibt offen).
  const navigate = useNavigate();
  const navRef = useRef(navigate);
  navRef.current = navigate;
  const pendingNavRef = useRef<string | null>(null);
  const skipPopRef = useRef(false); // eigenes Button-Schließen -> das folgende popstate ignorieren
  // NUR auf Touch-Geräten (Jan: „das war glaub nur zum schliessen per slide auf mobile mal gedacht,
  // wenn moeglich sollte das verhalten (nur mobile) beibehalten werden"). Am Desktop gibt es keine
  // Wisch-Geste; dort würden die Marker nur dazu führen, dass der Browser-Zurück-Knopf den Chat
  // schließt statt zu navigieren — also gar keine Marker setzen.
  const gestureNav = typeof window !== "undefined"
    && window.matchMedia?.("(hover: none) and (pointer: coarse)").matches === true;

  useEffect(() => {
    if (!gestureNav) return;
    const level = open ? (active ? 2 : 1) : 0;
    while (depthRef.current < level) {   // nur beim Tiefer-Gehen pushen (nie im popstate)
      window.history.pushState({ __chat: depthRef.current + 1 }, "");
      depthRef.current += 1;
    }
  }, [open, active, gestureNav]);

  useEffect(() => {
    const onPop = () => {
      // Ein Overlay ÜBER uns (Diktat, Galerie, Dialog) hat seinen eigenen Marker abgeräumt —
      // das ist keine Zurück-Geste, der Chat bleibt offen. Ohne diese Zeile schloss ein Klick auf
      // „Bearbeiten" im Diktat den Chatraum und der diktierte Text ging mit der Komponente
      // verloren (gemeldet 25.08.).
      if (istSelbstPop()) return;
      if (skipPopRef.current) {                                        // eigenes Button-Schließen
        skipPopRef.current = false;
        const z = pendingNavRef.current;                               // Profil-Klick aus dem Vollbild-Chat
        if (z) { pendingNavRef.current = null; navRef.current(z); }
        return;
      }
      if (depthRef.current <= 0) return;                               // keiner unserer Marker
      depthRef.current -= 1;
      if (depthRef.current >= 1) { setActive(null); loadRooms(); }     // Chat → Liste
      else { setActive(null); setOpen(false); }                       // Liste → zu
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  // Alle unsere Marker in einem Rutsch konsumieren (Button-Schließen). Das dabei ausgelöste
  // popstate wird per skipPopRef übersprungen (UI ist schon gesetzt).
  const consumeMarkers = () => {
    const n = depthRef.current;
    depthRef.current = 0;
    if (n > 0) { skipPopRef.current = true; window.history.go(-n); }
  };
  // Zurück-KNOPF im Chatfenster: setzt die UI DIREKT zurück und hängt NICHT an der Browser-Historie
  // (Jan: „der zurueck-button im chatfenster springt oft auch die seite im browser zurueck, das
  // sollte komplett unabhaengig funktionieren"). Vorher rief er `history.back()` und verließ die
  // Seite, sobald unser Marker fehlte — was passiert, wenn ein `pushState` verschluckt wurde (iOS-PWA)
  // oder zwischenzeitlich die Route wechselte. Jetzt räumt er nur noch seinen EIGENEN Marker ab, und
  // zwar nur, wenn er wirklich auf dem Stack liegt. Die Zurück-GESTE des Systems läuft unverändert
  // über popstate.
  const back = () => {
    setActive(null);
    loadRooms();
    if (depthRef.current >= 2) {
      depthRef.current -= 1;
      skipPopRef.current = true;
      window.history.go(-1);
    }
  };
  const closeOverlay = () => { setActive(null); setOpen(false); setGross(false); consumeMarkers(); };
  /** Klick auf ein Profil (Profilbild/Name mit data-profil) im Chat: IMMER schliessen, dann hin — auch im kleinen
   *  Fenster und wenn das Profil schon offen ist (Nutzer-Feedback 18.11.2026: sonst „passiert nichts", einheitlich). */
  const profilAbfangen = (e: React.MouseEvent) => {
    const el = (e.target as HTMLElement).closest?.("[data-profil]") as HTMLElement | null;
    const ziel = el?.dataset.profil;
    if (!ziel) return;
    e.preventDefault(); e.stopPropagation();
    const mitMarkern = depthRef.current > 0;
    if (mitMarkern) pendingNavRef.current = ziel;
    closeOverlay();
    if (!mitMarkern) navigate(ziel);
  };

  const toggleBlock = () => {
    if (!active || !active.otherId) return;
    const oid = active.otherId;
    if (active.blocked) {
      api.chatUnblock(oid).then(() => {
        setActive((a) => a && { ...a, blocked: false });
        setBlocked((s) => { const n = new Set(s); n.delete(oid); return n; });
        setBlockedUsers((l) => l.filter((x) => x.id !== oid));
      }).catch(() => {});
    } else if (confirm(t("dm.blockConfirm", { name: active.name || "?" }))) {
      api.chatBlock(oid).then(() => {
        setActive((a) => a && { ...a, blocked: true });
        setBlocked((s) => new Set(s).add(oid));
        setBlockedUsers((l) => l.some((x) => x.id === oid) ? l : [...l, { id: oid, display_name: active.name, avatar_url: active.avatar }]);
      }).catch(() => {});
    }
  };

  // Aus der „Blockiert"-Liste unten entblocken (ohne den Chat öffnen zu müssen).
  const unblockUser = (u: DmUser) =>
    api.chatUnblock(u.id).then(() => {
      setBlocked((s) => { const n = new Set(s); n.delete(u.id); return n; });
      setBlockedUsers((l) => l.filter((x) => x.id !== u.id));
    }).catch(() => {});

  // Spot-Chats: aktivste (meiste Nachrichten) zuerst; Suche filtert nach Spotname.
  const spotsSorted = [...allSpots].sort((a, b) => b.messages - a.messages);
  const spotsShown = q.trim()
    ? spotsSorted.filter((s) => passtZu(s.label, q))
    : spotsSorted;
  const joined = new Set(rooms.map((r) => r.scope));               // Spots, in denen man drin ist
  const subscribed = new Set(rooms.filter((r) => r.push).map((r) => r.scope));   // abonniert → Glocke
  // Blockierte DM-Chats gar nicht in „Meine" listen (nur unten in der Blockiert-Liste).
  const visibleRooms = rooms.filter((r) => !(r.kind === "dm" && r.other && blocked.has(r.other.id)));

  const openFedDm = (fid: number) =>
    fedPost<{ user_id: number }>("/api/fed/dm-ziel", { fid }).then((r) => openDm(r.user_id)).catch(() => {});
  const fedRow = (u: { fid: number; display_name: string; avatar_url: string | null }) => (
    <button key={`f${u.fid}`} onClick={() => openFedDm(u.fid)} className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-slate-800">
      <Avatar name={u.display_name} url={u.avatar_url} link={false} size={28} />
      <span className="truncate text-sm text-slate-100">{u.display_name}</span>
    </button>
  );
  const userRow = (u: DmUser) => (
    <button key={`u${u.id}`} onClick={() => openDm(u.id)} className="flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-slate-800">
      <Avatar name={u.display_name} url={u.avatar_url} userId={u.id} link={false} size={28} />
      <span className="truncate text-sm text-slate-100">{u.display_name}</span>
    </button>
  );
  const spotRow = (s: SpotRow) => (
    <button key={s.scope} onClick={() => openScope(s.scope, s.label)} className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-800">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-800"><LocationIcon className="h-5 w-5 text-brand-400" /></span>
      <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-100">{s.label}</span>
      {subscribed.has(s.scope)
        ? <BellIcon className="h-3.5 w-3.5 shrink-0 text-brand-400" />
        : joined.has(s.scope) && <span className="h-2 w-2 shrink-0 rounded-full bg-brand-400" title={t("dm.tabMine")} />}
      <span className="shrink-0 rounded-full bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">{s.messages}</span>
    </button>
  );

  return (
    <>
      <button onClick={() => (open ? closeOverlay() : setOpen(true))} aria-label={t("dm.title")} title={t("dm.title")}
        className="fixed bottom-20 right-4 z-[1490] flex h-12 w-12 items-center justify-center rounded-full bg-brand-500 text-slate-950 shadow-lg transition-colors hover:bg-brand-400 md:bottom-4">
        <ChatBubbleIcon className="h-6 w-6" />
        {unreadTotal > 0 && (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-[1.25rem] items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">{unreadTotal}</span>
        )}
      </button>

      {open && (
        <div
          className={`fixed inset-0 z-[1550] flex flex-col overflow-hidden border-slate-700 bg-slate-900 shadow-2xl ${
            gross ? "" : "md:inset-auto md:bottom-20 md:right-4 md:h-[66vh] md:w-[350px] md:rounded-2xl md:border"}`}
          style={{
            paddingBottom: "env(safe-area-inset-bottom)",
            ...(pos && !gross && window.innerWidth >= 768 ? { right: pos.x, bottom: pos.y, left: "auto", top: "auto" } : {}),
          }}
          onClickCapture={profilAbfangen}
        >
          <div
            className={`flex touch-none items-center gap-2 border-b border-slate-800 bg-slate-950/60 px-3 py-2 ${gross ? "" : "md:cursor-move"}`}
            style={{ paddingTop: "calc(0.5rem + env(safe-area-inset-top))" }}
            onPointerDown={startDrag} onPointerMove={onDrag} onPointerUp={endDrag} onPointerCancel={endDrag}
          >
            {active ? (
              <>
                <button onClick={back} aria-label={t("dm.back")} className="px-1 text-lg text-slate-400 hover:text-slate-200">←</button>
                <Avatar name={active.name} url={active.avatar} userId={active.otherId || null} size={28} />
                <span className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-100">{active.name || "—"}</span>
                {/* „Blockieren" bewusst NICHT hier oben neben dem X (zu leicht versehentlich
                    getroffen, Nutzer-Feedback) — steht jetzt unten bei der Tipp-Zeile. */}
              </>
            ) : (
              // Kein Titel — die Tabs beschriften den Inhalt selbst (spart Höhe im schmalen Popup).
              <div className="flex flex-1 gap-0.5 rounded-lg bg-slate-800 p-0.5 text-xs font-medium">
                <button onClick={() => switchTab("mine")}
                  className={`flex-1 rounded-md px-2 py-1 ${tab === "mine" ? "bg-slate-700 text-slate-100" : "text-slate-400 hover:text-slate-200"}`}>{t("dm.tabMine")}</button>
                <button onClick={() => switchTab("spots")}
                  className={`flex-1 rounded-md px-2 py-1 ${tab === "spots" ? "bg-slate-700 text-slate-100" : "text-slate-400 hover:text-slate-200"}`}>{t("dm.tabSpots")}</button>
                {isAdmin && (
                  <button onClick={() => switchTab("bot")}
                    className={`flex-1 rounded-md px-2 py-1 ${tab === "bot" ? "bg-slate-700 text-slate-100" : "text-slate-400 hover:text-slate-200"}`}>{t("dm.tabBot")}</button>
                )}
              </div>
            )}
            {/* Vollbild umschalten — zwischen den Tabs und dem X, nur Desktop. */}
            <button onClick={() => setGross((g) => !g)}
              aria-label={t(gross ? "dm.shrink" : "dm.fullscreen")} title={t(gross ? "dm.shrink" : "dm.fullscreen")}
              className="hidden text-slate-400 hover:text-slate-200 md:inline-flex">
              {gross ? <MinimizeIcon className="h-4 w-4" /> : <MaximizeIcon className="h-4 w-4" />}
            </button>
            <button onClick={closeOverlay} aria-label="Close" className="text-slate-400 hover:text-slate-200"><CloseIcon className="h-4 w-4" /></button>
          </div>

          {active ? (
            <div className="flex min-h-0 flex-1 flex-col p-3">
              {active.blocked && <p className="mb-2 rounded-lg bg-red-500/10 px-2 py-1 text-xs text-red-300">{t("dm.blockedNote")}</p>}
              <div className="min-h-0 flex-1"><Chat scope={active.scope} fill /></div>
              {active.otherId > 0 && (
                <div className="mt-1 flex justify-end">
                  <button onClick={toggleBlock} className={`text-[11px] ${active.blocked ? "text-emerald-400 hover:text-emerald-300" : "text-slate-500 hover:text-red-400"}`}>
                    {active.blocked ? t("dm.unblock") : t("dm.block")}
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="flex min-h-0 flex-1 flex-col">
              <div className="p-2">
                <input value={q} onChange={(e) => setQ(e.target.value)}
                  placeholder={t("dm.searchAll")}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100" />
              </div>
              {/* Offener Bot-Raum: der Behaelter wird Flex-Spalte, damit dessen Nachrichtenliste eine
                  begrenzte Hoehe bekommt und SELBST scrollt. Ohne das war sie so hoch wie ihr Inhalt,
                  scrollte nie, und `overscroll-contain` auf ihr hielt das Rad trotzdem fest — das
                  Ende des Verlaufs war nicht erreichbar (Jan, 29.09.2026). */}
              <div className={`min-h-0 flex-1 overflow-y-auto overscroll-contain${
                tab === "bot" && botOpen && !q.trim() ? " flex flex-col" : ""}`}>
                {q.trim() ? (
                  // Globale Suche: Personen + Spots kombiniert, egal welcher Tab aktiv ist.
                  <>
                    {(results.length > 0 || fedResults.length > 0) && (
                      <div className="border-b border-slate-800 pb-1">
                        <p className="px-3 py-1 text-[10px] uppercase tracking-wide text-slate-500">{t("dm.searchResults")}</p>
                        {results.map(userRow)}
                        {fedResults.map(fedRow)}
                      </div>
                    )}
                    {fedNetz && fedOhneJa && (
                      <p className="px-3 py-2 text-sm text-slate-400">
                        {ft("dm.youFindRidersOnOther")}
                      </p>
                    )}
                    {spotsShown.length > 0 && (
                      <div className="pb-1">
                        <p className="px-3 py-1 text-[10px] uppercase tracking-wide text-slate-500">{t("chat.allSpots")}</p>
                        {spotsShown.map(spotRow)}
                      </div>
                    )}
                    {results.length === 0 && fedResults.length === 0 && spotsShown.length === 0 && <p className="p-6 text-center text-sm text-slate-400">{t("dm.noResults")}</p>}
                  </>
                ) : tab === "mine" ? (
                  <>
                    {visibleRooms.length === 0 && <p className="p-6 text-center text-sm text-slate-400">{t("dm.empty")}</p>}
                    {visibleRooms.map((r) => (
                      <button key={r.scope} onClick={() => openRoom(r)} className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-800">
                        {r.kind === "dm"
                          ? <Avatar name={r.other?.name} url={r.other?.avatar_url} userId={r.other?.id} link={false} size={36} />
                          : r.kind === "global"
                          ? <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-500/20"><ChatBubbleIcon className="h-5 w-5 text-brand-400" /></span>
                          : r.kind === "team"   // Team-Chat (31.10.2026)
                          ? <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-500/20"><FlagIcon className="h-5 w-5 text-brand-400" /></span>
                          : <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-800"><LocationIcon className="h-5 w-5 text-brand-400" /></span>}
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="truncate text-sm font-medium text-slate-100">{r.other?.name || r.label}</span>
                            <span className="ml-auto flex shrink-0 items-center gap-1">
                              {subscribed.has(r.scope) && <BellIcon className="h-3.5 w-3.5 text-brand-400" />}
                              {r.unread > 0 && <span className="rounded-full bg-red-500 px-1.5 text-[10px] font-bold text-white">{r.unread}</span>}
                            </span>
                          </div>
                          <div className="flex items-center gap-1 truncate text-xs text-slate-400">{r.last_photo && <CameraIcon className="h-3.5 w-3.5 shrink-0" />}<span className="truncate">{r.last_text}</span></div>
                        </div>
                      </button>
                    ))}
                    {/* Blockierte: aus der Liste raus, hier ausklappbar zum Entblocken. */}
                    {blockedUsers.length > 0 && (
                      <div className="border-t border-slate-800 mt-1">
                        <button onClick={() => setShowBlocked((v) => !v)}
                          className="flex w-full items-center gap-1 px-3 py-2 text-left text-xs text-slate-500 hover:text-slate-300">
                          <span>{showBlocked ? "▾" : "▸"}</span>{t("dm.blockedList")} ({blockedUsers.length})
                        </button>
                        {showBlocked && blockedUsers.map((u) => (
                          <div key={u.id} className="flex items-center gap-2 px-3 py-1.5">
                            <Avatar name={u.display_name} url={u.avatar_url} userId={u.id} link={false} size={28} />
                            <span className="min-w-0 flex-1 truncate text-sm text-slate-300">{u.display_name}</span>
                            <button onClick={() => unblockUser(u)} className="shrink-0 text-xs text-emerald-400 hover:text-emerald-300">{t("dm.unblock")}</button>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                ) : tab === "bot" ? (
                  // Audit-Sicht auf den KI-Assistenten: welche Räume, welcher Verlauf. Rein lesend,
                  // bewusst OHNE Eingabefeld — von hier aus soll niemand unter seinem Namen posten.
                  botOpen ? (
                    <div className="flex min-h-0 flex-1 flex-col">
                      <div className="flex items-center gap-2 border-b border-slate-800 px-3 py-2">
                        <button onClick={() => { setBotOpen(null); setBotMsgs(null); }}
                          className="shrink-0 text-slate-400 hover:text-slate-200" aria-label={t("dm.back")}>←</button>
                        {botOpen.other && <Avatar name={botOpen.other.name} url={botOpen.other.avatar_url} userId={botOpen.other.id} size={28} immerLink />}
                        <span className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-100">
                          {botOpen.other?.name || botOpen.label}
                        </span>
                        <span className="shrink-0 text-[11px] text-slate-500">
                          {botOpen.bot_count}/{botOpen.total_count}
                        </span>
                      </div>
                      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto overscroll-contain p-3">
                        {botMsgs === null && <p className="text-center text-sm text-slate-400">…</p>}
                        {botMsgs?.length === 0 && <p className="text-center text-sm text-slate-400">{t("dm.botEmpty")}</p>}
                        {botMsgs?.map((m) => (
                          <div key={m.id} className={m.is_bot ? "flex justify-end" : "flex justify-start"}>
                            <div className={`max-w-[85%] rounded-xl px-2.5 py-1.5 text-sm ${
                              m.is_bot ? "bg-brand-500/20 text-slate-100" : "bg-slate-800 text-slate-200"}`}>
                              <div className="mb-0.5 flex items-center gap-2 text-[11px] text-slate-400">
                                <span className="pf-name truncate font-medium">{m.name}</span>
                                <span className="shrink-0">{m.created_at ? new Date(m.created_at).toLocaleString(uiLocale()) : ""}</span>
                                {m.hidden && <span className="shrink-0 rounded bg-slate-700/60 px-1">{t("adm.chat.hidden")}</span>}
                                {m.read !== undefined && (m.read
                                  ? <span role="img" aria-label={t("chat.read")} title={t("chat.read")} className="shrink-0 text-brand-600 dark:text-brand-300"><DoubleCheckIcon className="h-4 w-4" /></span>
                                  : <span role="img" aria-label={t("chat.sent")} title={t("chat.sent")} className="shrink-0 text-slate-500"><CheckIcon className="h-4 w-4" /></span>)}
                                {m.is_bot && botEdit?.id !== m.id && (
                                  <span className="ml-auto flex shrink-0 items-center gap-1">
                                    <button onClick={() => setBotEdit({ id: m.id, text: m.text })} title={t("chat.edit")} aria-label={t("chat.edit")}
                                      className="rounded p-0.5 text-slate-400 hover:text-brand-600 dark:hover:text-brand-300"><EditIcon className="h-4 w-4" /></button>
                                    <button onClick={() => botLoeschen(m)} title={t("chat.delete")} aria-label={t("chat.delete")}
                                      className="rounded p-0.5 text-slate-400 hover:text-red-400"><TrashIcon className="h-4 w-4" /></button>
                                  </span>
                                )}
                              </div>
                              {botEdit?.id === m.id ? (
                                <div className="space-y-1">
                                  <textarea value={botEdit.text} onChange={(e) => setBotEdit({ id: m.id, text: e.target.value })}
                                    rows={Math.min(14, Math.max(4, botEdit.text.split("\n").length + 1))} autoFocus
                                    className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2 text-sm text-slate-100" />
                                  <div className="flex justify-end gap-2 text-xs">
                                    <button onClick={() => setBotEdit(null)} className="rounded-lg px-2 py-1 text-slate-400 hover:text-slate-200">{t("common.cancel")}</button>
                                    <button onClick={botSpeichern} disabled={!botEdit.text.trim()}
                                      className="rounded-lg bg-brand-500 px-2 py-1 font-medium text-slate-950 hover:bg-brand-400 disabled:opacity-50">{t("common.save")}</button>
                                  </div>
                                </div>
                              ) : m.text && <div className="whitespace-pre-wrap break-words">{m.text}</div>}
                              {m.photos && m.photos.length > 0 && <FotoStapel photos={m.photos} name={m.name} avatarUrl={m.avatar_url} />}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <>
                      {botRooms === null && <p className="p-6 text-center text-sm text-slate-400">…</p>}
                      {botRooms?.length === 0 && <p className="p-6 text-center text-sm text-slate-400">{t("dm.botNone")}</p>}
                      {botRooms?.map((r) => (
                        <button key={r.scope} onClick={() => openBotRoom(r)}
                          className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-slate-800">
                          {r.kind === "dm"
                            ? <Avatar name={r.other?.name} url={r.other?.avatar_url} userId={r.other?.id} link={false} size={36} />
                            : <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-500/20"><ChatBubbleIcon className="h-5 w-5 text-brand-400" /></span>}
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <span className="truncate text-sm font-medium text-slate-100">{r.other?.name || r.label}</span>
                              <span className="ml-auto shrink-0 text-[11px] text-slate-500">{r.bot_count}/{r.total_count}</span>
                            </div>
                            <div className="flex items-center gap-1 truncate text-xs text-slate-400">{r.last_photo && <CameraIcon className="h-3.5 w-3.5 shrink-0" />}<span className="truncate">{r.last_text}</span></div>
                          </div>
                        </button>
                      ))}
                    </>
                  )
                ) : (
                  <>
                    {/* Globaler Community-Chat: fester Eintrag ganz oben — Einstieg & Wieder-Beitritt. */}
                    <button onClick={() => openScope(GLOBAL_SCOPE, t("chat.globalName"))}
                      className="flex w-full items-center gap-2 border-b border-slate-800 px-3 py-2 text-left hover:bg-slate-800">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-500/20"><ChatBubbleIcon className="h-5 w-5 text-brand-400" /></span>
                      <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-100">{t("chat.globalName")}</span>
                      {subscribed.has(GLOBAL_SCOPE)
                        ? <BellIcon className="h-3.5 w-3.5 shrink-0 text-brand-400" />
                        : joined.has(GLOBAL_SCOPE) && <span className="h-2 w-2 shrink-0 rounded-full bg-brand-400" title={t("dm.tabMine")} />}
                    </button>
                    {spotsShown.length === 0 && <p className="p-6 text-center text-sm text-slate-400">{t("chat.noActive")}</p>}
                    {spotsShown.map(spotRow)}
                  </>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}
