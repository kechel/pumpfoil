import { WertungsklasseCard } from "../components/WertungsklasseWahl";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { AppStoreBadge, PlayBadge } from "../components/StoreBadge";
import { api, clearToken, SocialChannelState } from "../lib/api";
import { Card, Button, Avatar, NewBadge } from "../components/ui";
import { Link } from "react-router-dom";
import { SettingsIcon, WatchIcon, ChevronIcon, FoilIcon, CalculatorIcon, UploadIcon, CheckIcon, CommunityIcon, TeamIcon } from "../components/Icons";
import { useI18n, useT } from "../i18n";
import { APP_BUILD } from "../buildInfo";
import { fmtDate, uiLocale } from "../lib/time";
import { LanguageSelect } from "../components/LanguageSelect";
import { Reiterleiste, useReiter } from "../components/Reiter";
import { LandWahl } from "../components/LandWahl";
import { ThemeSelect } from "../components/ThemeSelect";
import { FontScaleSelect } from "../components/FontScaleSelect";
import { PumpUnitSelect } from "../components/PumpUnitSelect";
import { InstallPwa } from "../components/InstallPwa";
import { PlatformSubline } from "../components/SupportedPlatforms";
import { MyFoilsSubline, MySportsSubline } from "../components/MyFoilsSubline";
import { NotificationsToggle } from "../components/NotificationsToggle";
import { ZonesCard } from "../components/ZonesCard";
import { PublicProfileCard } from "../components/PublicProfileCard";
import { useFedAktiv, useFedEvents } from "../federation/fed";   // Federation
import { useFt } from "../federation/i18n";   // Federation
import { NameVerfuegbar, NamensKonflikt } from "../federation/NameVerfuegbar";
const FedEinstellungen = lazy(() => import("../federation/FedEinstellungen"));

// Die vier Kacheln der Uebersicht auch als Reiter (Jan, 04.11.2026), eingebettet. Nachgeladen, damit die Einstellungen
// nicht das Gewicht aller vier Seiten mitschleppen.
const KontenTeil = lazy(() => import("./LinkedAccounts"));
const FreundeTeil = lazy(() => import("./Friends"));
// MCP-Zugaenge unter Konto, kein eigener Reiter (22.11.2026, vorher Reiter unter Uhr & Konten).
const McpTeil = lazy(() => import("./LinkedAccounts").then((m) => ({ default: m.McpCard })));
const TeamTeil = lazy(() => import("./Teams"));
const AusruestungTeil = lazy(() => import("./Foils"));
const SportartenTeil = lazy(() => import("./Foils").then((m) => ({ default: m.SportartenTeil })));

