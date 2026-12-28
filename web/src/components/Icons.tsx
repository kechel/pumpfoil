// Schlanke Inline-SVG-Icons (keine externe Icon-Lib nötig).
type P = { className?: string };
const base = "w-5 h-5";

export const ShareIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M12 3v13" /><path d="M8 7l4-4 4 4" /><path d="M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6" />
  </svg>
);

// Systemarchitektur: gestapelte Server-Einheiten (Server/Stack/DB).
export const ServerIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="4" width="18" height="7" rx="1.5" />
    <rect x="3" y="13" width="18" height="7" rx="1.5" />
    <path d="M7 7.5h.01" /><path d="M7 16.5h.01" />
  </svg>
);

export const WaveIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M2 12c2 0 2-2 4-2s2 2 4 2 2-2 4-2 2 2 4 2 2-2 4-2" />
    <path d="M2 17c2 0 2-2 4-2s2 2 4 2 2-2 4-2 2 2 4 2 2-2 4-2" />
  </svg>
);

export const SpotsIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M12 21s7-6.5 7-12a7 7 0 1 0-14 0c0 5.5 7 12 7 12z" />
    <circle cx="12" cy="9" r="2.5" />
  </svg>
);

export const HomeIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 11.5 12 4l9 7.5" />
    <path d="M5 10v10h5v-6h4v6h5V10" />
  </svg>
);

export const ShieldIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
    <path d="m9 12 2 2 4-4" />
  </svg>
);

// Nerd-Brille mit Klebeband-Steg (für die Nerd-Analysen).
export const NerdIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="6.5" cy="14" r="3.5" />
    <circle cx="17.5" cy="14" r="3.5" />
    <path d="M10 13c.7-.9 3.3-.9 4 0" />
    <path d="M3.3 12 1.6 10" />
    <path d="M20.7 12 22.4 10" />
    <path d="M12 11.4v3.2" />
  </svg>
);

export const SettingsIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
  </svg>
);

export const ChartIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 3v18h18" />
    <path d="M7 14l4-4 3 3 5-6" />
  </svg>
);

export const CommunityIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
    <circle cx="9" cy="7" r="4" />
    <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
    <path d="M16 3.13a4 4 0 0 1 0 7.75" />
  </svg>
);

// Sessions-Icon: der echte (geglättete) GPS-Track von Session #35 (Illmensee), 180° gedreht —
// sieht aus wie ein Herz mit Knoten. Der GPS-Kritzel am Start/Ende ist durch eine saubere
// Mini-Schlaufe ersetzt, damit es auch bei 16 px lesbar bleibt.
export const SessionsIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    <path d="M9.4 18.6 L11.2 6.3 L13.2 3.6 L16.1 2.5 L18.2 3.1 L19.7 4.8 L20.1 9.1 L16.8 13.8 L9.7 17.3 L10.2 18.4 L10.9 19.6 L10.2 21.3 L8.9 20.9 L8.9 19.2 L10.1 18.0 L10.1 18.1 L9.6 16.1 L4.6 7.9 L3.8 4.7 L5.2 3.9 L7.0 4.6 L9.9 7.9 L11.0 13.5 L10.1 18.6" />
  </svg>
);

// Kachel-Ansicht der Session-Listen (Gegenstueck zu ListIcon): zwei gestapelte Karten.
export const KachelnIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="3" y="4" width="18" height="7" rx="2" /><rect x="3" y="13" width="18" height="7" rx="2" />
  </svg>
);

export const ListIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <line x1="8" y1="6" x2="21" y2="6" /><line x1="8" y1="12" x2="21" y2="12" /><line x1="8" y1="18" x2="21" y2="18" />
    <line x1="3" y1="6" x2="3.01" y2="6" /><line x1="3" y1="12" x2="3.01" y2="12" /><line x1="3" y1="18" x2="3.01" y2="18" />
  </svg>
);

export const WatchIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="6" y="6" width="12" height="12" rx="3" /><path d="M9 6l.5-3h5l.5 3M9 18l.5 3h5l.5-3" />
  </svg>
);

