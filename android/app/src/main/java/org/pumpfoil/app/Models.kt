package org.pumpfoil.app

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement

// Gepairte Uhr/Gerät (GET /api/devices/list). record_mode je Uhr getrennt.
@Serializable
data class PairedDevice(
    val id: Int,
    val label: String? = null,
    @SerialName("last_seen_at") val lastSeenAt: String? = null,
    @SerialName("revoked_at") val revokedAt: String? = null,
    @SerialName("app_version") val appVersion: String? = null,
    val platform: String? = null,
    val model: String? = null,
    @SerialName("model_id") val modelId: String? = null,
    @SerialName("update_available") val updateAvailable: Boolean = false,
    @SerialName("latest_version") val latestVersion: String? = null,
    @SerialName("record_mode") val recordMode: String = "full",   // full | lite | gps
    @SerialName("low_accel") val lowAccel: Boolean = false,        // FR55 & Co. -> Voll autom. Sparsam
    // GNSS-Stufe je Uhr (best|l1|two|gps) — NUR Garmin, ab Uhr-Version 1.0.77. null = keine
    // eigene Wahl, die Uhr faehrt die Voreinstellung "best" (alle Systeme, bestes Band).
    // Mehr Systeme finden die Position schneller und zuverlaessiger, kosten aber Akku.
    @SerialName("gnss_mode") val gnssMode: String? = null,
    // Wassersperre je Uhr (auto|on|off) — nicht Garmin. Wirksamer Wert wie in /config.
    @SerialName("water_lock") val waterLock: String? = null,
    // Wake-up-Sensor je Uhr (nur Wear OS): gesetzter Override (null = Standard) und was ohne ihn gilt.
    @SerialName("accel_wakeup") val accelWakeup: String? = null,
    @SerialName("accel_wakeup_standard") val accelWakeupStandard: String = "off",
    // Was die Uhr von den Datenseiten zeigen kann: "layouts" | "klassik" | "lite" (nur Garmin).
    @SerialName("seiten_klasse") val seitenKlasse: String? = null,
    // Wie viele Sessions an diesem Eintrag haengen. 0 = fehlgeschlagener Pairing-Versuch, den man
    // gefahrlos entfernen darf; sonst nur ausblenden (sonst verliert die Session ihr Geraet).
    val sessions: Int = 0,
    @SerialName("hidden_at") val hiddenAt: String? = null,
    // Eigene Layouts dieser Uhr: ob sie welche bekommt (on | off_user | off_memory | off_canary | off_model | off_nolayout)
    // und wie oft sie nach einem Layout abgestuerzt ist (Web Account.tsx).
    @SerialName("layout_capable") val layoutCapable: Boolean = false,
    @SerialName("layout_state") val layoutState: String? = null,
    @SerialName("layout_canary_count") val layoutCanaryCount: Int = 0,
    // Zahl der AUSGEBLENDETEN Eintraege desselben Nutzers — steht in jeder Antwort, damit die
    // Oberflaeche "N ausgeblendete anzeigen" anbieten kann, ohne ein zweites Mal zu fragen.
    @SerialName("hidden_total") val hiddenTotal: Int = 0,
    // Speicher sparen (GPS + Accel nur um bewegte Abschnitte, Garmin ab 1.0.92): Wert je Uhr (null =
    // Server-Standard nach gemessener Ablage), ob schaltbar, und die gemessene Speichergrenze in KB
    // (0 = nicht gemessen) fuer den Hinweis „so lange nimmt diese Uhr auf".
    @SerialName("gps_sparen") val gpsSparen: Boolean? = null,
    @SerialName("gps_sparen_moeglich") val gpsSparenMoeglich: Boolean = false,
    @SerialName("speicher_kb") val speicherKb: Int = 0,
    // Bewegungsdaten in Garmins eigener Aktivitaetsdatei (auto|on|off, 21.11.2026, Uhr ab 1.0.100), getrennt vom
    // Aufzeichnungsmodus oben (der regelt nur unseren Upload). `fitAccelJetzt` = was gerade gilt (bei auto nach der Regel).
    @SerialName("fit_accel") val fitAccel: String? = null,
    @SerialName("fit_accel_moeglich") val fitAccelMoeglich: Boolean = false,
    @SerialName("fit_accel_alt") val fitAccelAlt: Boolean = false,
    @SerialName("fit_accel_jetzt") val fitAccelJetzt: Boolean? = null,
    // Geraetebild der Uhr (/media/uhrbilder/<id>.webp, nur Garmin) — nur im eigenen Profil gezeigt.
    @SerialName("bild_url") val bildUrl: String? = null,
)

// Spiegelt die API-Schemas (snake_case JSON -> camelCase via @SerialName).
@Serializable
data class Profile(
    // Eigene Nutzer-ID — fuer den Link auf die eigene Foiler-Seite (/foiler/<id>).
    val id: Int = 0,
    val email: String,
    @SerialName("display_name") val displayName: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    @SerialName("is_admin") val isAdmin: Boolean = false,
    // Darf Bilder im Chat anhaengen (Server-Schalter CHAT_PHOTOS_ALL, Admins immer). null = alter
    // Server -> wie bisher nur Admins.
    @SerialName("chat_photos") val chatPhotos: Boolean? = null,
    val language: String? = null,
    @SerialName("foil_sensitivity") val foilSensitivity: String? = null,
    // Anzeige-Einheit der Pump-Kadenz: hz|ppm (nur Darstellung, siehe PumpUnit.kt).
    @SerialName("pump_unit") val pumpUnit: String? = null,
    // Gruener Online-Punkt fuer andere sichtbar (Profil-Schalter, Standard an). null = alter Server.
    @SerialName("show_online") val showOnline: Boolean? = null,
    @SerialName("social_allowed") val socialAllowed: Boolean? = null,
    // Soll dieses Konto einmalig zum Einrichtungs-Assistenten geleitet werden? Die Regel liegt
    // KOMPLETT im Server (api/settings.onboarding_faellig: Stichtag + Konto danach angelegt +
    // Assistent nie beendet) — hier nur gehorchen, nicht nachbauen.
    @SerialName("onboarding_due") val onboardingDue: Boolean = false,
    val beta: Boolean = false,
    // Offene Sportart-Zuordnungen des Nutzers (Server: auth.py:_needs_classification) — Hinweis auf
    // der Startseite; bei genau einer Session verlinkt die ID direkt dorthin.
    @SerialName("needs_classification") val needsClassification: Int = 0,
    @SerialName("needs_classification_id") val needsClassificationId: Int? = null,
    // Aussortierte eigene Aufnahmen (nicht als Pumpfoilen gezaehlt): Gesamtzahl, und wie viele
    // davon FRISCH sind (letzte 7 Tage). Nur die frischen loesen den Hinweis aus — er verfaellt
    // damit von selbst, es gibt nichts wegzuklicken.
    @SerialName("sorted_out") val sortedOut: Int = 0,
    @SerialName("sorted_out_new") val sortedOutNew: Int = 0,
)

@Serializable
data class ReanalysisProgress(
    val running: Boolean = false,
    val done: Int = 0,
    val total: Int = 0,
)

// Verlauf: „Entwicklung am Spot" — Spots des Nutzers + Bulk-Tracks je Spot.
@Serializable
data class SpotCount(val spot: String, val count: Int)

@Serializable
data class SpotTrack(
    @SerialName("session_id") val sessionId: Int,
    @SerialName("started_at") val startedAt: String? = null,
    @SerialName("foiling_km") val foilingKm: Double = 0.0,
    val track: List<List<Double?>> = emptyList(),   // [[lat, lon, speed_mps?]] — GANZE Aufnahme
    // JE LAUF eine eigene Linie (Server seit 31.08.). `track` bleibt daneben stehen, weil
    // draussen App-Versionen laufen, die nur das kennen. Wer `runs` hat, nimmt `runs`: zwischen
    // zwei Laeufen wird sonst quer ueber den See verbunden (s. VerlaufScreen).
    val runs: List<List<List<Double?>>> = emptyList(),
)

/** Ein Foil-Band fuer Community-Rekorde und Bestenlisten (GET /api/community/foil-bands).
 *
 * `art`: "alle" | "eigenes" | "flaeche" | "ar". Bei "eigenes" kommen `foil` (Name des
 * Referenz-Fluegels) und `arVon`/`arBis` mit — das Fenster ist +/-15 % Flaeche und +/-2 AR um das
 * eigene Foil. Flaeche und AR sind nachweislich unabhaengig (r = -0,12), deshalb beides.
 * `sessions`/`fahrer` sind die echten Zahlen des Bandes; die Oberflaeche blendet damit zu duenne
 * Gruppen aus (ein Rekord aus zwei Fahrern ist keiner).
 */
@Serializable
data class FoilBand(
    val key: String,
    val art: String,
    val sessions: Int = 0,
    val fahrer: Int = 0,
    val von: Double? = null,
    val bis: Double? = null,
    val foil: String? = null,
    @SerialName("ar_von") val arVon: Double? = null,
    @SerialName("ar_bis") val arBis: Double? = null,
)

// Eigene Session im Zwischenzustand (recording/live) — Live-Upload-Karte (Home + Sessions).
// upload_total ist null, bis die Clients expected_chunks senden -> UI zeigt dann unbestimmt.
@Serializable
data class InProgressSession(
    val id: Int,
    @SerialName("session_uuid") val sessionUuid: String = "",
    @SerialName("started_at") val startedAt: String = "",
    val tz: String? = null,
    val status: String = "",
    @SerialName("device_label") val deviceLabel: String? = null,
    @SerialName("upload_received") val uploadReceived: Int = 0,
    @SerialName("upload_total") val uploadTotal: Int? = null,
    @SerialName("gps_received") val gpsReceived: Int = 0,
    @SerialName("accel_received") val accelReceived: Int = 0,
    @SerialName("has_gps") val hasGps: Boolean = false,
    @SerialName("last_received_at") val lastReceivedAt: String? = null,
    // danach ist eine neuere Session vollstaendig angekommen -> von der Uhr nicht mehr holbar
    val ueberholt: Boolean = false,
    // "phone" + status "live" = Handy-Recorder nimmt gerade auf (Live-Upload) -> eigene Zeile statt Upload-Karte
    val placement: String? = null,
)

/** Eigene Uhr, die sich zuletzt gemeldet und seitdem nichts hochgeladen hat (GET /api/devices/live). */
@Serializable
data class LiveWatch(
    @SerialName("device_id") val deviceId: Int,
    val device: String = "",
    @SerialName("last_seen_age_s") val lastSeenAgeS: Int = 0,
    val state: String = "",
)

@Serializable
data class LiveStatusResponse(val watches: List<LiveWatch> = emptyList())

@Serializable
data class SessionSummary(
    val id: Int,
    val sport: String = "",
    // Anzeige-Profil der Sportart, auch in den Listen (04.11.2026): ohne Foil keine On-Foil-Zahlen, ohne Pump-Zahlen
    // keine Pumps in der Karte — wie Web SessionStats.
    @SerialName("sport_profil") val sportProfil: SportProfil? = null,
    @SerialName("started_at") val startedAt: String = "",
    @SerialName("ended_at") val endedAt: String? = null,
    @SerialName("data_version") val dataVersion: Long? = null,   // Cache-Schlüssel fürs Detail
    val status: String = "",
    @SerialName("place_name") val placeName: String? = null,
    val tz: String? = null,               // IANA-Zeitzone des Spots — Anzeige in Ortszeit
    val caption: String? = null,
    @SerialName("owner_name") val ownerName: String? = null,
    @SerialName("owner_avatar_url") val ownerAvatarUrl: String? = null,
    @SerialName("like_count") val likeCount: Int = 0,
    @SerialName("comment_count") val commentCount: Int = 0,   // sichtbare Kommentare (Web 6fc0a4f8, 02.11.2026)
    val liked: Boolean = false,
    @SerialName("thumb_url") val thumbUrl: String? = null,
    @SerialName("photo_count") val photoCount: Int = 0,
    @SerialName("youtube_url") val youtubeUrl: String? = null,      // verlinktes Video → Vorschau-Thumb
    @SerialName("track_preview") val trackPreview: String? = null,
    val foil: FoilBrief? = null,          // aufgelöstes Foil (Marke/Modell/Größe) für die Anzeige
    @SerialName("device_label") val deviceLabel: String? = null,   // Uhr-Bezeichnung der Aufnahme
    val placement: String? = null,   // "board" = Handy war am Brett -> Abzeichen hervorgehoben
    @SerialName("transfer_to") val transferTo: String? = null,      // offene Übertragung → Badge
    @SerialName("neu_bewerten") val neuBewerten: Boolean? = null,  // Rueckfrage an der eigenen Bewertung → Badge
    // Sportart-Klassifikation durch Menschen (docs/sport-classification.md) — NICHT `sport`, das ist
    // der Aktivitätstyp aus der Aufnahmedatei.
    @SerialName("sport_class") val sportClass: String? = null,
    @SerialName("data_quality") val dataQuality: String? = null,
    @SerialName("needs_classification") val needsClassification: Boolean = false,
    // Restliches Setup (Stab/Mast/Board) — die Liste liefert es seit 2026-07-31 mit, damit die
    // Karten dieselben Chips zeigen wie die PWA. null = für diese Session ist nichts hinterlegt.
    val setup: SessionSetup? = null,
    val analysis: Analysis? = null,        // slim: Kennzahlen für die Listenkarte
    // „Uhrzeit verbergen" des Besitzers: Zeiten auf 12:00 geschoben -> nur das Datum zeigen (alte Server: false).
    @SerialName("zeit_verborgen") val zeitVerborgen: Boolean = false,
)

// Kompakte Foil-Info für Listen/Karten (Server liefert ein dict mit u.a. brand/model/size).
@Serializable
data class FoilBrief(
    val brand: String = "",
    val model: String = "",
    val size: String = "",
    // Streckung fuer die Badges (Server liefert sie in Listen und Session-Details mit).
    @SerialName("aspect_ratio") val aspectRatio: Double? = null,
)

// Mini-Track-Vorschau (normalisierte Polylinien aus der Analyse), wie web TrackPreview:
// {"w","h","lines":[[[x,y],...],...]}.
@Serializable
data class TrackPreview(
    val w: Double = 100.0,
    val h: Double = 100.0,
    val lines: List<List<List<Double>>> = emptyList(),
)