export default function Settings() {
  const { t } = useI18n();
  const fedAktiv = useFedAktiv();   // Federation
  const fedNetz = useFedEvents();   // Netz ruht (FED_EVENTS_NETZ=0): kein Hinweis unter Privatsphaere, der Reiter bleibt
  const ft = useFt();   // Federation-Woerterbuch
  const [ptab, setPtab] = useReiter("profil", ["uebersicht", "ich", "konten", "freunde", "team", "sportarten", "ausruestung", "fahren", "privat", "darstellung", "konto", "federation"], "uebersicht");
  const [name, setName] = useState("");
  const [gespeicherterName, setGespeicherterName] = useState("");   // fuer den Verfuegbarkeits-Kreisel (Federation)
  const [email, setEmail] = useState("");
  const [avatar, setAvatar] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [avatarBusy, setAvatarBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const [pwCur, setPwCur] = useState("");
  const [pwNew, setPwNew] = useState("");
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [pwBusy, setPwBusy] = useState(false);
  const [homespot, setHomespot] = useState("");
  const [land, setLand] = useState("");
  const [spots, setSpots] = useState<string[]>([]);
  const [weight, setWeight] = useState("");
  const [wrist, setWrist] = useState("");
  const [stance, setStance] = useState("");
  const [savedToast, setSavedToast] = useState(false);
  const [watchUpdate, setWatchUpdate] = useState<{ version: string; platform: string; label: string; model: string } | null>(null);

  useEffect(() => {
    api.getSettings().then((s) => {
      setHomespot((s.homespot as string) ?? "");
      setLand((s.land as string) ?? "");
      setWeight(s.weight_kg ? String(s.weight_kg) : "");
      setWrist((s.watch_wrist as string) ?? "");
      setStance((s.stance as string) ?? "");
    }).catch(() => {});
    // Uhr-Update-Hinweis direkt am Button, ohne erst in die Geräteliste zu klicken.
    // Nur für Garmin (Sideload-.prg). Zeigen NUR, wenn KEINE der verbundenen Garmin-Uhren
    // bereits die neueste Version hat — sobald eine aktuell ist, war das Update erfolgreich
    // (alte Test-/Re-Pairing-Tokens sollen nicht mehr nerven). Wear/Apple: eigene Stores.
    api.myDevices().then((ds) => {
      const garmins = ds.filter((x) => x.platform === "garmin" && !x.revoked_at);
      const anyCurrent = garmins.some((x) => x.app_version && !x.update_available);
      const outdated = garmins.find((x) => x.update_available);
      if (!anyCurrent && outdated) {
        setWatchUpdate({ version: outdated.latest_version ?? "", platform: outdated.platform ?? "", label: outdated.label ?? "", model: outdated.model ?? "" });
      }
    }).catch(() => {});
  }, []);
  // Spotliste (Homespot-Auswahl) erst, wenn der Reiter „Ich" offen ist (03.11.2026) — die Uebersicht braucht sie nicht.
  useEffect(() => {
    if (ptab !== "ich" || spots.length) return;
    api.communitySpots().then((s) => setSpots(s.all)).catch(() => {});
  }, [ptab]);   // eslint-disable-line react-hooks/exhaustive-deps
  const platformLabel = (p: string) => (p ? p.charAt(0).toUpperCase() + p.slice(1) : "");
  // Suchfeld nur vorbelegen, wenn das Label ein echtes Modell ist (nicht das
  // generische „Garmin"/„Wear"/„Apple", das die Uhr beim Pairing meldet).
  function watchModelQuery(label: string, platform: string): string {
    const l = (label || "").trim();
    const generic = ["garmin", "wear", "apple", "watch", ""].includes(l.toLowerCase()) || l.toLowerCase() === platform.toLowerCase();
    return generic ? "" : `&dl=${encodeURIComponent(l)}`;
  }
  // Kurze, server-bestätigte „Gespeichert"-Rückmeldung (Profil speichert alles sofort ohne Button).
  const savedTimer = useRef<number | undefined>(undefined);
  function flashSaved() {
    setSavedToast(true);
    if (savedTimer.current) clearTimeout(savedTimer.current);
    savedTimer.current = window.setTimeout(() => setSavedToast(false), 1600);
  }
  function saveLand(v: string) {
    setLand(v);
    api.saveSettings({ land: v }).then(flashSaved).catch(() => {});
  }
  function saveHomespot(v: string) {
    setHomespot(v);
    api.saveSettings({ homespot: v }).then(flashSaved).catch(() => {});
  }
  function saveWrist(v: string) {
    setWrist(v);
    api.saveSettings({ watch_wrist: v }).then(flashSaved).catch(() => {});
  }
  function saveStance(v: string) {
    setStance(v);
    api.saveSettings({ stance: v }).then(flashSaved).catch(() => {});
  }
  function saveWeight() {
    api.saveSettings({ weight_kg: Number(weight) || 0 }).then(flashSaved).catch(() => {});
  }
  function changePw() {
    setPwMsg(null);
    if (pwNew.length < 8) { setPwMsg({ ok: false, text: t("profile.pwMin") }); return; }
    setPwBusy(true);
    api.changePassword(pwCur, pwNew)
      .then(() => { setPwMsg({ ok: true, text: t("profile.pwChanged") }); setPwCur(""); setPwNew(""); })
      .catch((e) => setPwMsg({ ok: false, text: String(e).includes("400") ? t("profile.pwWrong") : t("profile.error") }))
      .finally(() => setPwBusy(false));
  }

  useEffect(() => {
    api.getProfile().then((p) => { setName(p.display_name || ""); setGespeicherterName(p.display_name || ""); setEmail(p.email); setAvatar(p.avatar_url); }).catch(() => {});
  }, []);

  function pickAvatar(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (!f) return;
    setAvatarBusy(true);
    api.uploadAvatar(f)
      .then((p) => { setAvatar(p.avatar_url); window.dispatchEvent(new CustomEvent("foil:profile", { detail: p })); })
      .catch((x) => alert(t("profile.uploadFail") + x))
      .finally(() => { setAvatarBusy(false); if (fileRef.current) fileRef.current.value = ""; });
  }

  // Profilbild entfernen (06.12.2026, Jan: „profilbilder muss man loeschen koennen")
  function removeAvatar() {
    setAvatarBusy(true);
    api.deleteAvatar()
      .then((p) => { setAvatar(p.avatar_url); window.dispatchEvent(new CustomEvent("foil:profile", { detail: p })); })
      .catch((x) => alert(t("profile.error") + " " + x))
      .finally(() => setAvatarBusy(false));
  }

  async function save() {
    setErr(null);
    setSaved(false);
    setBusy(true);
    try {
      const p = await api.updateProfile(name.trim());
      setSaved(true);
      setGespeicherterName(p.display_name || name.trim());
      window.dispatchEvent(new CustomEvent("foil:profile", { detail: p }));
    } catch (e) {
      const s = String(e);
      setErr(s.includes("bereits") ? t("profile.nameTaken") : s.includes("2–40") ? t("profile.nameLen") : t("profile.saveError"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="w-full">
      {savedToast && (
        <div className="pointer-events-none fixed inset-x-0 bottom-24 z-[2000] flex justify-center md:bottom-8">
          <span className="rounded-full bg-emerald-600 px-4 py-2 text-sm font-medium text-white shadow-lg">✓ {t("profile.saved")}</span>
        </div>
      )}
      <div className="mb-5 flex items-center gap-2">
        <SettingsIcon className="h-6 w-6 text-brand-400" />
        <h2 className="text-xl font-bold">{t("nav.settings")}</h2>
      </div>

      {/* Reiter ganz oben (Jan, 02.11.2026); Kacheln und Sprache sind der erste Reiter „Übersicht". Gruppen danach: wer ich
          bin, wie ich fahre/ausgewertet werde, was andere sehen, wie die Seite aussieht und meldet, Konto. Der Reiter wird
          nicht gemerkt: wer die Seite oeffnet, landet immer bei der Sprache (s. unten). */}
      <Reiterleiste reiter={[
        { id: "uebersicht", label: t("tab.overview") },
        // „Ich" an zweiter Stelle (Jan, 11.11.2026)
        { id: "ich", label: t("ptab.me") },
        { id: "konten", label: t("ptab.watches") },
        { id: "freunde", label: t("friends.title") },
        { id: "team", label: t("tab.team") },
        // Sportarten eine Ebene hoeher, vorher Unterreiter von Ausruestung (Jan, 05.11.2026).
        { id: "sportarten", label: t("mySpots.sports") },
        { id: "ausruestung", label: t("gear.title") },
        { id: "fahren", label: t("ptab.riding") },
        { id: "privat", label: t("ptab.privacy") },
        { id: "darstellung", label: t("ptab.display") },
        { id: "konto", label: t("ptab.account") },
        // Federation: Stufen je Partner-Instanz, Backup/Umzug — nur wenn die Instanz verbunden ist
        ...(fedAktiv ? [{ id: "federation", label: "Federation" }] : []),
      ]} aktiv={ptab} onWahl={setPtab} unter={ptab === "konten" || ptab === "ausruestung"} />
      {ptab === "federation" && fedAktiv && (
        <Suspense fallback={<p className="text-sm text-slate-400">{t("common.loading")}</p>}>
          {/* Stufen-Erklaerung seit 01.12.2026 als Reiter in FedEinstellungen */}
          <FedEinstellungen />
        </Suspense>
      )}
      {["konten", "freunde", "team", "sportarten", "ausruestung"].includes(ptab) && (
        <Suspense fallback={<p className="text-sm text-slate-400">{t("common.loading")}</p>}>
          {ptab === "konten" && <KontenTeil eingebettet />}
          {ptab === "freunde" && <FreundeTeil eingebettet />}
          {ptab === "team" && <TeamTeil eingebettet />}
          {ptab === "sportarten" && <SportartenTeil />}
          {ptab === "ausruestung" && <AusruestungTeil eingebettet />}
        </Suspense>
      )}
      {ptab === "uebersicht" && <>
      {/* Sprache GANZ OBEN, als Allererstes im Reiter Uebersicht, noch vor den Kacheln (Jan, 02.11.2026; davor seit
          13.09.2026 unter den Knoepfen). Sie stand vorher weit unten zwischen Homespot und Pump-Einheit — wer die
          Seite in einer Sprache vor sich hat, die er nicht liest, muss aber genau hier als
          Erstes fuendig werden und nicht erst scrollen. Dieselbe Ueberlegung wie im
          Einrichtungs-Assistenten, wo die Sprache Schritt 1 ist. */}
      <Card className="mb-4 p-5">
        {/* Kein Erklaersatz darunter (Vorgabe Jan, 13.09.2026): „Sprache der Oberflaeche."
            sagte nichts, was die Ueberschrift „Sprache" ueber einer Liste von Sprachen nicht
            schon sagt. `mb-3` wandert deshalb an die Ueberschrift. */}
        <h3 className="mb-3 font-semibold">{t("lang.label")}</h3>
        <LanguageSelect />
      </Card>

      {/* Kacheln zweispaltig, sobald der Platz reicht (Jan, 02.11.2026). */}
      <div className="grid gap-x-4 lg:grid-cols-2">
      {/* Uhr und verknuepfte Konten als EIN Knopf zur gemeinsamen Ansicht /konten (Jan, 02.11.2026). Steht ein Uhr-Update an,
          fuehrt er direkt zum Download. */}
      <Link
        to={watchUpdate ? `/account?tab=app${watchModelQuery(watchUpdate.model || watchUpdate.label, watchUpdate.platform)}` : "/einstellungen?tab=konten"}
        replace={!watchUpdate}
        className={`mb-4 flex items-center justify-between rounded-2xl border bg-slate-900/60 p-4 hover:bg-slate-900 ${watchUpdate ? "border-amber-500/50 hover:border-amber-500" : "border-slate-800 hover:border-slate-700"}`}
      >
        <span className="flex items-center gap-3">
          <WatchIcon className="h-6 w-6 text-brand-400" />
          <span className="min-w-0">
            <span className="block font-medium text-slate-100">{t("tab.watchAccounts")}</span>
            {watchUpdate && (
              <span className="block text-xs font-semibold text-amber-400">
                {t("settings.watchUpdate", { platform: platformLabel(watchUpdate.platform), version: watchUpdate.version })}
              </span>
            )}
            <PlatformSubline kind="watch" />
            <PlatformSubline kind="account" />
          </span>
        </span>
        <ChevronIcon className="h-5 w-5 text-slate-400" />
      </Link>

      <FreundeKarte />
      <TeamKarte />

      <Link replace
        to="/einstellungen?tab=ausruestung"
        className="mb-4 flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-4 hover:border-slate-700 hover:bg-slate-900"
      >
        <span className="flex items-center gap-3">
          <FoilIcon className="h-6 w-6 text-brand-400" />
          <span className="min-w-0">
            <span className="block font-medium text-slate-100">{t("gear.title")}</span>
            <MySportsSubline />
            <MyFoilsSubline />
          </span>
        </span>
        <ChevronIcon className="h-5 w-5 text-slate-400" />
      </Link>

      <Link
        to="/import"
        className="mb-4 flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-4 hover:border-slate-700 hover:bg-slate-900"
      >
        <span className="flex items-center gap-3">
          <UploadIcon className="h-6 w-6 text-brand-400" />
          <span className="font-medium text-slate-100">{t("import.title")}</span>
        </span>
        <ChevronIcon className="h-5 w-5 text-slate-400" />
      </Link>

      <Link
        to="/foil-rechner"
        className="mb-4 flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-4 hover:border-slate-700 hover:bg-slate-900"
      >
        <span className="flex items-center gap-3">
          <CalculatorIcon className="h-6 w-6 text-brand-400" />
          <span className="font-medium text-slate-100">{t("profile.calculator")}</span>
        </span>
        <ChevronIcon className="h-5 w-5 text-slate-400" />
      </Link>
      </div>

      <InstallPwa className="mb-4 md:hidden" />


      </>}
      {ptab === "ich" && <div className="[&>*:first-child]:mt-0">
      <Card className="mb-4 p-5">
        <h3 className="mb-1 font-semibold">{t("profile.avatar")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.avatarHint")}</p>
        <div className="flex items-center gap-4">
          <Avatar name={name} url={avatar} size={64} />
          <div>
            <Button variant="ghost" onClick={() => fileRef.current?.click()} disabled={avatarBusy}>
              {avatarBusy ? "…" : avatar ? t("profile.changeImg") : t("profile.uploadImg")}
            </Button>
            {avatar && (
              <Button variant="ghost" onClick={removeAvatar} disabled={avatarBusy} className="ml-2">{t("profile.removeImg")}</Button>
            )}
            <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={pickAvatar} />
            <p className="mt-2 text-xs text-slate-400">{t("profile.imgHint")}</p>
          </div>
        </div>
      </Card>

      <Card className="p-5">
        <h3 className="mb-1 font-semibold">{t("profile.displayName")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.displayNameHint")}</p>
        <div className="flex gap-2">
          {/* min-w-0: sonst drückt die intrinsische Input-Mindestbreite den Button mobil
              aus dem Bildschirm. Button mobil nur Häkchen, Label ab sm:. */}
          <input
            value={name}
            onChange={(e) => { setName(e.target.value); setSaved(false); }}
            maxLength={40}
            placeholder={t("profile.namePlaceholder")}
            className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          />
          <Button onClick={save} disabled={busy} className="shrink-0">
            {busy ? "…" : <><CheckIcon className="h-4 w-4 sm:hidden" /><span className="hidden sm:inline">{t("common.save")}</span></>}
          </Button>
        </div>
        {!saved && <NameVerfuegbar name={name} eigener={gespeicherterName} />}
        <NamensKonflikt name={gespeicherterName} />
        {saved && <p className="mt-2 text-xs text-emerald-700 dark:text-emerald-400">{t("profile.saved")}</p>}
        {err && <p className="mt-2 text-xs text-red-400">{err}</p>}
        {email && <p className="mt-4 text-xs text-slate-400">{t("profile.loggedInAs", { email })}</p>}
      </Card>

      {/* Nationalitaet (Jan, 02.11.2026): freiwillig, als Flagge in Bestenlisten und ihren Teilen-Bildern. Laendernamen in der
          Sprache der Oberflaeche (Intl.DisplayNames), Flaggen als eigene SVG (lib/laender.ts). */}
      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("profile.land")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.landHint")}</p>
        <LandWahl land={land} onChange={saveLand} />
      </Card>

      {/* Wertungsklasse (Jan, 10.11.2026): freiwillig, nur fuer den Filter in Event-Bestenlisten. Selbst gewaehlt, nie geprueft. */}
      <WertungsklasseCard onSaved={flashSaved} />

      {/* Direkt unter dem Anzeigenamen (Jan, 30.08.) — beides ist "wer bin ich hier". */}
      <SocialChannelCard />

      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("profile.weight")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.weightHint")}</p>
        <div className="flex items-center gap-2">
          <input
            type="number" min={0} max={300} value={weight}
            onChange={(e) => setWeight(e.target.value)} onBlur={saveWeight}
            placeholder="—"
            className="w-28 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
          />
          <span className="text-sm text-slate-400">kg</span>
        </div>
        <GewichtExtras />
      </Card>

      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("profile.homespot")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.homespotHint")}</p>
        <select
          value={homespot}
          onChange={(e) => saveHomespot(e.target.value)}
          className="w-full max-w-sm rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
        >
          <option value="">{t("profile.homespotAuto")}</option>
          {spots.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </Card>
      </div>}
      {ptab === "fahren" && <div className="[&>*:first-child]:mt-0">
      {/* Reihenfolge (Jan, 02.11.2026): zuerst Erkennungs-Empfindlichkeit, dann Pump-Kadenz. */}
      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("foilsens.label")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("foilsens.hint")}</p>
        <FoilSensitivitySelect onSaved={flashSaved} />
      </Card>

      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("pumpunit.label")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("pumpunit.hint")}</p>
        <PumpUnitSelect />
      </Card>

      {/* Handgelenk + Stance (10.10.2026, docs/GROUND-TRUTH.md §4): zusammen = Uhr an der vorderen
          oder hinteren Hand, der Haupt-Stoerfaktor der Pump-Erkennung. Privat, aendert nichts. */}
      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("profile.ridingTitle")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.ridingHint")}</p>
        <div className="flex flex-wrap gap-4">
          <label className="text-sm text-slate-300">
            <span className="mb-1 block">{t("profile.wrist")}</span>
            <select value={wrist} onChange={(e) => saveWrist(e.target.value)}
              className="w-48 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100">
              <option value="">{t("profile.notSet")}</option>
              <option value="left">{t("profile.wristLeft")}</option>
              <option value="right">{t("profile.wristRight")}</option>
            </select>
          </label>
          <label className="text-sm text-slate-300">
            <span className="mb-1 block">{t("profile.stance")}</span>
            <select value={stance} onChange={(e) => saveStance(e.target.value)}
              className="w-60 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100">
              <option value="">{t("profile.notSet")}</option>
              <option value="regular">{t("profile.stanceRegular")}</option>
              <option value="goofy">{t("profile.stanceGoofy")}</option>
            </select>
          </label>
        </div>
        {wrist && stance && (
          <p className="mt-3 text-sm text-slate-300">
            {(wrist === "left") === (stance === "regular") ? t("profile.handFront") : t("profile.handBack")}
          </p>
        )}
      </Card>

      {/* Puls-Zonen: eine Quelle für Uhr-Grafiken UND Web — die Uhren können sie nicht überall
          selbst lesen (Wear OS/watchOS haben keine API dafür). */}
      <ZonesCard art="hr" />
      <ZonesCard art="speed" />



      {/* Handy-Recorder: kein Beta mehr (funktioniert, erste echte Sessions laufen) — Karte
          für alle sichtbar; sie erklärt nur den Weg über die nativen Apps. */}
      <Card className="mt-4 p-5">
          <h3 className="mb-1 font-semibold">
            {t("phonerec.label")}
          </h3>
          <p className="mb-2 text-sm text-slate-300">{t("phonerec.sub")}</p>
          <p className="rounded-lg bg-amber-500/10 px-3 py-2 text-sm text-amber-700 dark:text-amber-300">{t("phonerec.pwaNote")}</p>
          {/* Links zu den nativen Apps (Icons wie auf der öffentlichen Startseite) — nur in der PWA sichtbar. */}
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <PlayBadge height="h-11" />
            <AppStoreBadge height="h-11" />
          </div>
      </Card>
      </div>}
      {ptab === "privat" && <div className="[&>*:first-child]:mt-0">
      {/* Federation (Jan 14.11.2026): Weg zu Zustimmung, Freigaben und „Meine Daten" (06.12.2026: ohne
          „Backup", das es dort nicht mehr gibt; Text aus dem Federation-Woerterbuch) */}
      {fedAktiv && fedNetz && (
        <button type="button" onClick={() => setPtab("federation")}
          className="mb-4 block w-full rounded-xl border border-brand-500/40 bg-brand-500/10 p-3 text-left text-sm text-slate-200 hover:bg-brand-500/20">
          <b>Federation:</b> {ft("settings.fedLink")}
        </button>
      )}
      <PublicProfileCard onSaved={flashSaved} />

      {/* ORT VERBERGEN, Voreinstellung fuer ALLE eigenen Aufnahmen (Jan, 25.09.2026: „das wuerde
          unter den block mit Public profile page passen"). Steht richtig hier: es ist dieselbe
          Art Entscheidung — was sehen andere von mir. */}
      <OrtVerbergenCard onSaved={flashSaved} />
      <UhrzeitCard onSaved={flashSaved} />
      <GlobaleEventsCard onSaved={flashSaved} />
      <AktivAufKarteCard onSaved={flashSaved} />

      {/* Online-Punkt (Jan, 01.10.2026: „bau das mit ins profil ein zum ausstellen, aber erstmal
          default an fuer alle"). Dieselbe Art Entscheidung wie oben — was sehen andere von mir. */}
      <OnlinePunktCard onSaved={flashSaved} />
      <KommentareCard onSaved={flashSaved} />

      {/* GETEILTE AUFNAHMEN, direkt ueber dem Einrichtungs-Assistenten (Jan, 25.09.2026:
          „gaaanz unten ueber dem setup assistant abschnitt"). Der Knopf nimmt den Link HIER
          zurueck, ohne das Profil zu verlassen — man soll nicht erst jede Session einzeln
          aufmachen muessen, um zu sehen, was noch offen ist. */}
      <GeteilteAufnahmen />
      </div>}
      {ptab === "darstellung" && <div className="[&>*:first-child]:mt-0">
      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("theme.label")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("theme.hint")}</p>
        <ThemeSelect />
      </Card>

      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("fontscale.label")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("fontscale.hint")}</p>
        <FontScaleSelect />
      </Card>

      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("notif.title")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("notif.hint")}</p>
        <NotificationsToggle />
      </Card>
      </div>}
      {ptab === "konto" && <div className="[&>*:first-child]:mt-0">
      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("profile.changePw")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.changePwHint")}</p>
        {/* ECHTES <form> um die Passwort-Felder — nicht Kosmetik, sondern der Fix für einen
            gemeldeten Fehler (26.08.): ohne Formular fasst Chrome die GANZE Seite als ein
            implizites Formular auf und nimmt als „Benutzername" das nächstgelegene Textfeld.
            Das waren die Zahlenfelder der Puls-Zonen — beim Verlassen der Seite fragte der
            Browser also „Passwort für Benutzer 161 speichern?". Mit eigenem Formular plus einem
            Feld, das ausdrücklich der Benutzername ist (autoComplete="username", nur für den
            Passwort-Manager, für Auge und Screenreader ausgeblendet), ist die Zuordnung eindeutig. */}
        <form
          onSubmit={(e) => { e.preventDefault(); changePw(); }}
          className="flex flex-col gap-2 sm:max-w-sm"
        >
          <input
            type="email" name="username" autoComplete="username" value={email} readOnly
            tabIndex={-1} aria-hidden="true" className="sr-only"
          />
          <input
            type="password" autoComplete="current-password"
            value={pwCur} onChange={(e) => { setPwCur(e.target.value); setPwMsg(null); }}
            placeholder={t("profile.curPw")}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          />
          <input
            type="password" autoComplete="new-password"
            value={pwNew} onChange={(e) => { setPwNew(e.target.value); setPwMsg(null); }}
            placeholder={t("profile.newPw")}
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100"
          />
          <Button type="submit" disabled={pwBusy || !pwCur || !pwNew}>{pwBusy ? "…" : t("profile.changePw")}</Button>
        </form>
        {pwMsg && <p className={`mt-2 text-xs ${pwMsg.ok ? "text-emerald-700 dark:text-emerald-400" : "text-red-600 dark:text-red-400"}`}>{pwMsg.text}</p>}
      </Card>

      <div className="mt-4"><Suspense fallback={null}><McpTeil /></Suspense></div>

      {/* Einstieg in den Einrichtungs-Assistenten — fuer ALLE und jederzeit (Vorgabe Jan,
          11.09.2026). Damit ist /onboarding ab jetzt verlinkt: bisher kam man nur ueber die
          Adresse hin. Die automatische WEICHE fuer neue Konten ist davon unberuehrt und weiter
          aus (settings.ONBOARDING_AB) — dieser Knopf ist der freiwillige Weg hinein, auch fuer
          die Konten, die der Assistent nie von selbst erwischen wird. Bewusst ganz unten
          direkt ueber „Daten & Konto": es ist kein taeglicher Weg, aber er soll auffindbar sein. */}
      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("onb.startTitle")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("onb.startSub")}</p>
        <Link to="/onboarding"><Button variant="ghost">{t("onb.startCta")}</Button></Link>
      </Card>

      <Card className="mt-4 p-5">
        <h3 className="mb-1 font-semibold">{t("profile.dataTitle")}</h3>
        <p className="mb-3 text-sm text-slate-300">{t("profile.dataHint")}</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" onClick={exportData}>{t("profile.exportData")}</Button>
          <button
            onClick={deleteAccount}
            className="rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-sm font-medium text-red-700 hover:bg-red-500/20 dark:text-red-300"
          >
            {t("profile.deleteAccount")}
          </button>
        </div>
      </Card>
      </div>}
      <p className="mt-6 text-center text-xs text-slate-500">Pumpfoil · Build {APP_BUILD}</p>
    </div>
  );

  function exportData() {
    api.exportMyDataBlob()
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "pumpfoil-export.json";
        a.click();
        URL.revokeObjectURL(url);
      })
      .catch((e) => setErr(String(e)));
  }

  function deleteAccount() {
    if (!confirm(t("profile.deleteConfirm"))) return;
    api.deleteMyAccount()
      .then(() => { clearToken(); window.location.assign("/"); })
      .catch((e) => setErr(String(e)));
  }
}