export const LogoutIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><polyline points="16 17 21 12 16 7" /><line x1="21" y1="12" x2="9" y2="12" />
  </svg>
);

/** Trichter: Filter. */
export const FilterIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 5h18l-7 8.5V19l-4 2v-7.5z" />
  </svg>
);

export const ChevronIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polyline points="9 18 15 12 9 6" />
  </svg>
);

const stroke = { fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round" } as const;

// Ort/Spot — schlanke Map-Pin-Variante (für Inline-Labels neben Spotnamen).
export const LocationIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M12 21s7-6.5 7-12a7 7 0 1 0-14 0c0 5.5 7 12 7 12z" />
    <circle cx="12" cy="9" r="2.5" />
  </svg>
);

// Foil (Hydrofoil): Frontflügel + Mast + Stabilisator.
// Setup-Teile fuer die Session-Karten. Bewusst reduziert und untereinander unterscheidbar:
// der Stabilizer ist der kleine Fluegel HINTEN (schmaler als das Frontwing im FoilIcon), der Mast
// ein senkrechter Traeger mit Fussplatte, das Board ein Brett-Umriss von oben.
export const StabIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M4 11c4-2 12-2 16 0-4 1.8-12 1.8-16 0Z" />
    <path d="M12 11v6" />
  </svg>
);

export const MastIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M12 3v14" />
    <path d="M7 20h10" />
    <path d="M9.5 17h5" />
  </svg>
);

export const BoardIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M12 2.5c3 3.5 4.5 7 4.5 10.5 0 4-1.8 7-4.5 8.5-2.7-1.5-4.5-4.5-4.5-8.5C7.5 9.5 9 6 12 2.5Z" />
    <path d="M12 8v8" />
  </svg>
);

// Open Discussions (Jan, 08.11.2026: „ein discussion icon selber zeichnen"): zwei Sprechblasen, die sich ueberlappen —
// links ein Plus, rechts ein Minus: dafuer und dagegen.
export const DiscussionIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M13.5 4.5h6a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-.5v2.5l-3-2.5" />
    <path d="M4.5 8.5h8a2 2 0 0 1 2 2v4.5a2 2 0 0 1-2 2H9l-3.5 3v-3h-1a2 2 0 0 1-2-2v-4.5a2 2 0 0 1 2-2Z" />
    <path d="M8.5 11v4" /><path d="M6.5 13h4" />
    <path d="M15.5 8.5h3" />
  </svg>
);

export const FoilIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M2 7c6-3 14-3 20 0-6 2.5-14 2.5-20 0Z" />
    <path d="M12 7v11" />
    <path d="M8.5 18h7" />
  </svg>
);

// „Sieht nicht nach Pumpfoil aus" — unser Foil, durchgestrichen (Jans Wunsch). Bewusst dasselbe
// Foil wie in FoilIcon plus ein Balken: das liest sich als „nicht diese Sportart" und nicht als
// Verbotszeichen.
export const FoilOffIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M2 7c6-3 14-3 20 0-6 2.5-14 2.5-20 0Z" />
    <path d="M12 7v11" />
    <path d="M8.5 18h7" />
    <path d="M3 21 21 3" />
  </svg>
);

// Trimmen — Schere.
export const ScissorsIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <circle cx="6" cy="6" r="3" />
    <circle cx="6" cy="18" r="3" />
    <line x1="20" y1="4" x2="8.12" y2="15.88" />
    <line x1="14.47" y1="14.48" x2="20" y2="20" />
    <line x1="8.12" y1="8.12" x2="12" y2="12" />
  </svg>
);

// Verknüpfte Konten — Kette/Link.
export const LinkIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M10 13a5 5 0 0 0 7.07 0l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
    <path d="M14 11a5 5 0 0 0-7.07 0l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
  </svg>
);