// Community-/Spot-Feed liefert eine andere Shape als /api/sessions: session_id, name,
// spot, avatar_url, foiling_km, runs … (siehe server community._brief/_attach_social).
@Serializable
data class CommunityItem(
    @SerialName("session_id") val id: Int,
    // fuer den Online-Punkt + Link aufs Profil (Server additiv seit 01.10.2026; aeltere: null)
    @SerialName("user_id") val userId: Int? = null,
    @SerialName("started_at") val startedAt: String = "",
    @SerialName("ended_at") val endedAt: String? = null,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val spot: String? = null,
    val caption: String? = null,
    val tz: String? = null,               // IANA-Zeitzone des Spots — Anzeige in Ortszeit
    @SerialName("foiling_km") val foilingKm: Double = 0.0,
    val runs: Int = 0,
    @SerialName("max_speed_mps") val maxSpeedMps: Double? = null,
    @SerialName("track_preview") val trackPreview: String? = null,
    @SerialName("thumb_url") val thumbUrl: String? = null,
    @SerialName("photo_count") val photoCount: Int = 0,             // Fotos der Session (Zaehler-Badge)
    @SerialName("youtube_url") val youtubeUrl: String? = null,      // verlinktes Video → Vorschau-Thumb
    @SerialName("like_count") val likeCount: Int = 0,
    @SerialName("comment_count") val commentCount: Int = 0,   // sichtbare Kommentare (Web 6fc0a4f8, 02.11.2026)
    val liked: Boolean = false,
    @SerialName("device_label") val deviceLabel: String? = null,   // Uhr-Bezeichnung der Aufnahme
    val placement: String? = null,   // "board" = Handy war am Brett -> Abzeichen hervorgehoben
    val foil: FoilBrief? = null,          // aufgelöstes Foil (Marke/Modell/Größe) für die Karte
    // Restliches Setup der Aufnahme (Session-Wert, sonst Standard des Besitzers; community.py
    // löst es im Batch auf). null = nichts hinterlegt -> Karte zeigt keinen Chip.
    val setup: SessionSetup? = null,
    // Sportart der Session. Die Liste „was ist neu" zeigt ALLE Sportarten (sport=all), deshalb
    // kennzeichnet die Karte, wenn es KEIN Pumpfoilen war. null/"pumpfoil" = kein Hinweis.
    @SerialName("sport_class") val sportClass: String? = null,
    // „Uhrzeit verbergen" des Besitzers: Zeiten auf 12:00 geschoben -> nur das Datum zeigen (alte Server: false).
    @SerialName("zeit_verborgen") val zeitVerborgen: Boolean = false,
)

// Tages-Gruppe (ein Nutzer, ein Tag) aus /api/community/sessions-grouped. count==1 -> als
// normale Karte rendern; count>=2 -> Akkordeon. Stats = Tages-Summen (Speed = Maximum).
@Serializable
data class CommunityGroup(
    @SerialName("user_id") val userId: Int = 0,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val date: String = "",
    val spot: String? = null,
    val tz: String? = null,
    val count: Int = 0,
    @SerialName("foiling_km") val foilingKm: Double = 0.0,
    @SerialName("foiling_time_s") val foilingTimeS: Double = 0.0,
    @SerialName("pump_count") val pumpCount: Int = 0,
    @SerialName("max_speed_mps") val maxSpeedMps: Double? = null,
    @SerialName("track_previews") val trackPreviews: List<String> = emptyList(),
    val sessions: List<CommunityItem> = emptyList(),
)

// Persönliche Home-Stats: Start-Erfolgsquote + Carve-Anzahl je Zeitfenster.
@Serializable
data class StartSuccess(
    @SerialName("threshold_m") val thresholdM: Int = 20,
    val windows: Map<String, SSWindow> = emptyMap(),
)
@Serializable
data class SSWindow(val total: Int = 0, val success: Int = 0, val failed: Int = 0, val rate: Int? = null)
@Serializable
data class CarveStats(val windows: Map<String, CarveWin> = emptyMap())

// Jahresbilanz je Sportart (19.10.2026, GET /api/sessions/jahresbilanz)
@Serializable
data class BilanzSport(val sport: String = "", val sessions: Int = 0, val stunden: Double = 0.0, val km: Double = 0.0,
                       @SerialName("foil_km") val foilKm: Double = 0.0)

@Serializable
data class BilanzJahr(val jahr: Int = 0, val sportarten: List<BilanzSport> = emptyList())

@Serializable
data class Jahresbilanz(val jahre: List<BilanzJahr> = emptyList())

// Wenden/Halsen auf dem Foil je Monat (19.10.2026, GET /api/sessions/manoever-verlauf)
@Serializable
data class ManoeverMonat(val monat: String = "", val sessions: Int = 0, @SerialName("wende_durch") val wendeDurch: Int = 0,
                         val wende: Int = 0, @SerialName("halse_durch") val halseDurch: Int = 0, val halse: Int = 0)

@Serializable
data class ManoeverVerlauf(val monate: List<ManoeverMonat> = emptyList())
@Serializable
data class CarveWin(val s: Int = 0, val m: Int = 0, val l: Int = 0)

@Serializable
data class Fahrt(val laeufe: Int = 0, @SerialName("dauer_s") val dauerS: Double = 0.0,
                 @SerialName("strecke_m") val streckeM: Double = 0.0, @SerialName("foil_m") val foilM: Double = 0.0,
                 // nur Downwind (19.10.2026): Luftlinie A->B, Tempo darauf, Anteil auf dem Foil
                 @SerialName("ab_m") val abM: Double? = null, @SerialName("ab_kmh") val abKmh: Double? = null,
                 @SerialName("foil_anteil") val foilAnteil: Double? = null,
                 @SerialName("t_start_ms") val tStartMs: Long = 0,
                 // nur Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km der Fahrt
                 @SerialName("schnellste_1000") val schnellste1000: DwBest? = null,
                 @SerialName("schnellste_10000") val schnellste10000: DwBest? = null)

/** Downwind (12.12.2026, server/app/sportzahlen.py `_schnellste`): bestes Fenster ueber eine feste Strecke. */
@Serializable
data class DwBest(val s: Double = 0.0, val kmh: Double = 0.0)

// nur Wave (19.10.2026): jeder Lauf ist eine Welle
@Serializable
data class Wellen(val anzahl: Int = 0, @SerialName("laengste_s") val laengsteS: Double = 0.0,
                  @SerialName("laengste_m") val laengsteM: Double = 0.0, @SerialName("reiten_s") val reitenS: Double = 0.0,
                  @SerialName("paddeln_s") val paddelnS: Double? = null,
                  // Surffoil (Welle, 28.11.2026, server/app/welle_ozean.py): Wellen innerhalb der Laeufe, nur mit quelle="wellen"
                  val quelle: String? = null,
                  @SerialName("verbunden_max") val verbundenMax: Int? = null,
                  @SerialName("vmax_kmh") val vmaxKmh: Double? = null,
                  @SerialName("wellentempo_kmh") val wellentempoKmh: Double? = null,
                  @SerialName("rauspumpen_s") val rauspumpenS: Double? = null,
                  val anteil: Double? = null,
                  @SerialName("pumps_raus") val pumpsRaus: Int? = null,
                  val kurven: Int? = null,
                  @SerialName("bottom_turns") val bottomTurns: Int? = null,
                  val cutbacks: Int? = null)

@Serializable
data class SportZahlen(
    @SerialName("fahrzeit_s") val fahrzeitS: Double? = null,
    @SerialName("tempo_kmh") val tempoKmh: Double? = null,
    @SerialName("tempo_max_kmh") val tempoMaxKmh: Double? = null,   // SUP: Hoechsttempo der ganzen Fahrt (08.12.2026)
    @SerialName("foil_anteil") val foilAnteil: Double? = null,
    val fahrten: List<Fahrt>? = null,
    val wellen: Wellen? = null,
    val schnellste: Map<String, DwBest>? = null,   // Downwind (12.12.2026): "1000" / "10000"
)

/** analysis.sprints (11.11.2026): `fenster` in Session-ms wie t_start_session_ms der Segmente. `lauf` zaehlt die normalen
 *  Laeufe — die Anzeige ordnet das Fenster deshalb ueber die ZEIT einem Lauf zu (Empfindlichkeits-Presets). */
@Serializable
data class SprintLagen(
    val best: Map<String, Double> = emptyMap(),
    val lauf: Map<String, Int> = emptyMap(),
    val fenster: Map<String, List<Double>> = emptyMap(),
    // Je Lauf (Index wie segments, sprint-VERSION 5, 16.11.2026): Werte und Fenster je Kennzahl; null = Lauf ohne Wert.
    val laeufe: List<Map<String, Double>?>? = null,
    @SerialName("laeufe_fenster") val laeufeFenster: List<Map<String, List<Double>>?>? = null,
    // Rechenfassung (18.11.2026): 7 = Mischstrecke ab 18.11. 07:00 UTC, 6 und aelter = nur Uhr-Tempo.
    val v: Int? = null,
)

/** Events, fuer die eine Session zaehlt (Server session_events, 16.11.2026; Web SessionEvent). */
@Serializable
data class SessionEvent(
    val id: Int,
    val titel: String = "",
    @SerialName("team_slug") val teamSlug: String = "",
    val global: Boolean = false,
    val status: String = "",
    val kategorien: List<String> = emptyList(),          // laufbezogene Kennzahlen (heute sprint_*)
    @SerialName("laeufe_ms") val laeufeMs: List<Double> = emptyList(),   // Laufstart (Session-ms) je zaehlendem Lauf
    val plaetze: List<SessionEventPlatz> = emptyList(),
)

@Serializable
data class SessionEventPlatz(
    val kennzahl: String = "",
    val sportart: String = "",
    val rang: Int = 0,
    @SerialName("run_idx") val runIdx: Int? = null,
)

@Serializable
data class Analysis(
    @SerialName("total_distance_m") val totalDistanceM: Double? = null,
    @SerialName("foiling_distance_m") val foilingDistanceM: Double? = null,
    @SerialName("foiling_time_s") val foilingTimeS: Double? = null,
    @SerialName("max_speed_mps") val maxSpeedMps: Double? = null,
    @SerialName("pump_count") val pumpCount: Int? = null,
    @SerialName("avg_cadence_hz") val avgCadenceHz: Double? = null,
    val metrics: Metrics? = null,
    // Zahl der Startversuche (attempts-Preset, reines GPS: >= 2 s ueber ~8 km/h). null = keine
    // Daten -> die Kachel zeigt dann wie frueher nur die Laufzahl.
    @SerialName("start_attempts") val startAttempts: Int? = null,
    // Laeufe + laengster Lauf: NUR fuer die Kachel-Auswahl im Teilen-Dialog. Der Server schickt
    // sie seit 18.09.2026 mit (s. AnalysisOut) — vorher konnte kein Client die beiden anbieten.
    @SerialName("num_runs") val numRuns: Int? = null,
    @SerialName("best_distance_m") val bestDistanceM: Double? = null,
    // Zusatzzahlen je Sportart (19.10.2026, server/app/sportzahlen.py), nur Wind/Motor.
    @SerialName("sport_zahlen") val sportZahlen: SportZahlen? = null,
    // Fliegende Sprints (Server 11.11.2026): je Kennzahl bester Wert (m/s), Lauf und Fenster [Start, Ende] in Session-ms —
    // fuer die Hervorhebung, wenn man aus einer Sprint-Bestenliste kommt. Nur Detailansicht.
    val sprints: SprintLagen? = null,
    @SerialName("track_geojson") val trackGeojson: JsonElement? = null,
    // Foiling-Läufe (Index-Bereiche in track_geojson.coordinates) — nur diese werden gezeichnet.
    // Nullable: die schlanke Listen-Analyse liefert "segments": null (nicht nur fehlend).
    val segments: List<Segment>? = null,
)

// Session-weite Kennzahlen (metrics_json) — Basis für den Stats-Block in der Liste.
@Serializable
data class AccelAbdeckung(
    val hz: Double? = null,
    val anteil: Double? = null,
)

@Serializable
data class Metrics(
    @SerialName("num_segments") val numSegments: Int? = null,
    @SerialName("avg_speed_mps") val avgSpeedMps: Double? = null,
    @SerialName("max_speed_mps") val maxSpeedMps: Double? = null,
    @SerialName("avg_pump_hz") val avgPumpHz: Double? = null,
    // Woher die Laeufe kommen: "model" = aus den Beschleunigungsdaten, "gps_only" = nur GPS
    // (dann gibt es keine Pumps und keine Kadenz). accelHzEffective = die WIRKLICH gemessene
    // Rate; bei FR55 & Co. liegt sie unter der angeforderten und reicht dem Modell nicht.
    val detection: String? = null,
    @SerialName("accel_hz_effective") val accelHzEffective: Double? = null,
    // Nur bei verdaechtig niedriger Durchschnittsrate (Server seit 06.12.2026): hz = Rate, solange der
    // Sensor lief; anteil = 0..1 der Foil-Zeit mit Daten. anteil < 0.9 -> Uhr hat den Sensor pausiert.
    @SerialName("accel_abdeckung") val accelAbdeckung: AccelAbdeckung? = null,
    // "board" = Handy am Brett: Laeufe absichtlich per GPS, Pumps trotzdem aus dem Accel — dann
    // ist „gps_only" KEIN Mangel und der Nur-GPS-Hinweis falsch (PWA seit 03.10.2026).
    @SerialName("model_skipped") val modelSkipped: String? = null,
    // Das Geraet hat immer wieder dieselbe gespeicherte Position gemeldet statt neu zu messen.
    @SerialName("gps_frozen") val gpsFrozen: Boolean = false,
    @SerialName("avg_hr") val avgHr: Int? = null,
    // Ø Puls nur ueber die Laeufe (01.11.2026, Server-Cache hr_foil_json) — fehlt ohne Puls oder ohne Laeufe.
    @SerialName("avg_hr_foil") val avgHrFoil: Int? = null,
    // Takt laut Uhr (Suunto/SuuntoPlus, 16.11.2026) in 1/min, Mittel ueber alle Laeufe — nur Anzeige der Uhrangabe.
    @SerialName("uhr_takt_min") val uhrTaktMin: Double? = null,
    @SerialName("max_hr") val maxHr: Int? = null,
    @SerialName("farthest_segment_m") val farthestSegmentM: Double? = null,
    @SerialName("longest_segment_s") val longestSegmentS: Double? = null,
    // Fremdkraft-Vorschläge der Erkennung v2 (Boot/Auto/Motor-Verdacht): abgetrennte Läufe mit
    // Messwerten für die lokalisierte Begründung. `grund` (deutscher Klartext) wird bewusst NICHT
    // geparst — der Anzeigetext entsteht in der App aus den Messwerten (wie PWA RunsTable).
    @SerialName("fremdkraft_laeufe") val fremdkraftLaeufe: List<FremdkraftLauf>? = null,
    // Ski/Snowboard alpin (Gruppe schnee, Server-Fassung 002, 05.12.2026): Zahl der Abfahrten (Liftfahrten zaehlen nicht),
    // die erkannten Liftfahrten und die Schwung-Summen (analysis/bausteine/schwung_002.py). Fehlen bei allen anderen Sportarten.
    val abfahrten: Int? = null,
    val lifte: List<Liftfahrt>? = null,
    val schwuenge: Schwuenge? = null,
    // Hoehenmeter (Ski/Snowboard alpin, schwung_003.py, 05.12.2026) — fehlt ganz, wenn die Aufnahme keine Hoehe hat.
    val hoehe: HoehenSumme? = null,
    // Skitour (25.12.2026): Aufstieg ohne Pausen und Lifte. Seilspringen (26.12.2026): Serien aus der Beschleunigung.
    val aufstieg: Aufstieg? = null,
    val seil: SeilZahlen? = null,
)