// Persönliche Erkennungs-Empfindlichkeit (nur eigene Auswertung; Community bleibt Standard).
// Nach Auswahl reanalysiert der Server die eigenen Sessions -> kann kurz dauern.
function FoilSensitivitySelect({ onSaved }: { onSaved?: () => void }) {
  const { t } = useI18n();
  const [val, setVal] = useState("normal");
  const [prog, setProg] = useState<{ running: boolean; done: number; total: number } | null>(null);
  useEffect(() => { api.getProfile().then((p) => setVal(p.foil_sensitivity || "normal")).catch(() => {}); }, []);
  async function change(v: string) {
    setVal(v);
    await api.updateFoilSensitivity(v).catch(() => {});
    onSaved?.();
    if (v === "normal") { setProg(null); return; }   // Standard = kanonisch, kein Rechnen
    setProg({ running: true, done: 0, total: 0 });
    const poll = async () => {
      const p = await api.getFoilReanalysis().catch(() => null);
      if (!p) { setProg(null); return; }
      setProg(p);
      if (p.running) setTimeout(poll, 1000);
      else setProg(null);   // fertig (bereits gecachte Presets sind sofort durch)
    };
    setTimeout(poll, 500);
  }
  const pct = prog && prog.total > 0 ? Math.round((100 * prog.done) / prog.total) : 0;
  return (
    <div>
      <select value={val} onChange={(e) => change(e.target.value)} disabled={!!prog?.running}
        className="w-full max-w-sm rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100">
        <option value="normal">{t("foilsens.normal")}</option>
        <option value="light">{t("foilsens.light")}</option>
        <option value="attempts">{t("foilsens.attempts")}</option>
      </select>
      {prog?.running && (
        <div className="mt-2 max-w-sm">
          <p className="text-xs text-slate-400">{prog.done}/{prog.total || "…"} · {t("foilsens.reanalyzing")}</p>
          {prog.total > 0 && (
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded bg-slate-800">
              <div className="h-full rounded bg-brand-500 transition-all" style={{ width: `${pct}%` }} />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// Eigener Social-Kanal fuer den Community-Feed (Jan, 30.08.).
// Zwei Felder mit Absicht: der freigegebene Kanal bleibt live, eine Aenderung wartet daneben
// auf die Freigabe. So kann ein einmal freigegebener Kanal nicht still gegen etwas anderes
// getauscht werden — und wer aendert, verliert derweil seine Sichtbarkeit nicht.
function SocialChannelCard() {
  const t = useT();
  const [stand, setStand] = useState<SocialChannelState | null>(null);
  const [url, setUrl] = useState("");
  const [fehler, setFehler] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.socialMine().then(setStand).catch(() => {}); }, []);

  const speichern = async () => {
    setFehler(""); setBusy(true);
    try {
      setStand(await api.socialSetChannel(url.trim()));
      setUrl("");
    } catch (e: any) {
      setFehler(e?.message || t("social.badUrl"));
    } finally { setBusy(false); }
  };

  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("social.channelTitle")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("social.channelHint")}</p>

      {stand?.status === "approved" && stand.url && (
        <p className="mb-2 text-sm">
          <span className="text-brand-700 dark:text-brand-300">✓ {t("social.stateApproved")}</span>{" "}
          <a href={stand.url} target="_blank" rel="noopener noreferrer" className="underline">{stand.url}</a>
        </p>
      )}
      {stand?.status === "pending" && (
        <p className="mb-2 text-sm text-amber-600 dark:text-amber-400">
          {t("social.statePending")}: {stand.pending_url}
        </p>
      )}
      {stand?.status === "rejected" && stand.rejected_reason && (
        <p className="mb-2 text-sm text-rose-600 dark:text-rose-400">
          {t("social.stateRejected")}: {stand.rejected_reason}
        </p>
      )}
      {stand?.blocked && (
        <p className="mb-2 text-sm text-rose-600 dark:text-rose-400">{t("social.stateBlocked")}</p>
      )}

      <div className="flex max-w-xl flex-wrap gap-2">
        <input
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://www.youtube.com/@deinkanal"
          className="min-w-0 flex-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
        />
        <button onClick={speichern} disabled={busy || !url.trim()}
          className="rounded-xl bg-brand-500 px-3 py-2 text-sm font-semibold text-slate-950 disabled:opacity-50">
          {stand?.url ? t("social.submitChange") : t("social.submit")}
        </button>
        {stand?.url && (
          <button onClick={async () => setStand(await api.socialRemoveChannel())}
            className="rounded-xl bg-slate-800 px-3 py-2 text-sm text-slate-200">
            {t("social.remove")}
          </button>
        )}
      </div>
      {fehler && <p className="mt-2 text-sm text-rose-600 dark:text-rose-400">{fehler}</p>}
    </Card>
  );
}


/**
 * Welche der eigenen Aufnahmen gerade per Link geteilt sind — und der Knopf, das zu beenden.
 *
 * Jans Anstoss (25.09.2026): „damit man ueberhaupt weiss was noch geteilt ist … der teilen link
 * umgeht ja auch das login auf die seite komplett." Genau darum geht es: ein Link, den man einmal
 * verschickt und danach vergisst, zeigt die Aufnahme jedem, der ihn hat — ohne Anmeldung. Man kann
 * nur zumachen, was man sieht.
 *
 * Die Karte ERSCHEINT NICHT, wenn nichts geteilt ist. Eine leere Liste waere kein Hinweis,
 * sondern nur eine Zeile mehr auf einer ohnehin langen Seite.
 *
 * Was hier bewusst NICHT steht: wann ein Link erzeugt wurde und ob ihn je jemand geoeffnet hat.
 * Beides wissen wir nicht — dafuer braeuchte es ein Zugriffs-Protokoll, und das waere Tracking.
 * Lieber eine ehrliche Liste als eine erfundene Zahl.
 */
function GeteilteAufnahmen() {
  const { t } = useI18n();
  const [zeilen, setZeilen] = useState<Awaited<ReturnType<typeof api.geteilteLinks>> | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  useEffect(() => { api.geteilteLinks().then(setZeilen).catch(() => setZeilen([])); }, []);
  if (!zeilen || !zeilen.length) return null;

  async function zuruecknehmen(id: number) {
    setBusy(id);
    try {
      await api.revokeShareLink(id);
      // Ohne Nachladen: die Zeile verschwindet sofort, das ist die Rueckmeldung.
      setZeilen((alt) => (alt ? alt.filter((z) => z.id !== id) : alt));
    } catch { /* stehen lassen, der naechste Versuch geht */ }
    finally { setBusy(null); }
  }

  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("shared.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("shared.hint")}</p>
      <div className="space-y-2">
        {zeilen.map((z) => (
          <div key={z.id}
            className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-slate-800 px-3 py-2">
            <Link to={`/sessions/${z.id}`} className="font-medium text-slate-200 hover:text-brand-400">
              {z.started_at ? fmtDate(z.started_at, z.tz) : `#${z.id}`}
            </Link>
            {z.place_name && <span className="text-sm text-slate-400">{z.place_name}</span>}
            {z.gueltig_bis && <span className="text-sm text-slate-400">{t("share.validUntil", { d: fmtDate(z.gueltig_bis) })}</span>}
            <button
              type="button" disabled={busy === z.id}
              onClick={() => zuruecknehmen(z.id)}
              className="ml-auto rounded-lg border border-slate-700 px-2.5 py-1 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-50"
            >
              {t("shared.revoke")}
            </button>
          </div>
        ))}
      </div>
    </Card>
  );
}


/**
 * „Ort verbergen" als Voreinstellung fuer alle eigenen Aufnahmen.
 *
 * Der Schalter gilt RUECKWIRKEND — auch fuer alles, was schon hochgeladen ist. Das ist der ganze
 * Sinn: wer ihn aus Sorge umlegt, meint nicht nur die naechste Aufnahme. Moeglich ist es, weil
 * nicht die Daten geaendert werden, sondern nur ihre Ausgabe; einzelne Aufnahmen lassen sich in
 * ihrer Detailansicht wieder freigeben.
 *
 * Der Text sagt ausdruecklich, was NICHT verborgen wird. Ein Schalter, bei dem man raten muss,
 * wie weit er reicht, ist schlimmer als keiner — und hier reicht er bewusst nicht sehr weit:
 * die Strecke, die Zahlen und der Name bleiben sichtbar.
 */
// Kommentare unter den eigenen Sessions an/aus (02.11.2026, server/app/kommentare.py). Aus = fuer alle ausgeblendet.
function KommentareCard({ onSaved }: { onSaved?: () => void }) {
  const t = useT();
  const [an, setAn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.getSettings().then((s) => setAn(!s.comments_off)).catch(() => setAn(true));
  }, []);
  if (an === null) return null;
  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("comments.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("comments.settingHint")}</p>
      <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
        <input
          type="checkbox" checked={an} disabled={busy}
          onChange={(e) => {
            const wert = e.target.checked;
            setBusy(true);
            api.saveSettings({ comments_off: !wert })
              .then(() => { setAn(wert); onSaved?.(); })
              .catch(() => {})
              .finally(() => setBusy(false));
          }}
          className="h-4 w-4 rounded border-slate-600 bg-slate-800"
        />
        {t("comments.settingSwitch")}
      </label>
    </Card>
  );
}

function OnlinePunktCard({ onSaved }: { onSaved?: () => void }) {
  const t = useT();
  const [an, setAn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.getProfile().then((p) => setAn(p.show_online !== false)).catch(() => setAn(true));
  }, []);
  if (an === null) return null;
  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("online.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("online.hint")}</p>
      <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
        <input
          type="checkbox" checked={an} disabled={busy}
          onChange={(e) => {
            const wert = e.target.checked;
            setBusy(true);
            api.updateShowOnline(wert)
              .then(() => { setAn(wert); onSaved?.(); })
              .catch(() => {})
              .finally(() => setBusy(false));
          }}
          className="h-4 w-4 rounded border-slate-600 bg-slate-800"
        />
        {t("online.switch")}
      </label>
    </Card>
  );
}