// Läufe / Runs — Wiederhol-/Rundenpfeile.
export const RunsIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M17 2l4 4-4 4" />
    <path d="M3 11V9a4 4 0 0 1 4-4h14" />
    <path d="M7 22l-4-4 4-4" />
    <path d="M21 13v2a4 4 0 0 1-4 4H3" />
  </svg>
);

// Vergleich — zwei Balken nebeneinander (Sessions/Läufe gegenüberstellen).
export const CompareIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="4" y="9" width="6" height="11" rx="1" />
    <rect x="14" y="4" width="6" height="16" rx="1" />
  </svg>
);

export const HeartIcon = ({ className = base, filled = false }: P & { filled?: boolean }) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke} fill={filled ? "currentColor" : "none"}>
    <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.6 1-1a5.5 5.5 0 0 0 0-7.8z" />
  </svg>
);

// „Neu / What's new" — Funkeln (Sparkles), eigenes SVG (kein Emoji). filled = ausgefüllt.
export const SparklesIcon = ({ className = base, filled = false }: P & { filled?: boolean }) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke} fill={filled ? "currentColor" : "none"}>
    <path d="M11.9 2.4a.5.5 0 0 1 .96 0l1.58 6.14A2 2 0 0 0 15.9 9.9l6.14 1.58a.5.5 0 0 1 0 .96L15.9 14a2 2 0 0 0-1.44 1.44l-1.58 6.14a.5.5 0 0 1-.96 0L10.34 15.5A2 2 0 0 0 8.9 14.06L2.76 12.5a.5.5 0 0 1 0-.96L8.9 9.9a2 2 0 0 0 1.44-1.44z" />
    <path d="M20 3v4M22 5h-4M4 17v2M5 18H3" />
  </svg>
);

// Daumen hoch (Like) — eigenes Material-/Lucide-Stil-SVG, KEIN Emoji. filled = ausgefüllt (aktiv).
export const ThumbUpIcon = ({ className = base, filled = false }: P & { filled?: boolean }) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke} fill={filled ? "currentColor" : "none"}>
    <path d="M7 22V11" />
    <path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H5a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h1.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z" />
  </svg>
);

// Herzfrequenz/Puls — Herz mit EKG-Linie (nicht rot, Likes sind rot).
export const HeartPulseIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.29 1.5 4.04 3 5.5l7 7Z" />
    <path d="M3.2 12h6.3l.5-1 2 4.5 2-7 1.5 3.5h5.3" />
  </svg>
);

// Lesebestaetigung im 1:1: ein Haken = gesendet, zwei = gelesen (wie WhatsApp).
export const DoubleCheckIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M2 12.5l4.5 4.5L16 7.5" />
    <path d="M10.5 16.5l.5.5L20.5 7.5" />
  </svg>
);
export const CameraIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M3 7h3l2-2.5h8L18 7h3v13H3z" />
    <circle cx="12" cy="13" r="3.5" />
  </svg>
);

export const VideoIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="2.5" y="6.5" width="13" height="11" rx="2.5" />
    <path d="M15.5 10.5 21.5 7v10l-6-3.5z" />
  </svg>
);

export const PlayIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="currentColor" stroke="none">
    <path d="M8 5.5v13l11-6.5z" />
  </svg>
);

// Melden / unangemessen — Flagge.
export const FlagIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M5 21V4" />
    <path d="M5 4h11l-2 3 2 3H5" />
  </svg>
);

// Events (06.11.2026, Jan: „ueberall wo wir auf events verweisen auch das event-zeichen"): die Fahne. Eigener Name, damit
// klar bleibt, dass sie fuer Events steht — Teams haben seitdem TeamIcon.
export const EventIcon = FlagIcon;

// Teams: drei Personen (Mitte vorn), Community bleibt bei zweien.
export const TeamIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <circle cx="12" cy="7" r="3" />
    <path d="M6.5 20v-1.5a5.5 5.5 0 0 1 11 0V20" />
    <circle cx="5" cy="9" r="2.2" />
    <path d="M1.5 19v-1a3.5 3.5 0 0 1 4.2-3.4" />
    <circle cx="19" cy="9" r="2.2" />
    <path d="M22.5 19v-1a3.5 3.5 0 0 0-4.2-3.4" />
  </svg>
);