/** Skitour (metrics.aufstieg): Hoehenmeter, Gehzeit, Strecke; `hm_h` erst ab 5 min Gehzeit. `liste` = Aufstiege in Lauf-Form (LaufArt.kt). */
@Serializable
data class Aufstieg(
    val hm: Double = 0.0,
    @SerialName("zeit_s") val zeitS: Double = 0.0,
    @SerialName("weg_m") val wegM: Double = 0.0,
    @SerialName("hm_h") val hmH: Double? = null,
    val liste: kotlinx.serialization.json.JsonArray? = null,
)

/** Seilspringen (metrics.seil). `versuche` = Serien unter 3 Spruengen, `max_lauf` = Index der Serie mit den meisten Spruengen. */
@Serializable
data class SeilZahlen(
    val serien: Int = 0, val versuche: Int = 0, val spruenge: Int = 0,
    @SerialName("zeit_s") val zeitS: Double = 0.0,
    @SerialName("takt_min") val taktMin: Double? = null,
    @SerialName("max_spruenge") val maxSpruenge: Int? = null,
    @SerialName("max_lauf") val maxLauf: Int? = null,
    val liste: kotlinx.serialization.json.JsonArray? = null,
)

/** Hoehen-Summen einer Schnee-Session (metrics.hoehe, Meter): `ab` = bergab auf den Abfahrten, `auf` = bergauf (Lift). */
@Serializable
data class HoehenSumme(
    val ab: Double? = null,
    @SerialName("ab_gesamt") val abGesamt: Double? = null,
    val auf: Double? = null,
    val max: Double? = null,
    val min: Double? = null,
    val quelle: String? = null,
)

/** Eine Liftfahrt (metrics.lifte, Session-ms). */
@Serializable
data class Liftfahrt(
    @SerialName("t_start_ms") val tStartMs: Double? = null,
    @SerialName("t_end_ms") val tEndMs: Double? = null,
    @SerialName("dauer_s") val dauerS: Double? = null,
    @SerialName("distanz_m") val distanzM: Double? = null,
    val kmh: Double? = null,
)

/** Schwung-Summen einer Schnee-Session (metrics.schwuenge). Last = Belastung in g MIT Schwerkraft (Geradeausfahrt 1 g);
 *  `acc_*` aus der Beschleunigung, wenn die Aufnahme sie hat — dann Vorrang vor der GPS-Last `last_*`. */
@Serializable
data class Schwuenge(
    val n: Int = 0, val l: Int = 0, val r: Int = 0,
    @SerialName("g_max") val gMax: Double? = null,
    @SerialName("g_max_lauf") val gMaxLauf: Int? = null,
    @SerialName("g_mittel") val gMittel: Double? = null,
    @SerialName("radius_m") val radiusM: Double? = null,
    @SerialName("pro_min") val proMin: Double? = null,
    @SerialName("last_max") val lastMax: Double? = null,
    @SerialName("last_mittel") val lastMittel: Double? = null,
    @SerialName("acc_max") val accMax: Double? = null,
    @SerialName("acc_mittel") val accMittel: Double? = null,
)

// Ein abgetrennter Fremdkraft-Lauf (analysis.metrics.fremdkraft_laeufe); Zeiten in Session-ms
// (gleiche Basis wie trim_start_ms). puls_antwort_bpm nullable: ohne Pulsdaten fehlt es.
@Serializable
data class FremdkraftLauf(
    @SerialName("t_start_ms") val tStartMs: Long = 0,
    @SerialName("t_end_ms") val tEndMs: Long = 0,
    @SerialName("dauer_s") val dauerS: Double = 0.0,
    val kmh: Double = 0.0,
    @SerialName("puls_antwort_bpm") val pulsAntwortBpm: Double? = null,
    // "v3" = vom Erkennungsmodell aussortiert (Erkennung v3, 30.09.2026) statt Fremdkraft-Verdacht;
    // "fahrt" = Autofahrt (04.10.2026); "tempo" = zu schnell fuer die Sportart (25.10.2026, mit grenze_kmh).
    val quelle: String? = null,
    @SerialName("grenze_kmh") val grenzeKmh: Double? = null,
)

@Serializable
data class Segment(
    @SerialName("i_start") val iStart: Int = 0,
    @SerialName("i_end") val iEnd: Int = 0,
    @SerialName("distance_m") val distanceM: Double = 0.0,
    @SerialName("duration_s") val durationS: Double = 0.0,
    @SerialName("avg_speed_mps") val avgSpeedMps: Double = 0.0,
    @SerialName("max_speed_mps") val maxSpeedMps: Double = 0.0,
    // `pumps`/`longest_glide_s` sind NULL, wenn der Lauf (fast) keine echten Beschleunigungswerte
    // hat (Server 30.09.2026, run_analysis: Abdeckung < 50 % -> `accel_fehlt`). Frueher stand hier
    // `= 0` mit `coerceInputValues`: aus „nicht gemessen" wurde eine 0 — eine 0-s-Gleitphase und
    // 0 Pumps, die es nie gab. Die Anzeige zeigt dann „–" wie Web und iOS.
    val pumps: Int? = null,
    @SerialName("pump_idx") val pumpIdx: List<Int> = emptyList(),
    // Gleitphasen [Start-Index, End-Index, Dauer s, Start-ms] (Server seit 03.10.2026, Brett-Regeln
    // seit 10.10.) — die Karte kann sie einblenden wie die PWA.
    val glides: List<List<Double>> = emptyList(),
    @SerialName("avg_pump_hz") val avgPumpHz: Double? = null,
    @SerialName("longest_glide_s") val longestGlideS: Double? = null,
    @SerialName("accel_fehlt") val accelFehlt: Boolean = false,
    // pg-1 je Lauf (Server, roh neben den Anzeigewerten): fuer die Tempo-Verteilung (TempoVerteilung.kt) — Gleiten zaehlt
    // nur, wo `pg_pumps` gesetzt ist; `pg_glides` = [[Start-Index, End-Index, …], …] (Web lib/tempoHist.ts).
    @SerialName("pg_pumps") val pgPumps: Double? = null,   // Double: nur „gesetzt oder nicht" zaehlt, so scheitert kein Dezimalwert
    @SerialName("pg_glides") val pgGlides: kotlinx.serialization.json.JsonElement? = null,
    @SerialName("uhr_takt_min") val uhrTaktMin: Double? = null,   // Takt laut Uhr je Lauf (1/min, Suunto, 16.11.2026)
    // Ab hier: Felder, die der Server schon immer liefert, die Android aber nicht gelesen hat —
    // deshalb fehlten sieben der dreizehn Spalten der PWA-Lauf-Tabelle (Jans Meldung 18.08.).
    @SerialName("min_speed_mps") val minSpeedMps: Double? = null,
    @SerialName("max_pump_hz") val maxPumpHz: Double? = null,
    @SerialName("min_pump_hz") val minPumpHz: Double? = null,
    // Startzeit des Laufs, ms ab Session-Start (docs/DATA-PIPELINE.md: auf den Trim re-based).
    @SerialName("t_start_ms") val tStartMs: Double? = null,
    // ECHTE Session-Zeit des Laufs (ohne Trim-Rebase) — nur damit laesst sich aus einem Lauf eine
    // UHRZEIT machen: `started_at + t_start_session_ms`. `t_start_ms` kann das NICHT, es ist auf
    // den Trim verschoben. Das synchrone Abspielen haengt daran (s. SyncPlayback.kt).
    @SerialName("t_start_session_ms") val tStartSessionMs: Double? = null,
    @SerialName("t_end_session_ms") val tEndSessionMs: Double? = null,
    // FERTIGE Uhrzeit des Laufs: ms ab `started_at` in WANDUHR-Zeit, Trim UND Pausen sind darin
    // schon verrechnet (der Server rechnet das, s. app/clockmap.py). Damit hoert das
    // Selbstrechnen auf — `t_start_ms` dafuer zu nehmen war falsch (Befund 10.09.2026).
    @SerialName("t_start_clock_ms") val tStartClockMs: Double? = null,
    @SerialName("t_end_clock_ms") val tEndClockMs: Double? = null,
    // Geglaettete Spitzen/Tiefstwerte je Fenster (1/3/5 s) — dieselbe Quelle wie der
    // Fenster-Umschalter der Detailansicht.
    @SerialName("max_1s") val max1s: Double? = null,
    @SerialName("max_3s") val max3s: Double? = null,
    @SerialName("max_5s") val max5s: Double? = null,
    @SerialName("min_1s") val min1s: Double? = null,
    @SerialName("min_3s") val min3s: Double? = null,
    @SerialName("min_5s") val min5s: Double? = null,
    // Schwuenge je Lauf (Ski/Snowboard alpin, schwung_002.py, 05.12.2026) — nur bei Gruppe schnee gesetzt.
    @SerialName("sw_n") val swN: Int? = null,
    @SerialName("sw_l") val swL: Int? = null,
    @SerialName("sw_r") val swR: Int? = null,
    @SerialName("sw_g_max") val swGMax: Double? = null,
    @SerialName("sw_g_mittel") val swGMittel: Double? = null,
    @SerialName("sw_radius_m") val swRadiusM: Double? = null,
    @SerialName("sw_dauer_s") val swDauerS: Double? = null,
    @SerialName("sw_pro_min") val swProMin: Double? = null,
    @SerialName("sw_last_max") val swLastMax: Double? = null,
    @SerialName("sw_last_mittel") val swLastMittel: Double? = null,
    @SerialName("sw_acc_max") val swAccMax: Double? = null,
    @SerialName("sw_acc_mittel") val swAccMittel: Double? = null,
    // Mittlerer Puls der Erkennung je Lauf — Rueckfall fuer die Ø-Puls-Spalte (Web hrAvgSchnee).
    @SerialName("v2_hr_bpm") val v2HrBpm: Double? = null,
    // Hoehe je Abfahrt (schwung_003.py, 05.12.2026): Hoehenmeter bergab, mittleres Gefaelle (%), oberster/unterster Punkt (m).
    @SerialName("sw_hm_ab") val swHmAb: Double? = null,
    @SerialName("sw_gefaelle_pct") val swGefaellePct: Double? = null,
    @SerialName("sw_hoehe_oben") val swHoeheOben: Double? = null,
    @SerialName("sw_hoehe_unten") val swHoeheUnten: Double? = null,
    // Art des Laufs (LaufArt.kt): "auf" = Aufstieg einer Skitour, "seil" = Serie beim Seilspringen, sonst null.
    val art: String? = null,
    val hm: Double? = null,                                              // Aufstieg: Hoehenmeter, je Stunde, Steigung in %
    @SerialName("hm_h") val hmH: Double? = null,
    @SerialName("steigung_pct") val steigungPct: Double? = null,
    val spruenge: Int? = null,                                           // Serie: Spruenge, Takt (1/min), Puls
    @SerialName("takt_min") val taktMin: Double? = null,
    @SerialName("hr_avg") val hrAvg: Double? = null,
    @SerialName("hr_max") val hrMax: Double? = null,
) {
    /** Hoechste Last im Lauf (g mit Schwerkraft): Beschleunigung vor GPS, aeltere Auswertung aus sqrt(1 + g_quer²) (wie Web). */
    fun swLastMaxWert(): Double? = swAccMax ?: swLastMax ?: swGMax?.let { kotlin.math.sqrt(1.0 + it * it) }
    fun swLastMittelWert(): Double? = swAccMittel ?: swLastMittel

    /** Wert je Fenster mit Rueckfall auf den ungeglaetteten Wert — genau wie `val()` in der PWA. */
    fun fenster(win: Int, art: String): Double? {
        val w = when (art to win) {
            "max" to 1 -> max1s
            "max" to 3 -> max3s
            "max" to 5 -> max5s
            "min" to 1 -> min1s
            "min" to 3 -> min3s
            "min" to 5 -> min5s
            else -> null
        }
        return w ?: if (art == "max") maxSpeedMps else minSpeedMps
    }
}

// Carve-Erkennung (GET /api/sessions/:id/carves) — nur Anzeige, nicht in Rekorde/Stats.
@Serializable
data class CarveData(
    val g: List<Double> = emptyList(),                  // Zentripetal-g je Track-Punkt (grobe Färbung)
    val carves: List<Carve> = emptyList(),
    val arcs: List<List<List<Double>>> = emptyList(),   // je Carve eine 25-Hz-Polylinie: Punkte [lat,lon,g]
    val counts: CarveCounts = CarveCounts(),
    // Schnee (05.12.2026): Last je Track-Punkt (g mit Schwerkraft, 0 = keine Fahrt) und Liftfahrten als Index-Bereiche.
    val last: List<Double>? = null,
    val lifte: List<List<Int>>? = null,
)
@Serializable
data class Carve(
    val i0: Int = 0, val i1: Int = 0,
    @SerialName("peak_g") val peakG: Double = 0.0,
    val rot: Double = 0.0, val dir: String = "", val bucket: String = "",
    // Nur Schnee-Schwuenge: Radius, Last (GPS) und Last aus der Beschleunigung.
    @SerialName("radius_m") val radiusM: Double? = null,
    @SerialName("last_g_max") val lastGMax: Double? = null,
    @SerialName("acc_max") val accMax: Double? = null,
)
@Serializable
data class CarveCounts(val s: Int = 0, val m: Int = 0, val l: Int = 0)

@Serializable
data class HistoryPoint(
    @SerialName("session_id") val sessionId: Int,
    @SerialName("started_at") val startedAt: String = "",
    // Sportart der Session (Web bcee22b1e, 19.12.2026): der Verlauf trennt danach; fehlt bei aelteren Servern -> pumpfoil
    val sport: String? = null,
    @SerialName("foiling_km") val foilingKm: Double = 0.0,
    val runs: Int = 0,
    val pumps: Int = 0,
    val speed: Double = 0.0,            // beste Lauf-Geschwindigkeit (m/s)
    val distance: Double = 0.0,         // bester Lauf: Distanz (m)
    val duration: Double = 0.0,         // bester Lauf: Dauer (s)
    val glide: Double = 0.0,            // längster Gleit (s)
    @SerialName("avg_speed") val avgSpeed: Double? = null,   // Ø-Speed der Session (m/s)
    @SerialName("avg_pump_hz") val avgPumpHz: Double? = null,
    @SerialName("run_s") val runS: Double? = null,      // Summe der Laufzeiten (s), fuer die Ø Laufzeit (20.11.2026)
    @SerialName("run_n") val runN: Int? = null,         // Zahl der Laeufe mit Dauer
)