// Wertungsklasse (Jan, 10.11.2026): Frauen / Maenner / nicht-binaer / keine Angabe (Standard). Filtert nur Event-
// Bestenlisten; angeboten wird eine Klasse dort erst ab 3 Teilnehmenden (Server, teams.klassen_angebot).
// Opt-out globale Events (Jan, 06.11.2026): wer nicht automatisch in den Bestenlisten der globalen Events stehen will.
function GlobaleEventsCard({ onSaved }: { onSaved?: () => void }) {
  const t = useT();
  const [an, setAn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    // Haken = Einwilligung (Jan, 17.11.2026: „haken sollte immer einwilligung fuer mehr daten anzeigen sein"); in der DB
    // bleibt das Opt-out `global_events_aus`, angezeigt wird es umgekehrt.
    api.getSettings().then((s) => setAn(!s.global_events_aus)).catch(() => setAn(true));
  }, []);
  if (an === null) return null;
  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("globalev.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("globalev.hint")}</p>
      <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
        <input type="checkbox" checked={an} disabled={busy}
          onChange={(e) => {
            const wert = e.target.checked;
            setBusy(true);
            api.saveSettings({ global_events_aus: !wert }).then(() => { setAn(wert); onSaved?.(); })
              .catch(() => {}).finally(() => setBusy(false));
          }}
          className="h-4 w-4 rounded border-slate-600 bg-slate-800" />
        {t("globalev.switch")}
      </label>
    </Card>
  );
}