export const MapIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M9 4 3 6.5v13L9 17l6 2.5L21 17V4l-6 2.5L9 4Z" /><line x1="9" y1="4" x2="9" y2="17" /><line x1="15" y1="6.5" x2="15" y2="19.5" />
  </svg>
);

export const UploadIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M12 16V4" /><path d="m7 9 5-5 5 5" /><path d="M5 20h14" />
  </svg>
);

export const TagIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M3 12V4h8l9 9-7 7-9-9Z" /><circle cx="7.5" cy="7.5" r="1.3" />
  </svg>
);

export const LockIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="4.5" y="10.5" width="15" height="10" rx="2" /><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5" />
  </svg>
);

export const InfoIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <circle cx="12" cy="12" r="9.5" /><line x1="12" y1="11" x2="12" y2="16.5" /><line x1="12" y1="7.5" x2="12" y2="7.5" />
  </svg>
);

export const DownloadIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M12 3v12" /><path d="m7 10 5 5 5-5" /><path d="M5 20h14" />
  </svg>
);

export const KeyboardIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="2.5" y="6" width="19" height="12" rx="2" />
    <line x1="7" y1="14.5" x2="17" y2="14.5" />
    <line x1="6" y1="9.5" x2="6" y2="9.5" /><line x1="9.5" y1="9.5" x2="9.5" y2="9.5" />
    <line x1="13" y1="9.5" x2="13" y2="9.5" /><line x1="16.5" y1="9.5" x2="16.5" y2="9.5" />
  </svg>
);

export const WifiOffIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M12 20h.01" />
    <path d="M8.5 16.4a5 5 0 0 1 7 0" />
    <path d="M5 12.9a10 10 0 0 1 5.2-2.7" />
    <path d="M19 12.9a10 10 0 0 0-3.9-2.5" />
    <path d="M22 8.8a16 16 0 0 0-9.6-3.3" />
    <path d="M2 8.8a16 16 0 0 1 4.7-2.8" />
    <line x1="2" y1="2" x2="22" y2="22" />
  </svg>
);

// Chat-Overlay auf dem Desktop: auf Vollbild / zurueck auf das kleine Fenster (29.09.2026).
export const MaximizeIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M15 3h6v6" /><path d="M9 21H3v-6" /><path d="M21 3l-7 7" /><path d="M3 21l7-7" />
  </svg>
);

export const MinimizeIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M4 14h6v6" /><path d="M20 10h-6V4" /><path d="M14 10l7-7" /><path d="M3 21l7-7" />
  </svg>
);

export const CloseIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <line x1="6" y1="6" x2="18" y2="18" /><line x1="18" y1="6" x2="6" y2="18" />
  </svg>
);

export const CheckIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <polyline points="4 12 9 17 20 6" />
  </svg>
);

export const ChatBubbleIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M21 11.5a8.5 8.5 0 0 1-12.3 7.6L3 21l1.9-5.7A8.5 8.5 0 1 1 21 11.5Z" />
  </svg>
);

// Umschlag — Feedback-Widget (klar von der Chat-Sprechblase unterschieden).
export const MailIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="3" y="5" width="18" height="14" rx="2" />
    <path d="m3 7 9 6 9-6" />
  </svg>
);

export const SendIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M22 2 11 13" /><path d="M22 2 15 22l-4-9-9-4 20-7Z" />
  </svg>
);

export const EditIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M4 20h4L19 9l-4-4L4 16v4Z" /><line x1="13.5" y1="6.5" x2="17.5" y2="10.5" />
  </svg>
);

export const TrashIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M4 7h16" /><path d="M9 7V4h6v3" /><path d="M6 7l1 13h10l1-13" /><line x1="10" y1="11" x2="10" y2="17" /><line x1="14" y1="11" x2="14" y2="17" />
  </svg>
);