// Bestenliste (GET /api/community/leaders) — je Metrik eine Rangliste.
@Serializable
data class LeaderEntry(
    // fuer den Online-Punkt + Link aufs Profil (Server additiv seit 01.10.2026; aeltere: null)
    @SerialName("user_id") val userId: Int? = null,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val sessions: Int = 0, val runs: Int = 0, val spots: Int = 0, val pumps: Int = 0,
    // On-Foil-Strecke/-Zeit (Server additiv seit 01.11.2026)
    @SerialName("distance_m") val distanceM: Double = 0.0, @SerialName("time_s") val timeS: Double = 0.0,
    // bester einzelner Lauf (Server additiv seit 01.11.2026)
    @SerialName("run_distance_m") val runDistanceM: Double = 0.0, @SerialName("run_time_s") val runTimeS: Double = 0.0,
    // ganze Fahrt (Wind/Paddeln, Server additiv seit 02.11.2026)
    @SerialName("ride_total_m") val rideTotalM: Double = 0.0,
    // fliegende 100 m / Minute in m/s, nur Pumpfoil/Foil Scoot (Server additiv seit 17.11.2026)
    @SerialName("sprint_100m_mps") val sprint100mMps: Double = 0.0, @SerialName("sprint_60s_mps") val sprint60sMps: Double = 0.0,
    // nur bei Einzellauf-Listen: Session des besten Laufs (Tippen oeffnet sie)
    @SerialName("session_id") val sessionId: Int? = null,
    // nur in `me`/`freunde`: die Stelle unter den ersten 10 (Server additiv seit 01.11.2026 bzw. 04.12.2026)
    val rank: Int? = null,
    // Nationalitaet (ISO-Code), nur wer sie im Profil eingestellt hat (Server additiv seit 02.11.2026)
    val land: String? = null,
)

@Serializable
data class Leaders(
    // Quellen der gezeigten Daten (server community.quellen), klein unter der Liste (05.11.2026).
    val quellen: List<String> = emptyList(),
    val sessions: List<LeaderEntry> = emptyList(),
    val runs: List<LeaderEntry> = emptyList(),
    val spots: List<LeaderEntry> = emptyList(),
    val pumps: List<LeaderEntry> = emptyList(),
    val distance: List<LeaderEntry> = emptyList(),
    val time: List<LeaderEntry> = emptyList(),
    @SerialName("run_distance") val runDistance: List<LeaderEntry> = emptyList(),
    @SerialName("run_time") val runTime: List<LeaderEntry> = emptyList(),
    @SerialName("ride_total") val rideTotal: List<LeaderEntry> = emptyList(),
    // Fliegende Sprints (17.11.2026): nur bei Pumpfoil/Foil Scoot im Response, sonst null -> keine Auswahl
    @SerialName("sprint_100m") val sprint100m: List<LeaderEntry>? = null,
    @SerialName("sprint_60s") val sprint60s: List<LeaderEntry>? = null,
    // eigene Zeile unter Platz 10 je Liste; null, wenn man schon drinsteht oder keinen Wert hat
    val me: Map<String, LeaderEntry?> = emptyMap(),
    // Freunde unter Platz 10 je Liste, mit echtem Rang (Server additiv seit 04.12.2026; hoechstens 10 je Liste)
    val freunde: Map<String, List<LeaderEntry>> = emptyMap(),
)

// Neueste Medien (GET /api/community/latest-photos) — Fotos + YouTube je Session.
@Serializable
data class MediaItem(
    // fuer den Online-Punkt + Link aufs Profil (Server additiv seit 01.10.2026; aeltere: null)
    @SerialName("user_id") val userId: Int? = null,
    val kind: String = "photo",
    val url: String? = null,
    @SerialName("youtube_url") val youtubeUrl: String? = null,
    @SerialName("session_id") val sessionId: Int = 0,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val spot: String? = null,
    val caption: String? = null,
    val tz: String? = null,               // IANA-Zeitzone des Spots — Anzeige in Ortszeit
    @SerialName("photo_id") val photoId: Int? = null,   // fuer „Medium melden" (12.11.2026)
    @SerialName("video_id") val videoId: Int? = null,
)

@Serializable
data class SpotNotePhoto(val id: Int, val url: String, val thumb_url: String? = null)

@Serializable
data class SpotNote(
    val id: Int,
    val user_id: Int,
    val name: String? = null,
    val avatar_url: String? = null,
    val text: String = "",
    val photos: List<SpotNotePhoto> = emptyList(),
    val like_count: Int = 0,
    val liked: Boolean = false,
    val my_report: Boolean = false,
    val updated_at: String? = null,
    val mine: Boolean = false,
)

@Serializable
data class SpotNotesOut(
    val spot_id: Int,
    val notes: List<SpotNote> = emptyList(),
    val can_write: Boolean = false,
    val max_photos: Int = 10,
    val max_text: Int = 2000,
)

@Serializable
data class MySessionPhoto(
    val id: Int,
    val url: String,
    val thumb_url: String? = null,
    val started_at: String? = null,
)

@Serializable
data class SpotNoteLike(val liked: Boolean = false, val like_count: Int = 0)

// Spot-Wetter (GET /api/community/spot/weather) — aktuell + Tagesvorschau (Wind in Knoten).
@Serializable
data class SpotWeather(
    val weather: WeatherBlock? = null,
    // Pegelstand (PEGELONLINE) und Wassertemperatur kamen bis 08.09.2026 nur in der PWA an —
    // die Apps warfen sie beim Parsen weg und zeigten trotzdem den Titel „Wetter & Pegel".
    val pegel: Pegel? = null,
    val water: WaterTemp? = null,
)

/** Pegelstand einer Messstelle: Wert + Einheit, Trend (>0 steigend), Gewaesser/Station/km. */
@Serializable
data class Pegel(
    val station: String = "", val water: String? = null, val value: Double? = null,
    val unit: String = "cm", val timestamp: String? = null, val trend: Double? = null,
    val km: Double? = null,
)

/** Wassertemperatur (Tageswerte einer Messstelle) samt Quellenangabe. */
@Serializable
data class WaterTemp(
    val current: Double? = null, val min: Double? = null, val max: Double? = null,
    val avg: Double? = null, val at: String? = null, val source: String = "",
)

@Serializable
data class WeatherBlock(
    val current: WxCurrent? = null,
    val days: List<WxDay> = emptyList(),
)

@Serializable
data class WxCurrent(
    val temp: Double? = null, val wind: Double? = null, val dir: Double? = null, val code: Int? = null,
)

@Serializable
data class WxDay(
    val date: String = "", val code: Int? = null, val tmax: Double? = null, val tmin: Double? = null,
    @SerialName("wind_max") val windMax: Double? = null, val dir: Double? = null,
    // Boen und Niederschlag zeigt die PWA je Tag mit an; hier fehlten sie im Modell.
    @SerialName("gust_max") val gustMax: Double? = null, val precip: Double? = null,
)

// Gesamt-Statistik + persönliche Rekorde (GET /api/sessions/stats).
@Serializable
data class RecordEntry(
    @SerialName("session_id") val sessionId: Int? = null,
    val value: Double = 0.0,
    @SerialName("started_at") val startedAt: String? = null,
    @SerialName("run_idx") val runIdx: Int? = null,
    val tz: String? = null,               // IANA-Zeitzone des Spots — Anzeige in Ortszeit
)

@Serializable
data class OverallRecords(
    val distance: RecordEntry? = null,
    val duration: RecordEntry? = null,
    val speed: RecordEntry? = null,
    val runs: RecordEntry? = null,
    val glide: RecordEntry? = null,
)

@Serializable
data class OverallStats(
    val count: Int = 0,
    @SerialName("foiling_km") val foilingKm: Double = 0.0,
    @SerialName("foiling_min") val foilingMin: Double = 0.0,
    val pumps: Int = 0,
    @SerialName("runs_total") val runsTotal: Int = 0,
    val records: OverallRecords? = null,
    // Sportart, auf die sich diese Antwort bezieht, plus die Auswahlliste (haeufigste zuerst).
    // Der Server liefert beides in EINEM Aufruf mit, damit die Startseite nicht zweimal fragen muss.
    // Voreinstellung ist die Sportart mit den meisten Sessions (Jan, 17.08.).
    val sport: String? = null,
    val sports: List<SportCount> = emptyList(),
)

// Eine Sportart des Nutzers mit Session-Zahl (fuer das Auswahlfeld der eigenen Rekorde).
@Serializable
data class SportCount(val sport: String = "", val sessions: Int = 0)

// Eine Sportart mit Laufzahl aus GET /api/community/sports (Auswahlfeld „Alle Sportarten" + je Sportart).
@Serializable
data class SportRuns(val sport: String = "", val runs: Int = 0)

// Dieselben Kennzahlen wie `OverallStats`, aber je Foil (GET /api/sessions/stats-by-foil).
// Der Server liefert nur Foils, die im gewaehlten Zeitfenster vorkommen, sortiert nach dem
// LAENGSTEN Lauf; `foilId == null` ist die Gruppe "kein Foil eingetragen".
@Serializable
data class FoilStatsGroup(
    @SerialName("foil_id") val foilId: Int? = null,
    val brand: String? = null,
    val model: String? = null,
    val size: String? = null,
    @SerialName("aspect_ratio") val aspectRatio: Double? = null,
    val sessions: Int = 0,
    val stats: OverallStats = OverallStats(),
)

// Ein Video im Community-Feed (GET /api/social/feed). Alle freigegebenen Kanaele zusammen,
// neueste zuerst — nicht nach Kanal gruppiert und nicht nach Beliebtheit, das ist der Punkt.
@Serializable
data class SocialItem(
    val id: Int = 0,
    val platform: String = "youtube",
    @SerialName("external_id") val externalId: String = "",
    val url: String = "",
    val title: String? = null,
    @SerialName("thumb_url") val thumbUrl: String? = null,
    @SerialName("published_at") val publishedAt: String? = null,
    @SerialName("user_id") val userId: Int = 0,
    @SerialName("user_name") val userName: String? = null,
    @SerialName("user_avatar") val userAvatar: String? = null,
    @SerialName("channel_url") val channelUrl: String? = null,
)

// Stand des EIGENEN Kanals (GET/PUT/DELETE /api/social/mine).
// status: none | pending | approved | rejected | blocked
@Serializable
data class SocialChannelState(
    val url: String? = null,
    @SerialName("pending_url") val pendingUrl: String? = null,
    val status: String = "none",
    val blocked: Boolean = false,
    @SerialName("rejected_reason") val rejectedReason: String? = null,
    @SerialName("approved_at") val approvedAt: String? = null,
)

@Serializable
data class SpotsList(val mine: List<String> = emptyList(), val all: List<String> = emptyList())

// Trainingskurve (GET /api/sessions/hr-progress): je Session der Hoechstpuls nach 30 s, 1, 2 und
// 5 Minuten LAUF (Median ueber die Laeufe), aelteste zuerst. Faellt der Wert ueber die Wochen,
// ist der Fahrer fitter geworden.
// Die Serie kommt als flaches Objekt je Session mit dynamischen Schluesseln `hr<marke>` und
// `n<marke>` (z. B. hr60/n60) — deshalb JsonObject statt fester Felder: die Marken stehen in
// `marks` und koennen sich serverseitig aendern, ohne dass die App bricht.
@Serializable
data class HrProgress(
    val sport: String = "",
    val sports: List<SportCount> = emptyList(),
    val marks: List<Int> = emptyList(),
    val series: List<kotlinx.serialization.json.JsonObject> = emptyList(),
    // Mit `grid=1`: das Raster (5-s-Schritte bis 5 min); je Session dann `g`, `dg`, `gn` als
    // Listen entlang dieses Rasters — der Regler rechnet ohne Nachladen.
    val grid: List<Int> = emptyList(),
)

// Monats-Facetten für den Sessions-Monatsfilter (GET /api/sessions/months).
@Serializable
data class MonthCount(val month: String = "", val count: Int = 0)

// Nachbar-Sessions (GET /api/sessions/{id}/neighbors) für Vor/Zurück im Detail.
@Serializable
data class Neighbors(val older: Int? = null, val newer: Int? = null)

// Chat-Raum-Zustand (GET /api/chat/state).
@Serializable
data class ChatState(
    val push: Boolean = false,
    val left: Boolean = false,
    @SerialName("last_read_id") val lastReadId: Int = 0,
    // 1:1 mit dem Bot-Account (Jan, 01.10.2026): der Mensch, an den Antworten gehen sollen. Gesetzt
    // -> statt Eingabefeld der Knopf „Antworten bitte direkt an {name}". Aeltere Server: null.
    @SerialName("weiter_an") val weiterAn: DmOther? = null,
    // LESEBESTAETIGUNG, nur im 1:1 (Web 1d7ac4a0): bis zu welcher Nachricht das Gegenueber gelesen
    // hat. In Spot-/Session-Chats und bei aelteren Servern null -> keine Haken.
    @SerialName("gelesen_bis") val gelesenBis: Int? = null,
)

// Community-Rekorde (GET /api/community/records): {period -> {distance/duration/speed/glide/runs}}.
@Serializable
data class CommunityRecordEntry(
    // fuer den Online-Punkt + Link aufs Profil (Server additiv seit 01.10.2026; aeltere: null)
    @SerialName("user_id") val userId: Int? = null,
    @SerialName("session_id") val sessionId: Int? = null,
    val value: Double = 0.0,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val spot: String? = null,
    @SerialName("started_at") val startedAt: String? = null,
    @SerialName("run_idx") val runIdx: Int? = null,
    val tz: String? = null,               // IANA-Zeitzone des Spots — Anzeige in Ortszeit
    // Mini-Track-Vorschau der Rekord-Session (dieselbe Form wie in den Session-Karten).
    // Fehlt bei Sessions ohne Vorschau in der Analyse -> dann wird nichts gezeichnet.
    @SerialName("track_preview") val trackPreview: String? = null,
    val anzahl: Int? = null,              // Quoten-Rekorde: Anzahl Manoever/Versuche (20.10.2026)
)