function OrtVerbergenCard({ onSaved }: { onSaved?: () => void }) {
  const t = useT();
  const [an, setAn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    // Haken = Ort anzeigen (Jan, 17.11.2026, wie bei Spot-Karte und Online-Punkt); in der DB bleibt `hide_location`.
    api.getSettings().then((s) => setAn(!s.hide_location)).catch(() => setAn(true));
  }, []);
  if (an === null) return null;

  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("hideloc.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("hideloc.hint")}</p>
      <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
        <input
          type="checkbox" checked={an} disabled={busy}
          onChange={(e) => {
            const wert = e.target.checked;
            setBusy(true);
            api.saveSettings({ hide_location: !wert })
              .then(() => { setAn(wert); onSaved?.(); })
              .catch(() => {})
              .finally(() => setBusy(false));
          }}
          className="h-4 w-4 rounded border-slate-600 bg-slate-800"
        />
        {t("hideloc.switch")}
      </label>
      <p className="mt-3 text-sm text-slate-400">{t("hideloc.scope")}</p>
      <p className="mt-1 text-sm text-slate-400">{t("hideloc.single")}</p>
    </Card>
  );
}

// „Uhrzeit anzeigen" (17.11.2026, Wunsch Fahrer A, server/app/zeitverbergen.py): aus = andere sehen von den eigenen (Fall 2026-11-17-m)
// Sessions nur den Tag. Haken = Einwilligung, Standard an; in der DB das Opt-out `hide_time`.
function UhrzeitCard({ onSaved }: { onSaved?: () => void }) {
  const t = useT();
  const [an, setAn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.getSettings().then((s) => setAn(!s.hide_time)).catch(() => setAn(true));
  }, []);
  if (an === null) return null;
  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("hidetime.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("hidetime.hint")}</p>
      <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
        <input type="checkbox" checked={an} disabled={busy}
          onChange={(e) => {
            const wert = e.target.checked;
            setBusy(true);
            api.saveSettings({ hide_time: !wert }).then(() => { setAn(wert); onSaved?.(); })
              .catch(() => {}).finally(() => setBusy(false));
          }}
          className="h-4 w-4 rounded border-slate-600 bg-slate-800" />
        {t("hidetime.switch")}
      </label>
      <p className="mt-3 text-sm text-slate-400">{t("hidetime.scope")}</p>
    </Card>
  );
}