// Media-Stimmen (24.11.2026): Solo = Kopfhoerer („nur diese Stimme anhoeren"); Stumm nutzt das vorhandene MuteIcon.
export const HeadphonesIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M4 15v-3a8 8 0 0 1 16 0v3" /><rect x="3" y="14" width="4" height="7" rx="1.5" /><rect x="17" y="14" width="4" height="7" rx="1.5" />
  </svg>
);

// Duplizieren (Media-Stimmen, 24.11.2026): zwei versetzte Blaetter wie Material „content_copy".
export const CopyIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2" />
  </svg>
);

export const EyeIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M1.5 12S5 5 12 5s10.5 7 10.5 7-3.5 7-10.5 7S1.5 12 1.5 12Z" /><circle cx="12" cy="12" r="3" />
  </svg>
);

export const EyeOffIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M9.9 5.2A10 10 0 0 1 12 5c7 0 10.5 7 10.5 7a17 17 0 0 1-3.3 4.1M6.2 6.7A17 17 0 0 0 1.5 12S5 19 12 19a10 10 0 0 0 4.1-.9" />
    <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2" /><line x1="3" y1="3" x2="21" y2="21" />
  </svg>
);

export const MuteIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M4 9v6h4l5 4V5L8 9H4Z" /><line x1="16" y1="9" x2="22" y2="15" /><line x1="22" y1="9" x2="16" y2="15" />
  </svg>
);

export const StarIcon = ({ className = base, filled = false }: P & { filled?: boolean }) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke} fill={filled ? "currentColor" : "none"}>
    <path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8L3.5 9.7l5.9-.9L12 3.5Z" />
  </svg>
);

export const TimerIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <circle cx="12" cy="13" r="8" /><line x1="12" y1="13" x2="12" y2="9" /><line x1="9" y1="2.5" x2="15" y2="2.5" /><line x1="12" y1="2.5" x2="12" y2="5" />
  </svg>
);

// Glocke (Push-Abo an).
export const BellIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M6 9a6 6 0 0 1 12 0c0 5 2 6 2 6H4s2-1 2-6Z" />
    <path d="M10.5 19a1.8 1.8 0 0 0 3 0" />
  </svg>
);

// Glocke durchgestrichen (Push-Abo aus).
export const BellOffIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M6 9a6 6 0 0 1 9.3-5" />
    <path d="M18 13c0 2 2 2 2 2H8" />
    <path d="M10.5 19a1.8 1.8 0 0 0 3 0" />
    <line x1="3" y1="3" x2="21" y2="21" />
  </svg>
);

// Taschenrechner (Foil-Rechner).
export const CalculatorIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="5" y="2.5" width="14" height="19" rx="2.5" />
    <rect x="8" y="5.5" width="8" height="3" rx="0.6" />
    <line x1="9" y1="12.5" x2="9" y2="12.5" />
    <line x1="12" y1="12.5" x2="12" y2="12.5" />
    <line x1="15" y1="12.5" x2="15" y2="12.5" />
    <line x1="9" y1="15.5" x2="9" y2="15.5" />
    <line x1="12" y1="15.5" x2="12" y2="15.5" />
    <line x1="15" y1="15.5" x2="15" y2="15.5" />
    <line x1="9" y1="18.5" x2="9" y2="18.5" />
    <line x1="12" y1="18.5" x2="12" y2="18.5" />
    <line x1="15" y1="18.5" x2="15" y2="18.5" />
  </svg>
);

// Unecht / zweifelhaft (fake) — Warndreieck.
export const FakeIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M12 3 2 20h20L12 3Z" />
    <path d="M12 10v4" />
    <path d="M12 17h.01" />
  </svg>
);

// Instagram — abgerundetes Quadrat + Linse + Blitz-Punkt (fill=currentColor für Tint-Nutzung).
export const InstagramIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="2" width="20" height="20" rx="5" />
    <circle cx="12" cy="12" r="4" />
    <circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none" />
  </svg>
);