@Serializable
data class PeriodRecords(
    val quellen: List<String> = emptyList(),   // Quellen der gezeigten Rekorde (05.11.2026)
    val distance: CommunityRecordEntry? = null,
    val duration: CommunityRecordEntry? = null,
    val speed: CommunityRecordEntry? = null,
    val glide: CommunityRecordEntry? = null,
    val runs: CommunityRecordEntry? = null,
    // Fun-Rekorde (Session-bezogen), additiv seit 2026-07-18.
    @SerialName("session_distance") val sessionDistance: CommunityRecordEntry? = null,
    @SerialName("session_time") val sessionTime: CommunityRecordEntry? = null,
    @SerialName("session_pumps") val sessionPumps: CommunityRecordEntry? = null,
    // Nur Wind-Sportarten (19.10.2026): laengste Fahrt als Gesamtstrecke.
    @SerialName("session_total") val sessionTotal: CommunityRecordEntry? = null,
    // Rekorde je Sportart (20.10.2026, server/app/sportrekorde.py): nur bei der jeweiligen Sportart gefuellt.
    @SerialName("jibe_quote") val jibeQuote: CommunityRecordEntry? = null,
    @SerialName("tack_quote") val tackQuote: CommunityRecordEntry? = null,
    @SerialName("vmg_best") val vmgBest: CommunityRecordEntry? = null,
    @SerialName("upwind_m") val upwindM: CommunityRecordEntry? = null,
    @SerialName("jibes_foil") val jibesFoil: CommunityRecordEntry? = null,
    @SerialName("ride_longest") val rideLongest: CommunityRecordEntry? = null,
    @SerialName("ride_farthest") val rideFarthest: CommunityRecordEntry? = null,
    @SerialName("paddle_success") val paddleSuccess: CommunityRecordEntry? = null,
    @SerialName("paddle_quote") val paddleQuote: CommunityRecordEntry? = null,
    @SerialName("paddle_foil_longest") val paddleFoilLongest: CommunityRecordEntry? = null,
    @SerialName("paddle_attempts") val paddleAttempts: CommunityRecordEntry? = null,   // 16.12.2026
    @SerialName("wake_longest") val wakeLongest: CommunityRecordEntry? = null,
    @SerialName("wake_time") val wakeTime: CommunityRecordEntry? = null,
    @SerialName("dw_ab") val dwAb: CommunityRecordEntry? = null,
    @SerialName("dw_ab_speed") val dwAbSpeed: CommunityRecordEntry? = null,
    // Downwind (12.12.2026): schnellster Kilometer / schnellste 10 km (Wert = Schnitt km/h, Anzeige als Zeit)
    @SerialName("dw_km1") val dwKm1: CommunityRecordEntry? = null,
    @SerialName("dw_km10") val dwKm10: CommunityRecordEntry? = null,
    @SerialName("waves") val waves: CommunityRecordEntry? = null,
    @SerialName("wave_longest") val waveLongest: CommunityRecordEntry? = null,
    // Surffoil (Welle, 28.11.2026): aus den erkannten Wellen (server/app/welle_ozean.py)
    @SerialName("wave_farthest") val waveFarthest: CommunityRecordEntry? = null,
    @SerialName("wave_top_speed") val waveTopSpeed: CommunityRecordEntry? = null,
    @SerialName("waves_in_row") val wavesInRow: CommunityRecordEntry? = null,
    // Fliegende Sprints (17.11.2026): Wert in m/s, nur bei Pumpfoil/Foil Scoot gefuellt.
    @SerialName("sprint_100m") val sprint100m: CommunityRecordEntry? = null,
    @SerialName("sprint_60s") val sprint60s: CommunityRecordEntry? = null,

    @SerialName("max_hr") val maxHr: CommunityRecordEntry? = null,
    @SerialName("early_bird") val earlyBird: CommunityRecordEntry? = null,   // Wert = s seit Mitternacht (Spot-Ortszeit)
    @SerialName("night_owl") val nightOwl: CommunityRecordEntry? = null,     // >24h möglich -> mod 24h anzeigen
    // EINZIGER Rekord, der einem NUTZER gehoert statt einer Session: Summe der Carves > 180° im
    // Zeitraum. Deshalb ist `sessionId` hier null — die Kachel darf NICHT auf eine Session
    // verlinken und zeigt weder Datum noch Spot (server/app/api/community.py:_carve_record).
    @SerialName("carves180") val carves180: CommunityRecordEntry? = null,
)

// Ein Startversuch fuer die Karte (GET /api/sessions/{id}/attempts): fertige Punkte statt
// Indizes — Versuche VOR dem Zuschnitt haben im getrimmten Track gar keinen Index, und
// aussortierte Bereiche verschieben ihn. `outsideTrim` = liegt ausserhalb des ausgewerteten
// Bereichs, zaehlt also in keiner Statistik der Session mit.
@Serializable
data class AttemptLine(
    val points: List<List<Double>> = emptyList(),   // [[lat, lon], …]
    @SerialName("t_start_ms") val tStartMs: Long = 0,
    @SerialName("distance_m") val distanceM: Double = 0.0,
    @SerialName("duration_s") val durationS: Double = 0.0,
    @SerialName("avg_speed_mps") val avgSpeedMps: Double = 0.0,
    @SerialName("outside_trim") val outsideTrim: Boolean = false,
)

// Rekordhalter einer Spot-Kennzahl (von EINER Session/EINEM Lauf gewonnen).
@Serializable
data class SpotRecHolder(
    // fuer den Online-Punkt + Link aufs Profil (Server additiv seit 01.10.2026; aeltere: null)
    @SerialName("user_id") val userId: Int? = null,
    val value: Double = 0.0,
    @SerialName("session_id") val sessionId: Int? = null,
    @SerialName("run_idx") val runIdx: Int? = null,
    val name: String? = null,
    @SerialName("started_at") val startedAt: String? = null,
    val tz: String? = null,
)

// Kennzahlen JE SPOT fuer den Spot-Vergleich (GET /api/community/spot-compare).
// Aggregate + zwei Einzel-Rekorde; Wortlaut und Auswahl wie SpotCompare.tsx in der PWA.
@Serializable
data class SpotAgg(
    val spot: String = "",
    @SerialName("spot_id") val spotId: Int? = null,
    val sessions: Int = 0,
    val runs: Int = 0,
    val pumps: Int = 0,
    val foilers: Int = 0,
    @SerialName("foiling_km") val foilingKm: Double = 0.0,
    @SerialName("onfoil_s") val onfoilS: Int = 0,
    @SerialName("longest_run") val longestRun: SpotRecHolder? = null,
    @SerialName("top_speed") val topSpeed: SpotRecHolder? = null,
)

@Serializable
data class SpotMapItem(
    val spot: String,
    @SerialName("spot_id") val spotId: Int? = null,   // additiv (neue Clients); Nav bleibt namensbasiert
    // Zweite Zeile zum Spot: Gewaesser, sonst Steg/Ortslage (Server: spots.water_name bzw.
    // area_name). Unterscheidet die Zaehler-Namen — „Berlin 3" und „Berlin 4" sind sonst gleich.
    val water: String? = null,
    val lat: Double = 0.0,
    val lon: Double = 0.0,
    val sessions: Int = 0,
    // Zahl der sichtbaren Spot-Beschreibungen. Der Server liefert sie seit jeher mit; hier kam sie
    // erst am 16.09.2026 an, fuer den Filter „nur mit Beschreibung" (bis dahin nur Web).
    val notes: Int = 0,
)

@Serializable
data class ChatMsg(
    val id: Int,
    @SerialName("user_id") val userId: Int = 0,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val text: String = "",
    @SerialName("created_at") val createdAt: String? = null,
    val mine: Boolean = false,
    val hidden: Boolean = false,
    // Daumen-hoch je Nachricht (Server: chat.py:_msg_out + POST /api/chat/{id}/like).
    @SerialName("like_count") val likeCount: Int = 0,
    val liked: Boolean = false,
    // Angehaengte Bilder in Reihenfolge (Server seit 30.09.2026, chat.py:_photos_for). Senden
    // koennen vorerst nur Admins, ANZEIGEN muss jeder — sonst sieht eine reine Bild-Nachricht
    // aus wie eine leere Zeile.
    val photos: List<ChatPhoto> = emptyList(),
    // Antwort auf eine andere Nachricht (Server seit 13.10.2026, chat.py:_zitate): kurzes Zitat des
    // Originals; `missing` = geloescht/ausgeblendet. Aeltere Server liefern das Feld nicht.
    @SerialName("reply_to") val replyTo: ChatQuote? = null,
)

@Serializable
data class ChatQuote(
    val id: Int,
    val missing: Boolean = false,
    @SerialName("user_id") val userId: Int? = null,
    val name: String? = null,
    val text: String? = null,
    val photo: Boolean = false,
)

// Ein Chat-Bild: `url` ist das Bild (max. 1600 px), `thumb_url` das Vorschaubild (480 px).
@Serializable
data class ChatPhoto(
    val id: Int,
    val url: String = "",
    @SerialName("thumb_url") val thumbUrl: String? = null,
)

@Serializable
data class ChatRoom(
    val scope: String,
    val label: String = "",
    val unread: Int = 0,
    @SerialName("last_text") val lastText: String = "",
    // Letzte Nachricht traegt Bilder -> Kamera-Symbol in der Vorschau (sonst stuende bei einer
    // reinen Bild-Nachricht eine leere Zeile da).
    @SerialName("last_photo") val lastPhoto: Boolean = false,
    val kind: String = "",           // spot | dm | session
    val push: Boolean = false,       // abonniert (Push) → Glocke
    val other: DmOther? = null,      // nur bei dm
)

@Serializable
data class DmOther(
    val id: Int = 0,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
)

// Ein Spot-Chat aus /api/chat/all-spots (zum Stöbern; jeder darf reinschauen).
@Serializable
data class SpotChat(
    val scope: String,
    val label: String = "",
    val messages: Int = 0,
)

@Serializable
data class DmUser(
    val id: Int,
    @SerialName("display_name") val displayName: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
)

@Serializable
data class TransferSessionBrief(
    val id: Int,
    val place: String? = null,
    val water: String? = null,
    @SerialName("started_at") val startedAt: String? = null,
    val sport: String = "",
    @SerialName("foiling_time_s") val foilingTimeS: Double? = null,
)

// Session-Übertragung an einen anderen Nutzer (role: sender|recipient in for-session).
@Serializable
data class Transfer(
    val id: Int,
    val status: String = "",
    @SerialName("created_at") val createdAt: String? = null,
    val other: DmUser? = null,
    val session: TransferSessionBrief? = null,
    val role: String? = null,
)

@Serializable
data class DmOpen(
    val scope: String,
    val other: DmOther = DmOther(),
    val blocked: Boolean = false,
)

@Serializable
data class NewsBanner(
    val version: Int = 0,
    val enabled: Boolean = false,
    val texts: Map<String, String> = emptyMap(),
)

@Serializable
data class Foil(
    val id: Int,
    val brand: String = "",
    val model: String = "",
    val size: String = "",
    @SerialName("span_cm") val spanCm: Double = 0.0,
    @SerialName("area_cm2") val areaCm2: Double = 0.0,
    @SerialName("thickness_mm") val thicknessMm: Double = 0.0,
    @SerialName("thickness_estimated") val thicknessEstimated: Boolean = false,
    // Fläche/Spannweite sind ABGELEITET (Hersteller veröffentlicht nur eines von beiden plus die
    // Streckung der Baureihe) — schwerer wiegend als „Dicke geschätzt", weil an ihnen die ganze
    // Leistungsrechnung hängt. Eigenes Kennzeichen im Katalog, wie in der PWA.
    @SerialName("specs_estimated") val specsEstimated: Boolean = false,
    @SerialName("aspect_ratio") val aspectRatio: Double? = null,
    // Zweitbezeichnungen („|"-getrennt), NUR fuer die Suche, nicht zum Anzeigen (wie im Web).
    val aliases: String? = null,
) {
    // Neu erschienene Modelle stehen mit 0 im Katalog, solange der Hersteller keine Maße
    // veröffentlicht hat (die Spalten sind NOT NULL). Auswählbar bleiben sie überall — aber
    // „0 cm² · AR –" wäre eine Falschaussage, und jede Rechnung teilt durch die Fläche.
    val hasSpecs: Boolean get() = areaCm2 > 0 && spanCm > 0
}

@Serializable
data class SessionPhoto(val id: Int, val url: String = "")

@Serializable
data class SessionVideo(val id: Int, @SerialName("youtube_url") val youtubeUrl: String = "")

@Serializable
data class Label(
    val id: Int,
    @SerialName("t_start_ms") val tStartMs: Long = 0,
    @SerialName("t_end_ms") val tEndMs: Long = 0,
    val label: String = "",   // pump | glide | not_foiling
)

@Serializable
data class FoilStat(
    @SerialName("foil_id") val foilId: Int,
    val brand: String = "",
    val model: String = "",
    val size: String = "",
    @SerialName("aspect_ratio") val aspectRatio: Double? = null,
    val sessions: Int = 0,
    val users: Int = 0,
    @SerialName("avg_speed_kmh") val avgSpeedKmh: Double? = null,
    @SerialName("meters_per_pump") val metersPerPump: Double? = null,
    @SerialName("best_distance_m") val bestDistanceM: Double? = null,
    @SerialName("best_duration_s") val bestDurationS: Double? = null,
    @SerialName("avg_pump_hz") val avgPumpHz: Double? = null,
    val laeufe: Int? = null,   // nur mit Lauf-Filter: so viele Laeufe stecken in den Zahlen
    // Low End (Web 01.11.2026): niedrigstes gehaltenes Tempo; null = zu wenige Fahrer/Laeufe
    @SerialName("low_end_kmh") val lowEndKmh: Double? = null,
    @SerialName("low_end_laeufe") val lowEndLaeufe: Int = 0,
    @SerialName("low_end_fahrer") val lowEndFahrer: Int = 0,
    val scoot: FoilStatScoot? = null,   // nur mit mitScoot: dieselben Kennzahlen aus Foil-Scoot-Sessions (18.11.2026)
)

@Serializable
data class FoilStatScoot(
    val sessions: Int = 0,
    val users: Int = 0,
    @SerialName("avg_speed_kmh") val avgSpeedKmh: Double? = null,
    @SerialName("meters_per_pump") val metersPerPump: Double? = null,
    @SerialName("best_distance_m") val bestDistanceM: Double? = null,
    @SerialName("best_duration_s") val bestDurationS: Double? = null,
    @SerialName("avg_pump_hz") val avgPumpHz: Double? = null,
    val laeufe: Int? = null,
)

@Serializable
data class WatchStat(
    val watch: String = "",
    val sessions: Int = 0,
    val users: Int = 0,
    @SerialName("foiling_km") val foilingKm: Double? = null,
    @SerialName("avg_speed_kmh") val avgSpeedKmh: Double? = null,
    @SerialName("best_distance_m") val bestDistanceM: Double? = null,
    @SerialName("best_speed_kmh") val bestSpeedKmh: Double? = null,
    @SerialName("avg_pump_hz") val avgPumpHz: Double? = null,
)

// Uhren-Auswertung (Server: appmeta.watch_quality, Snapshot aus scripts/uhren-qualitaet.py):
// was die Geraete bei uns wirklich abliefern. Oeffentlich, kein Token noetig.
// `stand` ist das Datum des Snapshots — die Seite zeigt es an, weil die Auswertung nur alle
// paar Wochen neu gerechnet wird.
@Serializable
data class WatchQualityModel(
    val plattform: String = "",
    val modell: String = "",
    val sessions: Int = 0,
    val nutzer: Int = 0,
    @SerialName("accel_hz") val accelHz: Double? = null,
    @SerialName("gps_only") val gpsOnly: Double = 0.0,
    @SerialName("guete_gut") val gueteGut: Double? = null,   // nur Garmin: Anteil "GOOD"
    @SerialName("hacc_m") val haccM: Double? = null,         // nur Apple/Wear/Handy: Meter
    @SerialName("puls_wechsel") val pulsWechsel: Double? = null,
    @SerialName("ortung_steht") val ortungSteht: Double? = null,   // % eingefrorene Punkte in Fahrt
    // 15.11.2026: Weg ("app" | "gc" = Garmin-Connect-Import), Anteil ganz angekommener Sessions und Anteil mit
    // brauchbarer Beschleunigung (>= 15 Hz), je in Prozent.
    val weg: String = "app",
    val vollstaendig: Double? = null,
    @SerialName("mit_accel") val mitAccel: Double? = null,
    // 21.11.2026: laengste vollstaendige Session mit Bewegungsdaten in Sekunden (web 7ea40a5b)
    @SerialName("laengste_accel_s") val laengsteAccelS: Double? = null,
)