// Opt-out „auf der Spot-Karte als gerade aktiv zeigen" (Jan, 14.10.2026). Wirkt nur auf die gruenen
// Spots; im Gesamtzaehler „N gerade am Pumpen" zaehlt man weiter mit (verraet niemanden).
function AktivAufKarteCard({ onSaved }: { onSaved?: () => void }) {
  const t = useT();
  const [an, setAn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.getSettings().then((s) => setAn(s.show_active_spot !== false)).catch(() => setAn(true));
  }, []);
  if (an === null) return null;
  return (
    <Card className="mt-4 p-5">
      <h3 className="mb-1 font-semibold">{t("activespot.title")}</h3>
      <p className="mb-3 text-sm text-slate-300">{t("activespot.hint")}</p>
      <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
        <input
          type="checkbox" checked={an} disabled={busy}
          onChange={(e) => {
            const wert = e.target.checked;
            setBusy(true);
            api.saveSettings({ show_active_spot: wert })
              .then(() => { setAn(wert); onSaved?.(); })
              .catch(() => {})
              .finally(() => setBusy(false));
          }}
          className="h-4 w-4 rounded border-slate-600 bg-slate-800"
        />
        {t("activespot.switch")}
      </label>
    </Card>
  );
}

// Opt-out „Gewicht vor anderen verbergen" + Verlauf aus den Session-Schnappschuessen (06.10.2026).
function GewichtExtras() {
  const t = useT();
  const [versteckt, setVersteckt] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [verlauf, setVerlauf] = useState<{ ab: string; bis: string; kg: number }[]>([]);
  useEffect(() => {
    api.getSettings().then((s) => setVersteckt(!!s.weight_hidden)).catch(() => setVersteckt(false));
    api.weightHistory().then(setVerlauf).catch(() => {});
  }, []);
  if (versteckt === null) return null;
  const datum = (iso: string) => new Date(iso).toLocaleDateString(uiLocale(), { day: "2-digit", month: "2-digit", year: "2-digit" });
  return (
    <>
      <label className="mt-3 inline-flex cursor-pointer items-center gap-2 text-sm text-slate-200">
        <input type="checkbox" checked={versteckt} disabled={busy}
          onChange={(e) => {
            const wert = e.target.checked;
            setBusy(true);
            api.saveSettings({ weight_hidden: wert }).then(() => setVersteckt(wert))
              .catch(() => {}).finally(() => setBusy(false));
          }}
          className="h-4 w-4 rounded border-slate-600 bg-slate-800" />
        {t("profile.weightHide")}
      </label>
      {verlauf.length > 0 && (
        <p className="mt-3 text-sm text-slate-300">
          {t("profile.weightHistory")}{" "}
          {verlauf.map((p, i) => (
            <span key={i} className="whitespace-nowrap">
              {i > 0 && " → "}<span className="font-medium tabular-nums text-slate-100">{p.kg} kg</span>
              {" "}<span className="text-slate-400">({datum(p.ab)}{p.bis !== p.ab ? `–${datum(p.bis)}` : ""})</span>
            </span>
          ))}
        </p>
      )}
    </>
  );
}