// TikTok — Note (fill=currentColor).
export const TikTokIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M16.5 3c.3 2.2 1.5 3.7 3.6 4v2.5c-1.3.1-2.5-.2-3.6-.9v5.9c0 3.3-2.4 5.5-5.4 5.5A5.2 5.2 0 0 1 6 14.9c0-3.2 3-5.6 6.3-4.8v2.7a2.3 2.3 0 0 0-1-.2 2.5 2.5 0 0 0 .1 5c1.4 0 2.5-1.1 2.5-2.7V3h2.6Z" />
  </svg>
);

// Chat: auf eine Nachricht antworten (Pfeil zurueck, wie in Messengern).
export const ReplyIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M9 14L4 9l5-5" />
    <path d="M4 9h10a6 6 0 0 1 6 6v5" />
  </svg>
);

// ---- Performance (20.11.2026, Jan: „passende schicke eigene icons … das ist viel zu textlastig") ----------------------
// Fliegende 100 m: Tempo-Striche + Pfeil ueber einer Messlatte (Strecke fest, Tempo zaehlt).
export const Sprint100Icon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M2 8h5" /><path d="M3.5 12h4" />
    <path d="M10 10h11" /><path d="M17.5 6.5 21 10l-3.5 3.5" />
    <path d="M3 19h18" /><path d="M3 17v2" /><path d="M12 17.5V19" /><path d="M21 17v2" />
  </svg>
);
// Fliegende Minute: Tacho mit Nadel (Tempo ueber eine feste Zeit). Wie im Entwurf eines Fahrers (19.11.2026) — die
// Stoppuhr stand dort fuer die Zeit auf dem Foil und haette hier verwechselt werden koennen.
export const SprintMinuteIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M3.5 17.5a8.5 8.5 0 1 1 17 0" /><path d="M12 17.5l4.2-4.8" /><circle cx="12" cy="17.5" r="1.2" />
    <path d="M6.6 11.6l1 1" /><path d="M12 9v1.4" /><path d="M17.4 11.6l-1 1" /><path d="M3.5 20.5h17" />
  </svg>
);
// Laengster Lauf: geschwungene Spur vom Start (Punkt) zum Ziel (Fahne).
export const LongestRunIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <circle cx="4" cy="19" r="1.8" />
    <path d="M5.8 18.4C10 17 7 12.5 11 11.2s5.5 1.3 8.2-2.2" />
    <path d="M18.5 9V3" /><path d="M18.5 3h3.5l-1 1.6 1 1.6h-3.5" />
  </svg>
);
// Zeit auf dem Foil (Tag): Foil in der Seitenansicht (Brett flach, Mast hinten, Frontfluegel vorne, Stab hinten —
// Memory foil-zeichnen-seitenansicht) mit einer Uhr daneben.
export const FoilTimeIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M1.5 6.5h11.5" /><path d="M10.5 6.5v9" /><path d="M2.5 15.5h10" />
    <path d="M2 14.5c1.2-.9 3.3-.9 4.5 0" /><path d="M11.5 14.7h2" />
    <circle cx="18.5" cy="16.5" r="4" /><path d="M18.5 14.6v1.9l1.3.9" />
  </svg>
);
// Gewertete Tage: Kalenderblatt mit Haken.
export const CalendarCheckIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="3.5" y="5" width="17" height="15.5" rx="2" /><path d="M3.5 10h17" /><path d="M8 3v4" /><path d="M16 3v4" />
    <path d="m9 15 2 2 4-4" />
  </svg>
);
// Besser als: Balken mit Pfeil nach oben (Anteil geschlagener Fahrer).
export const BeatIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M4 20v-5" /><path d="M9.5 20v-8" /><path d="M15 20v-4" />
    <path d="M13 8.5 17.5 4 22 8.5" /><path d="M17.5 4v10" />
  </svg>
);
// Siege: Pokal.
export const TrophyIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M7 4h10v5a5 5 0 0 1-10 0V4Z" /><path d="M7 6H4.5a2.5 2.5 0 0 0 2.6 4" /><path d="M17 6h2.5a2.5 2.5 0 0 1-2.6 4" />
    <path d="M12 14v3.5" /><path d="M8.5 20.5h7" /><path d="M9.5 20.5 10 17.5h4l.5 3" />
  </svg>
);
// Saison-Pokal (Gesamtwertung): breiter Becher mit Stern, Griffe, Sockel — anders als TrophyIcon (Siege),
// damit Saison und Tagessiege nicht verwechselt werden. Idee aus dem Saison-Entwurf eines Nutzers (Pokal + Stern).
export const SeasonCupIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M6 3.5h12v4.5a6 6 0 0 1-12 0V3.5Z" /><path d="M6 5.5H3.5v1a3.5 3.5 0 0 0 3.2 3.5" /><path d="M18 5.5h2.5v1a3.5 3.5 0 0 1-3.2 3.5" />
    <path d="m12 5.4.9 1.8 2 .3-1.45 1.4.35 2-1.8-.95-1.8.95.35-2L9.1 7.5l2-.3.9-1.8Z" />
    <path d="M12 14v3" /><path d="M8 17h8l1 3.5H7L8 17Z" />
  </svg>
);
// Performance › Verlauf (Jan 20.11.2026): Kopf-Icons der drei Karten.
// Platz je Tag: Achsen + Linie mit Punkten, darueber ein Band (der gruene Bereich im Diagramm).
export const PlaceLineIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M3.5 3.5v17h17" /><path d="M7 15l4-5 3.5 3 5-6" />
    <circle cx="7" cy="15" r="1.3" /><circle cx="11" cy="10" r="1.3" /><circle cx="14.5" cy="13" r="1.3" /><circle cx="19.5" cy="7" r="1.3" />
  </svg>
);
// Platzierung je Tag: Raster aus Zellen, unterschiedlich gefuellt wie die Heatmap.
export const PlacingGridIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <rect x="3" y="3" width="5" height="5" rx="1.2" /><rect x="9.5" y="3" width="5" height="5" rx="1.2" fill="currentColor" />
    <rect x="16" y="3" width="5" height="5" rx="1.2" /><rect x="3" y="9.5" width="5" height="5" rx="1.2" fill="currentColor" />
    <rect x="9.5" y="9.5" width="5" height="5" rx="1.2" /><rect x="16" y="9.5" width="5" height="5" rx="1.2" fill="currentColor" />
    <rect x="3" y="16" width="5" height="5" rx="1.2" /><rect x="9.5" y="16" width="5" height="5" rx="1.2" />
    <rect x="16" y="16" width="5" height="5" rx="1.2" fill="currentColor" />
  </svg>
);
// Tagesschnitt: Zickzack-Kurve, durchgezogen von einer gestrichelten Mittellinie (der Durchschnitt).
export const DailyAverageIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M3 12h18" strokeDasharray="2.2 2.2" /><path d="M3 15.5l3.5-6 3.5 7 3.5-9 3.5 7.5 4-4" />
  </svg>
);
// Podium (Top 3): drei Stufen, die mittlere am hoechsten.
export const PodiumIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M2.5 20.5V14h6v6.5" /><path d="M8.5 20.5V8h7v12.5" /><path d="M15.5 20.5V16h6v4.5" /><path d="M1.5 20.5h21" />
    <path d="m12 2.8.8 1.6 1.7.3-1.2 1.2.3 1.7-1.6-.8-1.6.8.3-1.7-1.2-1.2 1.7-.3.8-1.6Z" />
  </svg>
);
// Top 10: Medaille am Band.
export const MedalIcon = ({ className = base }: P) => (
  <svg className={className} viewBox="0 0 24 24" {...stroke}>
    <path d="M8 2.5 10.5 9" /><path d="M16 2.5 13.5 9" /><path d="M6.5 2.5h3" /><path d="M14.5 2.5h3" />
    <circle cx="12" cy="15" r="6" /><path d="m12 12 .9 1.9 2 .3-1.5 1.4.4 2-1.8-1-1.8 1 .4-2-1.5-1.4 2-.3L12 12Z" />
  </svg>
);