@Serializable
data class WatchQuality(
    val stand: String = "",
    val sessions: Int = 0,
    val stunden: Int = 0,
    val modelle: List<WatchQualityModel> = emptyList(),
    // Garmin-Connect-Importe getrennt (alte Apps lesen nur `modelle`).
    @SerialName("modelle_konto") val modelleKonto: List<WatchQualityModel> = emptyList(),
)

// Restliches Setup einer Session (Server: sessions.py:_resolve_setup). Jedes Teil hat ein
// `*_is_default`: true = vom Nutzer-Standard geerbt, false = fuer DIESE Session gesetzt.
@Serializable
data class StabBrief(
    val id: Int,
    val brand: String = "",
    val model: String = "",
    val size: String = "",
    @SerialName("is_default") val isDefault: Boolean = true,
    @SerialName("is_own") val isOwn: Boolean = false,
    // Maße, sofern gepflegt (null = Hersteller/Katalog liefert keine). Der Server schickt 0 als
    // null, damit „nicht gepflegt" und „0 cm²" unterscheidbar bleiben (stabs.py:_out).
    @SerialName("span_cm") val spanCm: Double? = null,
    @SerialName("area_cm2") val areaCm2: Double? = null,
    @SerialName("specs_estimated") val specsEstimated: Boolean = false,
    // Zweitbezeichnungen („SDW/360"), nur fuer die Suche (22.10.2026: Nutzer fand „SDW-360" nicht).
    val aliases: String? = null,
)

@Serializable
data class BoardBrief(
    val id: Int,
    val name: String = "",
    @SerialName("volume_l") val volumeL: Double? = null,
    @SerialName("length_cm") val lengthCm: Double? = null,
    @SerialName("is_default") val isDefault: Boolean = true,
)

@Serializable
data class SessionSetup(
    val stab: StabBrief? = null,
    @SerialName("mast_len_cm") val mastLenCm: Int? = null,
    @SerialName("mast_is_default") val mastIsDefault: Boolean = true,
    @SerialName("shim_deg") val shimDeg: Double? = null,
    @SerialName("shim_is_default") val shimIsDefault: Boolean = true,
    val board: BoardBrief? = null,
    // Fahrergewicht dieser Session (kg); fehlt bei fremden Sessions, wenn der Besitzer es verbirgt.
    @SerialName("weight_kg") val weightKg: Int? = null,
    @SerialName("weight_is_default") val weightIsDefault: Boolean = true,
    // Wing, Kite & mehr dieser Session (28.11.2026, server api/ausruestung.py fuer_session) — fuer alle sichtbar.
    val ausruestung: List<AusruestungEintrag> = emptyList(),
)

// Weitere Ausruestung (Wing, Kite, Parawing, Segel, Paddel, Rumpf & Heck, Sonstiges; 28.11.2026): eigene Liste je
// Nutzer ohne Katalog (GET /api/ausruestung). `groesse` nur bei Typen mit Einheit (m²), sonst null.
@Serializable
data class AusruestungEintrag(val id: Int, val typ: String = "sonstiges", val name: String = "", val groesse: Double? = null)

@Serializable
data class AusruestungTyp(val id: String, val einheit: String? = null)

@Serializable
data class AusruestungDaten(val typen: List<AusruestungTyp> = emptyList(), val eintraege: List<AusruestungEintrag> = emptyList())

// Wind am Spot (GET /api/sessions/{id}/wind, Open-Meteo-Modell) und Wenden/Halsen
// (GET /api/sessions/{id}/manoever, nur Anzeige) — 19.10.2026, nur Wind-Sportarten.
@Serializable
data class WindStunde(val t: String = "", val kmh: Double = 0.0, val richtung: Int = 0,
                      @SerialName("boeen_kmh") val boeenKmh: Double? = null)

@Serializable
data class WindMittel(@SerialName("kmh_min") val kmhMin: Double = 0.0, @SerialName("kmh_max") val kmhMax: Double = 0.0,
                      @SerialName("kmh_mittel") val kmhMittel: Double = 0.0, val richtung: Int = 0,
                      @SerialName("boeen_max_kmh") val boeenMaxKmh: Double? = null)

@Serializable
data class SessionWindInfo(val quelle: String = "", val stunden: List<WindStunde> = emptyList(), val mittel: WindMittel? = null,
                           val vorhersage: Boolean = false)   // teils noch Vorhersage (19.10.2026)

// Tempo je Windstaerke (19.10.2026): derselbe Fahrer bei aehnlichem Wind
@Serializable
data class WindVergleich(@SerialName("wind_von") val windVon: Int = 0, @SerialName("wind_bis") val windBis: Int = 0,
                         val sessions: Int = 0, @SerialName("foil_kmh_mittel") val foilKmhMittel: Double = 0.0,
                         @SerialName("foil_kmh") val foilKmh: Double = 0.0)

@Serializable
data class SessionWindAntwort(val wind: SessionWindInfo? = null, val vergleich: WindVergleich? = null)

@Serializable
data class Manoever(val i: Int = 0, @SerialName("t_ms") val tMs: Long = 0, val typ: String = "", val durch: Boolean = false,
                    val drehung: Int = 0)

@Serializable
data class ManoeverZahl(val durch: Int = 0, val ab: Int = 0)

@Serializable
data class ManoeverZahlen(val wende: ManoeverZahl = ManoeverZahl(), val halse: ManoeverZahl = ManoeverZahl(),
                         @SerialName("max_je_lauf") val maxJeLauf: Int = 0)

// Hoehe laufen (19.10.2026): VMG zum Wind aus Spur + Modellwind (server app/manoever.hoehe).
@Serializable
data class Hoehe(@SerialName("vmg_max_kmh") val vmgMaxKmh: Double = 0.0, @SerialName("vmg_mittel_kmh") val vmgMittelKmh: Double? = null,
                 @SerialName("am_wind_anteil") val amWindAnteil: Double? = null, @SerialName("hoehe_m") val hoeheM: Int = 0,
                 @SerialName("winkel_med") val winkelMed: Int? = null)

// Wake thief: Welle gegen gepumpt (GET /api/sessions/{id}/welle-pumpen, 20.10.2026; server/app/welle_pumpen.py).
@Serializable
data class WellePumpen(@SerialName("welle_s") val welleS: Int = 0, @SerialName("welle_m") val welleM: Int = 0,
                       @SerialName("gepumpt_s") val gepumptS: Int = 0, @SerialName("gepumpt_m") val gepumptM: Int = 0,
                       val pumps: Int = 0, @SerialName("pumps_pro_min") val pumpsProMin: Int? = null,
                       @SerialName("laengste_welle_s") val laengsteWelleS: Int = 0,
                       val linien: List<List<List<Double>>> = emptyList())

// Surffoil (Welle): erkannte Wellen innerhalb der Laeufe (GET /api/sessions/{id}/welle-ozean, nur surf_wave, 28.11.2026;
// server/app/welle_ozean.py). Zeiten in Session-ms wie die Spur-Zeiten (t_start_session_ms der Segmente).
@Serializable
data class WelleOzeanWelle(val lauf: Int = 0, @SerialName("t0_ms") val t0Ms: Double = 0.0,
                           @SerialName("dauer_s") val dauerS: Double = 0.0)

@Serializable
data class WelleOzeanKurve(val typ: String = "kurve", val lat: Double = 0.0, val lon: Double = 0.0,
                           @SerialName("t_ms") val tMs: Double = 0.0, val winkel: Double = 0.0)

@Serializable
data class WelleOzean(val linien: List<List<List<Double>>> = emptyList(),
                      val wellen: List<WelleOzeanWelle> = emptyList(),
                      @SerialName("kurven_liste") val kurvenListe: List<WelleOzeanKurve> = emptyList())

// Paddelschlaege + Paddle-up-Versuche (SUP, GET /api/sessions/{id}/paddel, 20.10.2026; server/app/paddel.py).
@Serializable
data class PaddelVersuch(@SerialName("t_ms") val tMs: Long = 0, @SerialName("sprint_s") val sprintS: Double = 0.0,
                         val schlaege: Int = 0, val staerke: Double = 0.0, @SerialName("max_kmh") val maxKmh: Double? = null,
                         val ergebnis: String = "nein", @SerialName("foil_s") val foilS: Double? = null,
                         @SerialName("schnell_s") val schnellS: Double? = null,
                         val linie: List<List<Double>> = emptyList(),
                         @SerialName("schlag_pkt") val schlagPkt: List<List<Double>> = emptyList())

@Serializable
data class PaddelAntwort(val schlaege: Int = 0, @SerialName("schlaege_pro_min") val schlaegeProMin: Int? = null,
                         @SerialName("auf_foil") val aufFoil: Int = 0, val kurz: Int = 0,
                         val versuche: List<PaddelVersuch> = emptyList(),
                         @SerialName("schlag_pkt") val schlagPkt: List<List<Double>> = emptyList(),
                         // Strecke pro Schlag in m (SUP ohne Foil, 25.10.2026, server/app/paddel.py)
                         @SerialName("m_pro_schlag") val mProSchlag: Double? = null)

@Serializable
data class ManoeverAntwort(val items: List<Manoever> = emptyList(), val zahlen: ManoeverZahlen? = null, val hoehe: Hoehe? = null,
                           val fahrten: List<ManoeverFahrt> = emptyList())

// Je Fahrt (20.10.2026), zugeordnet ueber t_start_ms wie in sport_zahlen.fahrten.
@Serializable
data class ManoeverFahrt(@SerialName("t_start_ms") val tStartMs: Long = 0,
                         @SerialName("wende_durch") val wendeDurch: Int = 0, val wende: Int = 0,
                         @SerialName("halse_durch") val halseDurch: Int = 0, val halse: Int = 0,
                         @SerialName("hoehe_m") val hoeheM: Double? = null, @SerialName("vmg_max_kmh") val vmgMaxKmh: Double? = null,
                         @SerialName("wind_kmh") val windKmh: Double? = null)

@Serializable
data class SportProfil(
    val gruppe: String = "pump",
    val karte: String = "laeufe",       // "laeufe" | "ganz"
    val hauptzahl: String = "foil",     // "foil" | "gesamt"
    val pumpzahlen: Boolean = true,
    @SerialName("tempo_skala") val tempoSkala: List<Double> = listOf(8.0, 25.0),   // km/h der Tempo-Faerbung
    // false = Sportart ohne On-Foil-Fahren (Kitesurfen, Windsurfen, Snowkite, SUP ohne Foil … — 25.10.2026, wie PWA)
    val foil: Boolean = true,
)

/** `aktiv` = angezeigte Fassung, `netz` = welche im Netz zaehlt: „app" | „garmin". */
@Serializable
data class GarminVarianten(val garmin: Int = 0, val app: Int = 0, val netz: String = "", val aktiv: String = "garmin", val unterschied: Boolean = false)

/** Eine Aufnahme einer Fahrt (server sessions.py _aufnahmen, 09.12.2026). `art`: garmin | app | datei | verknuepfung |
 *  zusammengefuehrt | geteilt; `quelle` nur bei verknuepfung (Suunto, Polar …). */
@Serializable
data class Aufnahme(
    val id: Int = 0,
    val art: String = "app",
    val quelle: String? = null,
    val geraet: String? = null,
    val angezeigt: Boolean = false,
    val netz: Boolean = false,
)