// Einstieg in die Teams (Jan, 31.10.2026: „im profil oben als neuer button 'Team'"). Die Zahl zaehlt
// offene Beitrittsanfragen in Teams, die ich leite oder moderiere.
function TeamKarte() {
  const t = useT();
  const [n, setN] = useState(0);
  useEffect(() => { api.teamsMine().then((l) => setN(l.reduce((a, x) => a + (x.anfragen || 0), 0))).catch(() => {}); }, []);
  return (
    // Kachel = Reiter (Jan, 04.11.2026): dieselbe Ansicht, das Einstellungs-Menue bleibt oben stehen.
    <Link replace
      to="/einstellungen?tab=team"
      className="mb-4 flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-4 hover:border-slate-700 hover:bg-slate-900"
    >
      <span className="flex items-center gap-3">
        <TeamIcon className="h-6 w-6 text-brand-400" />
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-2 font-medium text-slate-100">
            {t("team.profilKnopf")}
            <NewBadge />
            {n > 0 && <span className="rounded-full bg-brand-500 px-2 py-0.5 text-xs font-bold text-slate-950">{n}</span>}
          </span>
          <span className="block text-sm text-slate-400">{t("team.profilHinweis")}</span>
        </span>
      </span>
      <ChevronIcon className="h-5 w-5 text-slate-400" />
    </Link>
  );
}


// Einstieg in „Freunde verwalten" (Jan, 15.10.2026: „als button ganz oben zwischen verknuepfte
// Konten und meine foils und ein 'neu' Badge mit dran"). Die Zahl zaehlt offene Anfragen an mich.
function FreundeKarte() {
  const t = useT();
  const [n, setN] = useState(0);
  useEffect(() => { api.friendsCount().then((r) => setN(r.incoming)).catch(() => {}); }, []);
  return (
    <Link replace
      to="/einstellungen?tab=freunde"
      className="mb-4 flex items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-4 hover:border-slate-700 hover:bg-slate-900"
    >
      <span className="flex items-center gap-3">
        <CommunityIcon className="h-6 w-6 text-brand-400" />
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-2 font-medium text-slate-100">
            {t("friends.manage")}
            <NewBadge />
            {n > 0 && <span className="rounded-full bg-brand-500 px-2 py-0.5 text-xs font-bold text-slate-950">{n}</span>}
          </span>
          <span className="block text-sm text-slate-400">{t("friends.profileHint")}</span>
        </span>
      </span>
      <ChevronIcon className="h-5 w-5 text-slate-400" />
    </Link>
  );
}