@Serializable
data class SessionDetail(
    val id: Int,
    val sport: String = "",
    // Anzeige-Profil der Sportart (server/app/sportprofil.py, 19.10.2026). Fehlt es, gilt das bisherige
    // Verhalten (= Pumpfoil).
    @SerialName("sport_profil") val sportProfil: SportProfil? = null,
    @SerialName("started_at") val startedAt: String = "",
    @SerialName("ended_at") val endedAt: String? = null,
    @SerialName("data_version") val dataVersion: Long? = null,   // Cache-Schlüssel
    val status: String = "",
    @SerialName("place_name") val placeName: String? = null,
    val tz: String? = null,               // IANA-Zeitzone des Spots — Anzeige in Ortszeit
    val caption: String? = null,
    @SerialName("owner_name") val ownerName: String? = null,
    @SerialName("owner_avatar_url") val ownerAvatarUrl: String? = null,
    // Nutzer-ID des Besitzers: Online-Punkt am Profilbild + Tipp auf seine Profilseite. Im
    // oeffentlichen Teilen-Payload leert der Server das Feld (die Profilseite verlangt Anmeldung).
    @SerialName("owner_id") val ownerId: Int? = null,
    @SerialName("like_count") val likeCount: Int = 0,
    @SerialName("comment_count") val commentCount: Int = 0,   // sichtbare Kommentare (Web 6fc0a4f8, 02.11.2026)
    @SerialName("comments_off") val commentsOff: Boolean = false,   // Inhaber hat Kommentare abgeschaltet
    val events: List<SessionEvent>? = null,   // Events, fuer die die Session zaehlt (16.11.2026)
    val liked: Boolean = false,
    val owned: Boolean = false,
    @SerialName("youtube_url") val youtubeUrl: String? = null,
    @SerialName("place_water") val placeWater: String? = null,   // Gewässer als Zusatz-Label
    @SerialName("spot_id") val spotId: Int? = null,               // additiv; Nav bleibt namensbasiert
    // Sportart-Klassifikation (docs/sport-classification.md); `appealText` gesetzt = Widerspruch läuft.
    @SerialName("sport_class") val sportClass: String? = null,
    @SerialName("data_quality") val dataQuality: String? = null,
    @SerialName("needs_classification") val needsClassification: Boolean = false,
    @SerialName("appeal_text") val appealText: String? = null,
    // Wer hat die Sportart gesetzt: default | auto | owner | admin. Bei "auto" erklärt die
    // Detailansicht das Maschinen-Urteil (sport_auto) und der Besitzer kann direkt überstimmen.
    @SerialName("sport_source") val sportSource: String? = null,
    // Begründung der automatischen Erkennung (nur Besitzer/Admin, nur solange sie gilt).
    @SerialName("sport_auto") val sportAuto: SportAuto? = null,
    // Hinweis „sieht nach Wind aus" (19.10.2026): nur Besitzer; wegklickbar ohne Aenderung.
    @SerialName("wind_vorschlag") val windVorschlag: WindVorschlag? = null,
    // Performance-Board-Frist (Server perf_frist, 22.12.2026): "zu_spaet" | "ausnahme" | null; aeltere Server: null
    @SerialName("perf_frist") val perfFrist: String? = null,
    // Anzahl menschlicher Meldungen (nur Besitzer/Admin) — steuert, ob der Widerspruchs-Knopf
    // erscheint: beim reinen Maschinen-Urteil (flag_count == 0) wählt man einfach „Pumpfoil".
    @SerialName("flag_count") val flagCount: Int = 0,
    // Zurückgeholte Fremdkraft-Läufe (Erkennung v2), Zeitfenster in Session-ms. Die noch offenen
    // VORSCHLÄGE stehen in analysis.metrics.fremdkraft_laeufe.
    @SerialName("fremdkraft_keep") val fremdkraftKeep: List<List<Long>>? = emptyList(),
    val setup: SessionSetup? = null,   // Stab/Mast/Shim/Board (geerbt oder je Session gesetzt)
    val foil: Foil? = null,        // aufgelöstes Foil (Maße) für die Leistungsberechnung
    // Fahrergewicht des BESITZERS (kg). Die theoretische Leistung haengt quadratisch davon ab,
    // also muss SEIN Gewicht gelten — auch wenn jemand anderes zuschaut. Bisher rechneten wir
    // immer mit dem Gewicht des eingeloggten Nutzers; bei fremden Sessions war die Zahl damit
    // falsch (Meldung 27.08.). Nullable: alte Server liefern das Feld nicht.
    @SerialName("owner_weight_kg") val ownerWeightKg: Int? = null,
    val analysis: Analysis? = null,
    @SerialName("merged_count") val mergedCount: Int = 0,   // >0 -> aus N Sessions zusammengeführt
    // Alle Aufnahmen dieser Fahrt (Web 576e3861a, App-Port 19.12.2026): nur bei mehr als einer; aeltere Server: null
    val aufnahmen: List<Aufnahme>? = null,
    // Teil einer getrennten Session (server/app/split.py): Original und alle Teile, zeitlich sortiert
    @SerialName("split_from") val splitFrom: Int? = null,
    @SerialName("split_teile") val splitTeile: List<Int> = emptyList(),
    // Garmin Connect + eigene Aufnahme derselben Fahrt (Web 09.12.2026); aeltere Server: null
    @SerialName("garmin_varianten") val garminVarianten: GarminVarianten? = null,
    @SerialName("device_label") val deviceLabel: String? = null,   // Uhr-Bezeichnung der Aufnahme
    // „Ort verbergen": `ortVerborgen` = der Server hat Ort und Spur nach Point Nemo versetzt (auch
    // fuer den Besitzer); `ortSichtbarkeit` ist die EIGENE Wahl dieser Aufnahme: null/"" = wie im
    // Profil, "show", "hide".
    @SerialName("ort_sichtbarkeit") val ortSichtbarkeit: String? = null,
    @SerialName("ort_verborgen") val ortVerborgen: Boolean = false,
    // „Uhrzeit verbergen" des Besitzers (17.11.2026, server/app/zeitverbergen.py): started_at/ended_at stehen auf
    // 12:00 Ortszeit des Tages, die Dauer stimmt -> nur Datum zeigen, Laufzeiten relativ zum Start. Alte Server: false.
    @SerialName("zeit_verborgen") val zeitVerborgen: Boolean = false,
    // Wo sass das Geraet: "board" (Handy am Brett) | "phone" (Tasche/Huefte) | null (Uhr). Nur
    // "board" macht Nicken/Rollen zu einer Aussage ueber das BRETT (s. analysis/lage.py).
    val placement: String? = null,
    // Wer "board" gesetzt hat: "auto" (Brett-Automatik der Analyse, seit 15.10.2026) | "nutzer" | null.
    @SerialName("placement_quelle") val placementQuelle: String? = null,
    // Kreiseldaten vorhanden — liefern allein die Handy-Recorder. Ohne sie gibt es keine Lage.
    @SerialName("has_gyro") val hasGyro: Boolean = false,
    // Aus der Auswertung genommene Zeitfenster [[start_ms, end_ms], …], ms ab Session-Start
    // (dieselbe Basis wie trim_start_ms). Nullable + Default leer: alte Server kennen das Feld nicht.
    @SerialName("excluded_ranges") val excludedRanges: List<List<Long>>? = emptyList(),
    // Aktueller Zuschnitt (ms ab Session-Start), null = kein Zuschnitt. Nötig, damit die Regler im
    // Zuschnitt-Dialog den gespeicherten Bereich zeigen statt immer 0…Dauer — sonst schlägt
    // "Bereich aussortieren" ungezogen die GANZE Session vor.
    @SerialName("trim_start_ms") val trimStartMs: Long? = null,
    @SerialName("trim_end_ms") val trimEndMs: Long? = null,
    // Laenge der SAMPLE-Achse in Session-ms (aktive Zeit) — NICHT `ended_at - started_at`
    // ausrechnen: das ist die Wanduhr-Spanne und bei einer pausierten Aufnahme laenger. Der
    // Zuschnitt laeuft in Session-ms und schneidet sonst daneben. Nur in der Detailansicht.
    @SerialName("duration_ms") val durationMs: Long? = null,
    // Pausen der Aufnahme als [[session_ms, dauer_ms], …] (leer = keine bekannt). Damit wird aus
    // einer Session-Zeit eine UHRZEIT — s. Clockmap.kt und server/app/clockmap.py.
    @SerialName("pause_windows") val pauseWindows: List<List<Long>>? = emptyList(),
)

// Maschinen-Urteil der Sportart-Erkennung (docs/sport-classification.md, Stufe 1b). Der Text
// wird in der APP gebaut (cls.autoWhy/cls.autoWhyPulse aus den Merkmalen) — `grund` ist
// deutscher Admin-Klartext und wird deshalb bewusst nicht geparst.
@Serializable
data class SportAuto(
    val hinweis: String? = null,          // auto.motor | auto.unklar
    val merkmale: SportAutoMerkmale? = null,
)

@Serializable
data class SportAutoMerkmale(
    @SerialName("laengster_lauf_s") val laengsterLaufS: Double? = null,
    @SerialName("tempo_median_kmh") val tempoMedianKmh: Double? = null,
    @SerialName("spitze_kmh") val spitzeKmh: Double? = null,
    @SerialName("puls_antwort_bpm") val pulsAntwortBpm: Double? = null,
    val laeufe: Int? = null,
)

@Serializable
data class MergeSuggestion(
    val ids: List<Int> = emptyList(),
    val count: Int = 0,
    val place: String? = null,
    val date: String = "",
    val tz: String? = null,               // IANA-Zeitzone des Spots (Gruppen-Ebene)
)

// Ein eigenes Uhr-Layout (server/app/api/layouts.py:_out).
//
// GESTALTET wird ausschliesslich in der PWA (Entscheidung Jan 2026-08-17: "den Layout-Editor
// brauchen wir nativ nicht, das macht man eh nur am pc"). ANGEZEIGT wird es aber auch hier, damit
// man einen Screen an seinem BILD wiedererkennt statt am Namen — der Name allein reicht nicht, weil
// eine Kopie aus der Community den Originalnamen behaelt und mehrere Kopien gleich heissen koennen.
// Deshalb liest die App seit 17.08. auch die Zeichendaten mit; der Server lieferte sie schon immer.
@Serializable
data class WatchLayoutBrief(
    val id: Int,
    val name: String = "",
    val category: String = "on_foil",
    // Zeichendaten fuer WatchLayoutPreview (LayoutRender.kt).
    val elements: List<kotlinx.serialization.json.JsonArray> = emptyList(),
    val bg_color: Int = 0,
    val shape: String = "round",
    // Auflösung, FUER DIE das Layout gebaut wurde — bestimmt das Seitenverhaeltnis der Vorschau.
    // Kann null sein (aeltere Layouts ohne Angabe), dann faellt die Vorschau auf 240x240 zurueck.
    val authored_w: Int? = null,
    val authored_h: Int? = null,
    // Nur in der Community-Galerie gefuellt (GET /api/layouts/community): wer es gebaut hat, wie oft
    // es kopiert wurde und von wie vielen Nutzern es WIRKLICH auf der Uhr liegt. `used_by` ist die
    // ehrlichste Zahl — eine bloss gespeicherte Kopie zaehlt dort nicht mit.
    val author: String? = null,
    val copies: Int? = null,
    val used_by: Int? = null,
    val has_freetext: Boolean = false,
    // Standard-Seite aus der Community (negative ID, server/app/standard_layouts.py): gehoert niemandem,
    // zeigt Name + Autor. Speichert man sie zurueck, legt der Server eine eigene Kopie an.
    val standard: Boolean = false,
    val published: Boolean = false,
)

// Foil als Badge-Text — mit Streckung (AR), wo wir sie kennen. Warum die AR mit dran
// (Jan, 25.08., auf Nutzerwunsch): sie sagt mehr ueber den Charakter eines Fluegels als der Name
// und entscheidet, ob eine fremde Session mit dem eigenen Material vergleichbar ist. Ohne
// belastbaren Wert bleibt sie weg — eine erfundene Zahl waere schlechter als keine.
fun foilLabel(brand: String?, model: String?, size: String?, ar: Double?): String {
    val name = listOf(brand, model, size).filterNotNull().filter { it.isNotBlank() }.joinToString(" ")
    return if (ar != null && ar > 0) "$name · AR " + String.format("%.1f", ar) else name
}

// Freitextsuche im Material-Katalog — UNABHAENGIG von der Wortstellung.
//
// Anlass (24.08.): Meldung „fehlt im Katalog: Axis png 1300 v2". Der Fluegel stand drin, als
// `AXIS` / `PNG V2` / `1300` — gesucht wurde aber mit EINEM contains() ueber
// „Marke Modell Groesse", und „png 1300 v2" ist darin nicht enthalten. Der Nutzer haette unsere
// Wortstellung erraten muessen, um sein eigenes Material zu finden. Wer sein Teil nicht findet,
// legt einen privaten Eintrag an — die Ursache der Katalog-Dopplungen vom 17.08.
// Serverseitig macht `server/app/gearsearch.py` dasselbe, im Web `web/src/lib/gearSearch.ts`.
fun gearMatches(text: String, query: String): Boolean {
    val worte = query.trim().lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
    if (worte.isEmpty()) return true
    val t = text.lowercase()
    return worte.all { t.contains(it) }
}


/** Ein Anmelde-Anbieter aus GET /api/auth/oauth/providers. `note` = befristeter Hinweis
 *  ueber dem Knopf (der Server setzt ihn ueber OAUTH_<P>_NOTE). */
@Serializable
data class OAuthProvider(
    val id: String = "",
    val label: String = "",
    val note: String? = null,
)


// Eine eigene Aufnahme mit aktivem Teilen-Link (GET /api/sessions/geteilte).
@Serializable
data class GeteilterLink(
    val id: Int,
    @SerialName("started_at") val startedAt: String? = null,
    val tz: String? = null,
    @SerialName("place_name") val placeName: String? = null,
    val sport: String? = null,
)


// „Sass das Handy am Brett?" (GET /api/sessions/{id}/board-hint). Der Server antwortet
// `verdacht = false` fuer Fremde und fuer schon markierte Aufnahmen.
@Serializable
data class BoardHint(val verdacht: Boolean = false)

// Antwort von /api/sessions/{id}/attitude (Zeiten in Session-ms). Nur die Felder, die die App
// zeigt; alles Weitere (Gier/GPS-Gegenprobe, Quell-Raten) bleibt Sache der PWA.
@Serializable
data class BoardAttitude(
    val ok: Boolean = false,
    val grund: String? = null,
    val placement: String? = null,
    @SerialName("hat_gyro") val hatGyro: Boolean = false,
    @SerialName("t_ms") val tMs: List<Long> = emptyList(),
    @SerialName("pitch_deg") val pitchDeg: List<Double> = emptyList(),
    @SerialName("roll_deg") val rollDeg: List<Double> = emptyList(),
    @SerialName("gier_delta_deg") val gierDeltaDeg: List<Double> = emptyList(),
    @SerialName("hub_cm") val hubCm: List<Double>? = null,
    @SerialName("hub_fenster_s") val hubFensterS: Double? = null,
    @SerialName("yaw_fenster_s") val yawFensterS: Double? = null,
    @SerialName("rot_deg") val rotDeg: Double? = null,
    // Vorn/hinten aus der Anfahrt gemessen? false = Vorzeichen von Nicken/Rollen unbekannt.
    // null = aeltere Serverantwort ohne das Feld -> kein Hinweis.
    @SerialName("richtung_bestimmt") val richtungBestimmt: Boolean? = null,
    @SerialName("auswahl_von_ms") val auswahlVonMs: Long? = null,
    @SerialName("auswahl_bis_ms") val auswahlBisMs: Long? = null,
    val kennzahlen: LageKennzahlen? = null,
    val laeufe: List<LageLauf> = emptyList(),
    val rig: FoilRigMasse? = null,
)

@Serializable
data class LageKennzahlen(
    @SerialName("pitch_amplitude_deg") val pitchAmplitudeDeg: Double = 0.0,
    @SerialName("roll_amplitude_deg") val rollAmplitudeDeg: Double = 0.0,
    @SerialName("gier_rms_deg_s") val gierRmsDegS: Double = 0.0,
    @SerialName("pitch_hz") val pitchHz: Double? = null,
    @SerialName("hub_pp_cm") val hubPpCm: Double? = null,
    @SerialName("hub_hz") val hubHz: Double? = null,
    @SerialName("hub_sicher") val hubSicher: Boolean = false,
)

@Serializable
data class LageLauf(
    val lauf: Int,
    val ok: Boolean = false,
    @SerialName("pitch_amplitude_deg") val pitchAmplitudeDeg: Double? = null,
    @SerialName("roll_amplitude_deg") val rollAmplitudeDeg: Double? = null,
    @SerialName("gier_rms_deg_s") val gierRmsDegS: Double? = null,
    @SerialName("pitch_hz") val pitchHz: Double? = null,
    @SerialName("hub_fenster_s") val hubFensterS: Double? = null,
    @SerialName("hub_pp_cm") val hubPpCm: Double? = null,
    @SerialName("hub_sicher") val hubSicher: Boolean = false,
    @SerialName("rot_deg") val rotDeg: Double? = null,
    @SerialName("rot_eigen") val rotEigen: Boolean = false,
    // Technik-Kennzahlen je Phase, mit und ohne Fliehkraft-Korrektur (lage.py, wie PWA TechnikTabelle.tsx).
    val technik: TechnikPaar? = null,
)

/** Technik-Kennzahlen eines Laufs (lage.py `technik_kennzahlen`). */
@Serializable
data class Technik(
    @SerialName("pump_nicken_deg") val pumpNickenDeg: Double? = null,
    @SerialName("pump_rollen_deg") val pumpRollenDeg: Double? = null,
    @SerialName("wackeln_deg") val wackelnDeg: Double? = null,
    @SerialName("kurvenlage_deg") val kurvenlageDeg: Double? = null,
    @SerialName("hub_cm") val hubCm: Double? = null,
    @SerialName("takt_hz") val taktHz: Double? = null,
    @SerialName("gier_deg_s") val gierDegS: Double? = null,
    /** Zahl der Laeufe hinter dem Median (Startseite). */
    val laeufe: Int? = null,
)

/** Pumpzuege in der Kurve bzw. geradeaus (lage.py `kurve_gerade`). */
@Serializable
data class KurveGeradeSeite(
    @SerialName("takt_hz") val taktHz: Double? = null,
    @SerialName("nicken_deg") val nickenDeg: Double? = null,
    @SerialName("hub_cm") val hubCm: Double? = null,
    @SerialName("rollen_deg") val rollenDeg: Double? = null,
    @SerialName("wackeln_deg") val wackelnDeg: Double? = null,
    @SerialName("kurvenlage_deg") val kurvenlageDeg: Double? = null,
    @SerialName("gier_deg_s") val gierDegS: Double? = null,
) {
    fun alsTechnik() = Technik(nickenDeg, rollenDeg, wackelnDeg, kurvenlageDeg, hubCm, taktHz, gierDegS)
}

@Serializable
data class KurveGerade(val kurve: KurveGeradeSeite? = null, val gerade: KurveGeradeSeite? = null)

/** Mit und ohne Fliehkraft-Korrektur; `teil` "mitte" = Lauf ab 30 s (ruhiger Mittelteil), "ganz" = kuerzer. */
@Serializable
data class TechnikPaar(
    val mit: Technik? = null,
    val ohne: Technik? = null,
    @SerialName("kurve_gerade") val kurveGerade: KurveGerade? = null,
    @SerialName("kurve_gerade_ohne") val kurveGeradeOhne: KurveGerade? = null,
    val teil: String? = null,
    val ganz: TechnikPaar? = null,
)

// Masse des Foils in cm fuer die Zeichnung (s. PWA FoilRig.tsx). `gemessen` sagt je Feld, ob der
// Wert aus den Daten kommt oder eine Annahme ist.
@Serializable
data class FoilRigMasse(
    @SerialName("foil_span_cm") val foilSpanCm: Double = 80.0,
    @SerialName("foil_chord_cm") val foilChordCm: Double = 15.0,
    @SerialName("stab_span_cm") val stabSpanCm: Double = 35.0,
    @SerialName("stab_chord_cm") val stabChordCm: Double = 7.0,
    @SerialName("mast_len_cm") val mastLenCm: Double = 75.0,
    @SerialName("board_len_cm") val boardLenCm: Double = 120.0,
    @SerialName("shim_deg") val shimDeg: Double = 0.0,
    @SerialName("x_foil_cm") val xFoilCm: Double = 0.0,
    @SerialName("x_mast_cm") val xMastCm: Double = 10.0,
    @SerialName("x_stab_cm") val xStabCm: Double = -60.0,
    @SerialName("fuse_len_cm") val fuseLenCm: Double = 70.0,
)


// Eine Lauflaengen-Klasse der Brett-Lage-Auswertung (/api/community/board-attitude). MEDIANE,
// dazu die Zahl der Laeufe. Takt und Hub duerfen fehlen — beide brauchen einen erkannten Pumptakt.
@Serializable
data class BoardKlasse(
    val klasse: String,
    val laeufe: Int = 0,
    @SerialName("pitch_deg") val pitchDeg: Double? = null,
    @SerialName("roll_deg") val rollDeg: Double? = null,
    @SerialName("takt_hz") val taktHz: Double? = null,
    @SerialName("hub_cm") val hubCm: Double? = null,
)

@Serializable
data class BoardFoilKlassen(
    @SerialName("foil_id") val foilId: Int,
    val foil: String = "",
    val laeufe: Int = 0,
    val klassen: List<BoardKlasse> = emptyList(),
    // Technik je Foil wie fuer alle Laeufe (Web PersonalHome BoardAttitudeSection, 08.10.2026)
    val technik: TechnikPaar? = null,
    @SerialName("kurve_gerade") val kurveGerade: KurveGerade? = null,
    @SerialName("kurve_gerade_ohne") val kurveGeradeOhne: KurveGerade? = null,
    @SerialName("technik_kurz") val technikKurz: TechnikPaar? = null,
    @SerialName("technik_ganz") val technikGanz: TechnikPaar? = null,
)

@Serializable
data class BoardAttitudeStats(
    val gesamt: List<BoardKlasse> = emptyList(),
    @SerialName("je_foil") val jeFoil: List<BoardFoilKlassen> = emptyList(),
    /** Laeufe ab 30 s (ruhiger Mittelteil) samt Kurve/gerade und ganzem Lauf; `technikKurz` = Laeufe unter 30 s. */
    val technik: TechnikPaar? = null,
    @SerialName("kurve_gerade") val kurveGerade: KurveGerade? = null,
    @SerialName("kurve_gerade_ohne") val kurveGeradeOhne: KurveGerade? = null,
    @SerialName("technik_kurz") val technikKurz: TechnikPaar? = null,
    @SerialName("technik_ganz") val technikGanz: TechnikPaar? = null,
)


// KI-Zugang (GET /api/mcp/status): die Adresse zum Eintragen und wer gerade Zugriff hat.
@Serializable
data class McpVerbindung(
    @SerialName("client_id") val clientId: String,
    val name: String = "",
    val seit: String = "",
    val zuletzt: String? = null,
)

@Serializable
data class McpStatus(val url: String = "", val verbunden: List<McpVerbindung> = emptyList())


// Oeffentliche Foiler-Seite EINES Nutzers (GET /api/community/foiler/{id}, Web: Foiler.tsx).
// Welche Bloecke es gibt, entscheidet der SERVER anhand der Schalter des Nutzers; fehlt ein Feld,
// wird es nicht gezeigt. `aus` liefert er nur dem Besitzer (sonst waere „ist abgeschaltet" selbst
// eine Auskunft ueber ein fremdes Konto).
@Serializable
data class FoilerSupporter(val stufe: Int = 0, @SerialName("tage_jahr") val tageJahr: Int = 0)

@Serializable
data class FoilerTeam(
    val slug: String = "",
    val name: String = "",
    @SerialName("logo_url") val logoUrl: String? = null,
    val farbe: String? = null,
    val land: String? = null,
)

@Serializable
data class FoilerProfil(
    val id: Int,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val ich: Boolean = false,
    val aus: Boolean = false,
    val zeigt: FoilerZeigt = FoilerZeigt(),
    val seit: String? = null,
    val homespot: String? = null,
    @SerialName("homespot_id") val homespotId: Int? = null,
    val uhren: List<String> = emptyList(),
    // Nationalitaet (ISO-Code) und Teams mit freigegebenem Auftritt (05.11.2026, Web Foiler.tsx).
    val land: String? = null,
    val teams: List<FoilerTeam> = emptyList(),
    val supporter: FoilerSupporter? = null,     // Supporter-Badge (23.10.2026), nur wenn gerade sichtbar
    val kanal: String? = null,                  // freigegebener YouTube-Kanal
    val foils: List<FoilBrief> = emptyList(),
    val rekorde: OverallStats? = null,
    // Bestwerte je Sportart (20.10.2026), gleiches Zeitfenster wie `rekorde`.
    @SerialName("sport_rekorde") val sportRekorde: List<SportRekordeZeile> = emptyList(),
    val medien: List<FoilerMedium> = emptyList(),
    @SerialName("spot_notizen") val spotNotizen: List<FoilerSpotNotiz> = emptyList(),
    // Rekorde, die er AKTUELL haelt (12 Monate): community-weit (basis accel|gps) und je Spot.
    val titel: List<FoilerTitel> = emptyList(),
    @SerialName("spot_titel") val spotTitel: List<FoilerTitel> = emptyList(),
    // Die letzten FUENF — dieselbe Form wie die eigene Liste, ohne Besitzer-Felder. Die Grenze
    // zieht der Server (keine Sessionliste je Nutzer, Entscheidung 04.09./08.09.2026).
    val sessions: List<SessionSummary> = emptyList(),
    // Freunde (15.10.2026): mein Stand zu ihm ("freund" | "angefragt" | "eingehend" | null), ob eine
    // Anfrage ueberhaupt geht, und das Gewicht — das liefert der Server nur Freunden und mir selbst.
    val freundschaft: String? = null,
    @SerialName("freundschaft_moeglich") val freundschaftMoeglich: Boolean = false,
    @SerialName("gewicht_kg") val gewichtKg: Double? = null,
    // Vorschau „Alle" auf der eigenen, abgeschalteten Seite (04.11.2026): dann kommt kein Inhalt, nur dieser Merker.
    @SerialName("vorschau_ausgeblendet") val vorschauAusgeblendet: Boolean = false,
    // Event-Abzeichen (Teams Stufe 3): Plaetze 1–3 aus Events freigegebener Teams (Web TeamAbzeichen).
    @SerialName("team_abzeichen") val teamAbzeichen: List<TeamAbzeichen> = emptyList(),
)

@Serializable
data class TeamAbzeichen(
    val rang: Int = 0,
    val event: String = "",
    val team: String = "",
    @SerialName("team_slug") val teamSlug: String = "",
    val farbe: String? = null,
    val kennzahl: String = "",
    val wert: Double = 0.0,
    val datum: String = "",
    val global: Boolean = false,
    @SerialName("event_id") val eventId: Int? = null,
    val sportart: String? = null,
)

@Serializable
data class FreundKurz(
    @SerialName("user_id") val userId: Int,
    val name: String? = null,
    @SerialName("avatar_url") val avatarUrl: String? = null,
    val seit: String? = null,      // nur bei Freunden
    val am: String? = null,        // nur bei Anfragen
    @SerialName("spot_id") val spotId: Int? = null,   // nur bei „gerade am Pumpen"
    val spot: String? = null,
)

@Serializable
data class FreundeListe(
    val freunde: List<FreundKurz> = emptyList(),
    val eingehend: List<FreundKurz> = emptyList(),
    val ausgehend: List<FreundKurz> = emptyList(),
    val aktiv: List<FreundKurz> = emptyList(),
)

@Serializable
data class FoilerZeigt(
    val join: Boolean = false, val watch: Boolean = false, val foil: Boolean = false,
    val homespot: Boolean = false, val records: Boolean = false, val media: Boolean = false,
    val spots: Boolean = false, val sessions: Boolean = false, val titles: Boolean = false,
    val channel: Boolean = false,
)

@Serializable
data class FoilerMedium(
    val kind: String = "photo",
    val url: String? = null,
    @SerialName("thumb_url") val thumbUrl: String? = null,
    @SerialName("youtube_url") val youtubeUrl: String? = null,
    @SerialName("session_id") val sessionId: Int = 0,
    @SerialName("started_at") val startedAt: String? = null,
)

@Serializable
data class FoilerSpotNotiz(
    @SerialName("spot_id") val spotId: Int = 0,
    val name: String = "",
    @SerialName("area_name") val areaName: String? = null,
)

// Ein gehaltener Rekord. Community-weit mit `basis`, je Spot mit `spotId`/`spot`/`allein`.
@Serializable
data class FoilerTitel(
    val metric: String = "",
    val value: Double = 0.0,
    val basis: String? = null,                  // "accel" | "gps" (nur community-weit)
    @SerialName("spot_id") val spotId: Int? = null,
    val spot: String? = null,
    @SerialName("started_at") val startedAt: String? = null,
    @SerialName("session_id") val sessionId: Int? = null,
    val allein: Boolean = false,                // er ist dort der einzige Fahrer
)

// Native Changelog-Seite (ChangelogScreen.kt, 12.10.2026, Nutzer-Meldung): dieselben zwei
// oeffentlichen Abrufe wie web/src/pages/Changelog.tsx. Alles optional mit Vorgabe — fehlt ein
// Abschnitt (z. B. `rejected`), bleibt er einfach leer.
@Serializable
data class ReleaseZeile(
    val name: String = "",
    val version: String = "",
    val note: String? = null,
    @SerialName("store_url") val storeUrl: String? = null,
    val items: List<String> = emptyList(),
)

@Serializable
data class BekanntesProblem(
    val titel: String = "",
    val text: String = "",
    val note: String? = null,
)

// Security-Reviews (29.10.2026) — GET /api/app/security-reviews, Quelle server/app/data/security_reviews.json.
// Nur was geaendert wurde (wie im Web, Changelog.tsx `SecurityReviews`).
@Serializable
data class SecurityReviews(val reviews: List<SecurityReview> = emptyList())

@Serializable
data class SecurityReview(
    val datum: String = "",
    val titel: String = "",
    val text: String = "",
    val punkte: List<SecurityPunkt> = emptyList(),
)

@Serializable
data class SecurityPunkt(val bereich: String = "", val text: String = "")

// Stand je Sportart (19.10.2026) — GET /api/app/sport-status, Quelle server/app/data/sportarten_stand.json.
@Serializable
data class SportStand(
    val stand: String = "",
    val status: Map<String, String> = emptyMap(),
    val merkmale: List<SportMerkmalName> = emptyList(),
    val sportarten: List<SportStandSport> = emptyList(),
    // Fuer alle Sportarten gleich (19.10.2026): eigener Abschnitt ueber den Sportarten.
    @SerialName("allgemein_titel") val allgemeinTitel: String = "All sports",
    val allgemein: List<SportStandMerkmal> = emptyList(),
)

@Serializable
data class SportMerkmalName(val id: String = "", val name: String = "")

@Serializable
data class SportStandSport(
    val id: String = "",
    val name: String = "",
    val gruppe: String = "",
    val merkmale: List<SportStandMerkmal> = emptyList(),
)

@Serializable
data class SportStandMerkmal(val id: String = "", val status: String = "nein", val text: String = "", val seit: String? = null,
                             val name: String = "")   // name nur im Abschnitt „All sports"

@Serializable
data class ReleaseStand(
    val live: List<ReleaseZeile> = emptyList(),
    val review: List<ReleaseZeile> = emptyList(),
    val rejected: List<ReleaseZeile> = emptyList(),
    val next: List<ReleaseZeile> = emptyList(),
    val ideen: List<String> = emptyList(),
    val probleme: List<BekanntesProblem> = emptyList(),
)

@Serializable
data class ChangelogPlattform(val name: String = "", val version: String = "")

@Serializable
data class ChangelogPunkt(
    val text: String = "",
    val img: String? = null,
    @SerialName("img_alt") val imgAlt: String? = null,
    val art: String? = null,                 // "ereignis" = Schritt im Store-Lauf
    val plattformen: List<ChangelogPlattform> = emptyList(),
)

@Serializable
data class ChangelogTag(val date: String = "", val items: List<ChangelogPunkt> = emptyList())

@Serializable
data class ChangelogAntwort(val days: List<ChangelogTag> = emptyList(), val latest: String? = null)


// Hinweis „sieht nach einer Wind-Session aus" (19.10.2026, SessionOut.wind_vorschlag)
@Serializable
data class WindRegel(@SerialName("dauer_med") val dauerMed: Double? = null, @SerialName("tempo_med") val tempoMed: Double? = null,
                     @SerialName("anteil_foil") val anteilFoil: Double? = null, @SerialName("flaeche_km") val flaecheKm: Double? = null)

@Serializable
data class WindVorschlag(val sportarten: List<String> = emptyList(), val regel: WindRegel? = null)


// Eigene Bestwerte je Sportart (GET /api/sessions/sport-rekorde, 20.10.2026): eine Zeile je Sportart.
@Serializable
data class SportRekordeZeile(val sport: String = "", val rekorde: Map<String, CommunityRecordEntry> = emptyMap())

@Serializable
data class SportRekordeAntwort(val sportarten: List<SportRekordeZeile> = emptyList())
