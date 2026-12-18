package org.pumpfoil.watch

import android.os.SystemClock

import android.content.Context
import android.util.Base64
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import java.util.concurrent.atomic.AtomicInteger
import org.json.JSONArray
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.text.SimpleDateFormat
import java.util.Locale
import java.util.TimeZone
import java.util.UUID

// Gemeinsame Aufnahme-Logik (Singleton): puffert GPS (1 Hz) + Accel (25 Hz) + HR,
// lädt in Chunks gemäß Raw-Ingest-Contract. Die Android-Sensorik liefert RecorderService.
object Recorder {
    const val ACCEL_HZ = 25
    const val ACCEL_HZ_LITE = 10     // sparsamer Modus für speicherarme Uhren
    const val ACCEL_SCALE = 2048.0   // int16 2048 == 1 g
    private const val G = 9.80665

    // Aufzeichnungsmodus: "full" = Accel 25 Hz | "lite" = 10 Hz | "gps" = nur GPS.
    // Aus der Config (pro Konto) gesetzt; RecorderService liest accelHzActual/recordMode.
    @Volatile var recordMode = "full"
    @Volatile var accelHzActual = ACCEL_HZ

    data class State(
        val recording: Boolean = false,
        // Zaehlt in der Pause alle 10 min hoch (PauseMahnung); MainActivity springt dann auf die Aktionsseite.
        val pauseMahnung: Int = 0,
        val starting: Boolean = false,    // Startphase (GPS/Session) — Start-Button ausblenden
        val elapsedSec: Long = 0,
        val speedKmh: Double = 0.0,       // aktuell
        // Schlechtes GPS (hAcc > 20 m): Anzeige zeigt "--" statt Phantom-Tempo (Nutzer-Video
        // 05.08.: 100 km/h im Stehen am Steg). Rohdaten bleiben ungefiltert (Server filtert,
        // hAcc geht mit); der Gate wirkt nur auf Live-Anzeige + On-Watch-Lauf-Erkennung.
        val gpsPoor: Boolean = false,
        // Standort-Berechtigung fehlt -> der Service bekommt GAR KEINE Fixes. Feldbefund
        // 05.08.: vier Sessions ueber Stunden mit 1000+ Accel-Chunks und 0 GPS-Punkten, weil
        // die SecurityException still verschluckt wurde. Jetzt sichtbar statt stumm.
        val gpsDenied: Boolean = false,
        // Diese Uhr hat GAR KEINEN eigenen GNSS-Empfaenger (PackageManager-Feature fehlt). Dann
        // zeichnen wir bewusst KEINE Position auf, statt die des gekoppelten Handys zu nehmen —
        // sonst steht in der Spur, wo das Handy lag, nicht wo gefahren wurde (Vorgabe Jan,
        // 08.09.2026). Puls und Beschleunigung werden weiter aufgezeichnet.
        val gpsOhneHardware: Boolean = false,
        // Wie viele Sessions in dieser Sitzung vollstaendig hochgeladen wurden. Die Oberflaeche
        // haengt daran das Nachziehen des Profils (Jan, 23.09.2026): ein fertiger Upload ist der
        // einzige Augenblick, in dem die Uhr nachweislich online ist, und er faellt genau
        // dorthin, wo der Fahrer vor der naechsten Fahrt steht und vielleicht gerade etwas
        // geaendert hat. Ein Zaehler statt eines Schalters, damit auch zwei Uploads kurz
        // hintereinander zwei Ereignisse sind und nicht eins.
        val uploadsFertig: Int = 0,
        /** Aufnahme laeuft, ist aber angehalten (s. Recorder.pause). */
        val paused: Boolean = false,
        // Die Ortung liefert nur noch ALTE Fixes (Fused wiederholt einen zwischengespeicherten
        // Stand). Feldbefund 03.09.: zwei Nutzer, drei Sessions ueber je eine Stunde — 2491 Fixes,
        // aber nur 71 verschiedene Positionen, eine davon 625-mal hintereinander, und dazu eine
        // gemeldete Genauigkeit von 3,8 m. `gpsPoor` (hAcc > 20 m) greift da NICHT, die Uhr zeigte
        // seelenruhig 0,0 km/h. Erkannt wird es am ALTER des Fixes, nicht an seinem Inhalt.
        val gpsStale: Boolean = false,
        // true = der Puls wird AKTIV gemessen (Health Services haelt eine Uebung). false = wir
        // lesen nur passiv mit, was das System ohnehin misst — dann kommen Werte im Abstand von
        // Minuten oder gar nicht. Der Unterschied ist fuer den Nutzer sichtbar, weil er sonst
        // eine Aufnahme ohne Puls mit nach Hause traegt (Meldung 04.09.).
        val pulsMessung: Boolean = true,
        val gpsFixes: Int = 0,            // Anzahl empfangener Positionen (0 = kein Signal)
        // elapsedRealtime der letzten Position bzw. der letzten GUTEN — daraus leitet die Anzeige „GPS weg"
        // ab (gpsWeg). Ohne sie blieb der GPS-Zustand stehen, wenn keine Positionen mehr kamen, und die Uhr
        // zeigte 0 km/h statt „GPS suchen" (Garmin-Fall eines Nutzers, 25.10.2026, hier nachgezogen).
        val gpsLetzteMs: Long = 0L,
        val gpsGutMs: Long = 0L,
        val speed3sKmh: Double = 0.0,     // 3-s-Mittel
        val avgSpeedKmh: Double = 0.0,    // Distanz/Zeit
        val maxSpeedKmh: Double = 0.0,
        val distanceM: Double = 0.0,
        val hr: Int = 0,
        val avgHr: Int = 0,
        val maxHr: Int = 0,
        // Wie viele Puls-Werte ueberhaupt angekommen sind. 0 nach einer ganzen Aufnahme heisst:
        // der Sensor hat nie geliefert (Feldbefund Fahrer A, Xiaomi Watch 2 Pro: 11 Sessions, 0 Puls, (Fall 2026-08-16-a)
        // Berechtigung erteilt). Ohne diesen Zaehler scheitert der Puls STILL — s. RecorderService.
        val hrSamples: Int = 0,
        // Sekunden seit dem letzten ECHTEN Puls-Messwert; -1 = es kam noch keiner.
        // Damit sagt die Uhr im Puls-Feld eine nachpruefbare Tatsache („vor 45 s") statt einer
        // Vermutung ueber die Ursache — Vorschlag Jan, 10.09.2026. Wird im GPS-Takt (1 Hz)
        // nachgerechnet, wie `elapsedSec` und die Uhrzeit auch.
        val hrAlterS: Int = -1,
        val status: String = "",
        val uploading: Boolean = false,   // aktiver Chunk-Upload (für UI-Indikator)
        val uploadSent: Int = 0,          // bestätigte Chunks der laufenden Session (Fortschritt)
        val uploadTotal: Int = 0,         // Gesamt-Chunks der laufenden Session
        val uploadError: String = "",     // letzte Fehlerursache: "" | "offline" | "server"
        val pendingCount: Int = 0,        // lokal gespeicherte, noch nicht hochgeladene Sessions
        val isFoiling: Boolean = false,   // On-Watch-Erkennung (Hysterese) für Auto-Screen-Wechsel
        // Lauf-Metriken (wie Garmin _updateRun): aktueller Lauf live, sonst letzter.
        val runCount: Int = 0,
        val runDurationMs: Long = 0,      // aktueller Lauf (foilend) bzw. letzter Lauf
        val runDistanceM: Double = 0.0,
        val runMaxSpeedKmh: Double = 0.0, // Max im aktuellen Lauf
        val lastRunDurationMs: Long = 0,
        val lastRunDistanceM: Double = 0.0,
        val lastRunAvgSpeedKmh: Double = 0.0,
        val lastRunMaxSpeedKmh: Double = 0.0,
        // Hoechstpuls IM letzten Lauf (Feld 21). Der Session-Hoechstpuls ist maxHr (Feld 9) —
        // je Lauf fuehrt den niemand, also hier selbst mitschreiben wie das Lauf-Hoechsttempo.
        val lastRunMaxHr: Int = 0,
        // Summe aller gewerteten Laeufe inkl. des laufenden (Felder 22/23), s. LaufSumme.
        val allRunsDistanceM: Double = 0.0,
        val allRunsDurationMs: Long = 0,
    )

    // Foil-/Lauf-Erkennung wie Garmin: rein ab ~10 km/h (4 s Dwell), raus unter ~9 km/h (3 s).
    private const val RUN_ENTER_DWELL = 4   // träge: Waten/Steg-Gang soll keinen Phantom-Lauf auslösen
    private const val RUN_EXIT_DWELL = 3
    // Nach Lauf-Ende Sperre, bevor ein neuer Lauf starten darf (Zurückschwimmen/Waten).
    private const val RUN_REARM_COOLDOWN_MS = 25000L
    private const val MAX_PLAUSIBLE_MPS = 32.0 / 3.6   // darueber ist es kein Pumpfoil
    private const val MIN_RUN_MS = 5000L        // kuerzer = kein Lauf (Server: MIN_SEGMENT_S)
    private const val MIN_RUN_AVG_MPS = 2.0     // langsamer = kein Lauf (Server: MOVE_FLOOR_MPS)
    private var runEndedMs = -100000L
    private var foilEnterStreak = 0
    private var foilExitStreak = 0
    private var foiling = false
    // Lauf-Metriken
    private var runStartMs = 0L
    private var runStartDist = 0.0
    private var runMaxMps = 0.0
    private var runCount = 0
    // Max-Speed saeubern — dieselben zwei Regeln wie der Server (analysis/gps.py):
    //   1) BURST: mehr als BURST_MARGIN ueber dem 15-s-Median UND absolut ueber 28 km/h
    //      -> mehrsekuendiger Doppler-Burst, es gilt der Median.
    //   2) DECKEL: ueber 32 km/h ist es kein Pumpfoil mehr (Glitch/Boot) -> zaehlt nicht.
    // Gemessen an 119 echten Sessions (26.08.): der Uhr-Maxwert lag im Mittel 9,4 km/h ueber dem
    // ausgewerteten, schlimmster Fall 164 km/h. Mit den Regeln: Mittel +3,1, schlimmster +17,4.
    // Die ANZEIGE des Momentanwerts bleibt unangetastet — dort ist ein Ausreisser nach einer
    // Sekunde wieder weg, im Maximum bliebe er die ganze Session stehen.
    private val burstRing = DoubleArray(15) { -1.0 }
    private var burstPos = 0
    // Gesaeuberter Wert des LAUFENDEN Fixes: maxKandidat() darf pro Fix nur EINMAL laufen, sonst
    // stehen zwei Eintraege im 15-s-Ring und das Fenster ist nur halb so lang.
    private var spdMaxClean = 0.0
    // V-max wie der Server (Jan 10.11.2026): Maximum der 3-s-Median-Kurve, nur in Laeufen (gps.py _seg_fields). Bisher
    // hoechster 1-s-Wert der ganzen Aufnahme — Wear im Median 0,9 km/h ueber dem Server, 33 % der Sessions mehr als
    // 3 km/h (scripts/uhr-vmax-messen.py). Median der gesaeuberten Werte der letzten 3 s; Session-Max aus gewerteten Laeufen.
    private val maxGlattWin = ArrayList<DoubleArray>()
    private var spdMaxGlatt = 0.0
    private var minSpeedSeitEnde = 99.0     // kleinster Speed seit dem letzten Lauf-Ende
    private var luecke = LaufLuecke()       // GPS-Luecke am Lauf-Ende (LaufLuecke.kt)
    private var runIstFortsetzung = false   // setzt den vorigen Lauf fort -> nicht neu zaehlen
    private var lastRunStartMs = 0L         // Start des zuletzt beendeten Laufs (fuer Fortsetzungen)
    private var lastRunStartDist = 0.0
    private var lastRunDurMs = 0L
    private var lastRunDistM = 0.0
    private var lastRunAvgMps = 0.0
    private var lastRunMaxMps = 0.0
    private var runMaxHr = 0
    private var lastRunMaxHr = 0
    private val laufSumme = LaufSumme()   // Felder 22/23

    /** Wert fuer den HOECHSTWERT saeubern (s. burstRing). */
    private fun maxKandidat(v: Double): Double {
        burstRing[burstPos] = v
        burstPos = (burstPos + 1) % burstRing.size
        val vals = burstRing.filter { it >= 0.0 }.sorted()
        val med = if (vals.isEmpty()) 0.0 else vals[vals.size / 2]
        var w = v
        if (w > med + 5.0 && w > 28.0 / 3.6) w = med
        return if (w > 32.0 / 3.6) 0.0 else w
    }

    // --- Marken im Lauf (Strecke/Zeit) ---
    // Keine Grenzwerte, die man ueber- oder unterschreitet, sondern Punkte, die man ERREICHT:
    // Strecke und Zeit koennen nicht weniger werden. Darum je ein eigener Modus ("once" = nur
    // bei N | "every" = bei jedem Vielfachen) und KEIN alarm.repeat/repeatS.
    private var markAn = false
    private var markDistM = 0
    private var markDistMode = "once"
    private var markPatDist = "short1"
    private var markTimeS = 0
    private var markTimeMode = "once"
    private var markPatTime = "short2"
    private var markDistN = 0     // wie viele Strecken-Marken in DIESEM Lauf schon vibriert haben
    private var markTimeN = 0

    /** Aus dem Profil (MainActivity, /api/devices/config) — inkl. des On-Watch-An/Aus. */
    fun setzeMarken(an: Boolean, distM: Int, distMode: String, patDist: String,
                    timeS: Int, timeMode: String, patTime: String) {
        markAn = an
        markDistM = distM; markDistMode = distMode; markPatDist = patDist
        markTimeS = timeS; markTimeMode = timeMode; markPatTime = patTime
    }

    // Einmal je GPS-Fix, solange ein Lauf laeuft. Der Vergleich braucht keine Hysterese —
    // beide Groessen wachsen nur.
    private fun pruefeMarken(tMs: Long, dist: Double) {
        if (!markAn) return
        val ctx = appCtx ?: return
        if (markDistM > 0 && (markDistN == 0 || markDistMode == "every")) {
            if (dist - runStartDist >= (markDistN + 1).toDouble() * markDistM) {
                markDistN++
                vibratePattern(ctx, markPatDist)
            }
        }
        if (markTimeS > 0 && (markTimeN == 0 || markTimeMode == "every")) {
            if ((tMs - runStartMs) / 1000 >= (markTimeN + 1).toLong() * markTimeS) {
                markTimeN++
                vibratePattern(ctx, markPatTime)
            }
        }
    }

    // Lauf-Erkennung mit Hysterese; pflegt bei Flanken die Lauf-Metriken (tMs/dist/sp in SI).
    private fun updateFoilingRun(sp3Kmh: Double, tMs: Long, dist: Double, spMps: Double): Boolean {
        if (!foiling) {
            luecke.trennen = false   // nur im Lauf von Bedeutung
            // Minimum seit dem Lauf-Ende IMMER mitfuehren — auch waehrend des Cooldowns; genau
            // dort zeigt sich ein echter Stopp.
            if (spMps < minSpeedSeitEnde) minSpeedSeitEnde = spMps
            // Re-Arm-Cooldown gegen Phantom-Laeufe beim Zurueckschwimmen, aber NUR nach einem
            // echten Stopp. Ohne Stopp ist es die Fortsetzung desselben Laufs — die blinde
            // 25-s-Sperre hat sonst den halben Lauf verschluckt (s. watch/source/SessionRecorder.mc).
            val gesperrt = tMs - runEndedMs < RUN_REARM_COOLDOWN_MS && minSpeedSeitEnde < 1.5
            if (gesperrt) {
                foilEnterStreak = 0
            } else {
                foilEnterStreak = if (sp3Kmh >= 10.0) foilEnterStreak + 1 else 0
                if (foilEnterStreak >= RUN_ENTER_DWELL) {
                    foiling = true; foilExitStreak = 0
                    // Kein echter Stopp seit dem letzten Lauf-Ende -> derselbe Lauf. Der Server
                    // fuehrt die beiden zusammen (_merge_no_stop, ohne Zeitfenster), also zaehlt
                    // die Uhr sie auch als einen.
                    runIstFortsetzung = runCount > 0 && minSpeedSeitEnde >= 1.5
                    // Sprung im Kilometerzaehler (GPS-Glitch) darf keine Fortsetzung sein — sonst
                    // erbt der Lauf die ganze Luecke. Grenze wie beim Max-Speed: 32 km/h.
                    if (runIstFortsetzung) {
                        val luecke = tMs - lastRunStartMs
                        val strecke = dist - lastRunStartDist
                        if (luecke <= 0 || strecke < 0 || strecke / (luecke / 1000.0) > MAX_PLAUSIBLE_MPS) {
                            runIstFortsetzung = false
                        }
                    }
                    minSpeedSeitEnde = 99.0
                    if (runIstFortsetzung) {
                        // Denselben Lauf weiterfuehren -> Dauer/Distanz zeigen am Ende den GANZEN
                        // Lauf statt nur das letzte Bruchstueck.
                        runStartMs = lastRunStartMs
                        runStartDist = lastRunStartDist
                        if (lastRunMaxMps > runMaxMps) runMaxMps = lastRunMaxMps
                        if (lastRunMaxHr > runMaxHr) runMaxHr = lastRunMaxHr
                    } else {
                        // Lauf-Start auf den Dwell-Beginn zurückdatieren (wie Garmin).
                        runStartMs = tMs - RUN_ENTER_DWELL * 1000L
                        runStartDist = dist
                        runMaxMps = spdMaxGlatt
                        runMaxHr = if (lastHr > 0 && tMs - lastHrMs <= PULS_ALT_MS) lastHr else 0
                        markDistN = 0; markTimeN = 0   // neuer Lauf -> Marken von vorn
                    }
                }
            }
        } else {
            if (spdMaxGlatt > runMaxMps) runMaxMps = spdMaxGlatt
            if (lastHr > runMaxHr && tMs - lastHrMs <= PULS_ALT_MS) runMaxHr = lastHr
            foilExitStreak = if (sp3Kmh < 9.0) foilExitStreak + 1 else 0
            val trennen = luecke.trennen
            luecke.trennen = false
            if (foilExitStreak >= RUN_EXIT_DWELL || trennen) {
                foiling = false; foilEnterStreak = 0
                // Lauf-Ende auf den Dwell-Beginn zurückdatieren; Kennzahlen festhalten.
                var durMs = (tMs - RUN_EXIT_DWELL * 1000L - runStartMs).coerceAtLeast(0)
                var distM = (dist - runStartDist).coerceAtLeast(0.0)
                minSpeedSeitEnde = 99.0
                runEndedMs = tMs   // Re-Arm-Cooldown starten
                // GPS-Luecke direkt vor dem Ende, ueber die nicht weitergefahren wurde (Sturz, Uhr unter Wasser): Lauf
                // endet am letzten guten Fix davor (LaufLuecke, wie Garmin, 12.11.2026).
                luecke.schnitt(tMs, runStartMs)?.let { sn ->
                    durMs = (sn.t - runStartMs).coerceAtLeast(0)
                    distM = (sn.d - runStartDist).coerceAtLeast(0.0)
                    if (sn.hr > 0) runMaxHr = sn.hr
                    minSpeedSeitEnde = 0.0    // echter Stopp -> Neustart ist keine Fortsetzung
                    if (trennen) runEndedMs = tMs - RUN_REARM_COOLDOWN_MS
                }
                // Zu kurz/zu langsam = kein Lauf (Server: MIN_SEGMENT_S 5 s, Floor 2,0 m/s).
                val schnellGenug = durMs > 0 && distM / (durMs / 1000.0) >= MIN_RUN_AVG_MPS
                if (!runIstFortsetzung && (durMs < MIN_RUN_MS || !schnellGenug)) {
                    runMaxHr = 0
                    return false
                }
                lastRunStartMs = runStartMs
                lastRunStartDist = runStartDist
                lastRunDurMs = durMs
                lastRunDistM = distM
                lastRunAvgMps = if (durMs > 0) lastRunDistM / (durMs / 1000.0) else 0.0
                lastRunMaxMps = runMaxMps
                if (runMaxMps > maxMps) maxMps = runMaxMps   // Session-V-max nur aus gewerteten Laeufen
                lastRunMaxHr = runMaxHr
                runMaxHr = 0
                laufSumme.laufEnde(distM, durMs, runIstFortsetzung)   // VOR dem Ruecksetzen der Flagge
                if (!runIstFortsetzung) runCount++
                runIstFortsetzung = false
            }
        }
        return foiling
    }

    private val _state = MutableStateFlow(State())
    val state = _state.asStateFlow()

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val lock = Any()
    private val accel = ArrayList<Short>(8192)
    private var accelT0 = 0
    private val gps = ArrayList<DoubleArray>(256)
    private var lastHr = 0
    private var lastHrMs = 0          // wann der letzte ECHTE Messwert kam (elapsedMs)
    private var letzteGpsT = -1       // Zeitstempel des letzten GPS-Punkts (aktive ms), s. GpsZeit
    // Live-Kennzahlen
    private var prevLat = Double.NaN
    private var prevLon = Double.NaN
    private var alteFixes = 0        // Fixes in Folge, deren MESSUNG aelter als FIX_ALT_MS war
    private val genauigkeit = Genauigkeit()   // erkennt eine Platzhalter-Genauigkeit (s. dort)
    private var distM = 0.0
    private var maxMps = 0.0
    private var hrSum = 0L
    private var hrCount = 0
    private var maxHrV = 0
    private val spWin = ArrayList<DoubleArray>(8)  // [t_ms, mps] für 3-s-Fenster

    private var uuid = ""
    private var startMs = 0L
    private var chunkIndex = 0
    // Volatile: der Beschleunigungssensor liefert seit 1.2.40 auf einem eigenen Thread.
    @Volatile private var running = false
    private var appCtx: Context? = null
    private var draining = false

    private fun nowIso(): String {
        val f = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        f.timeZone = TimeZone.getTimeZone("UTC")
        return f.format(java.util.Date())
    }
    // --- PAUSE (24.09.2026) ------------------------------------------------------------------
    // Jan: „sowie die gesamte PAUSE moeglichkeit die dann auch schon versucht hochzuladen so wie
    // auch bei garmin." Zwei Dinge sind daran heikel, beide von Garmin uebernommen:
    //
    //  1. DIE ZEITACHSE BLEIBT LUECKENLOS. `elapsedMs()` liefert AKTIVE Zeit — die Pausendauer
    //     steht in `pausedMs` und das Fenster in `pauseListe`. Genau das erwartet der Server
    //     (ingest.py: „der GPS-Zeitstempel ist AKTIVE Zeit, die Pausen fehlen darin"); er addiert
    //     die Dauer fuer `ended_at` selbst wieder dazu. Mit Wanduhr klaffte ein Loch in der
    //     Accel-Achse, und die gemessene Rate liefe ueber die Pause hinweg.
    //  2. DIE PAUSE IST DIE GELEGENHEIT ZUM HOCHLADEN — s. `teilUpload`.
    @Volatile var paused = false
        private set
    private var pausedMs = 0L
    private var pauseStartMs = 0L
    private var pauseBeiMs = 0
    private val pauseListe = mutableListOf<Pair<Int, Int>>()

    /** AKTIVE Zeit seit dem Start. In der Pause steht sie still. Oeffentlich fuer die Anzeige: `elapsedSec`
     *  im Zustand zieht nur mit GPS-Positionen nach — ohne GPS stand die Zeit (25.10.2026). */
    fun elapsedMs(): Int {
        if (paused) return pauseBeiMs
        return (System.currentTimeMillis() - startMs - pausedMs).toInt()
    }

    /** Millisekunden seit 1970 -> dasselbe ISO-Format wie `nowIso()`. */
    private fun isoVonMillis(ms: Long): String {
        val f = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        f.timeZone = TimeZone.getTimeZone("UTC")
        return f.format(java.util.Date(ms))
    }

    /** `started_at` (ISO, UTC) plus `ms` Millisekunden. Bei unlesbarem Start: null. */
    private fun isoPlusMs(startIso: String, ms: Long): String? = try {
        val f = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        f.timeZone = TimeZone.getTimeZone("UTC")
        isoVonMillis(f.parse(startIso)!!.time + ms)
    } catch (_: Throwable) {
        null
    }

    // Aufnahme startet rein lokal: KEIN Netz nötig (kein Pairing, kein Online).
    // Rohdaten werden persistent in den LocalStore geschrieben; der Upload passiert
    // später per drain(), sobald die Uhr gepairt + online ist.
    var sessionFoilId: Int? = null   // auf der Uhr gewählte Foil (Metadaten) -> foil_id im Meta
    var sessionSportClass: String? = null   // auf der Uhr gewaehlte Sportart (19.10.2026) -> sport_class im Meta

    fun start(ctx: Context) {
        if (running) return
        appCtx = ctx.applicationContext
        Api.load(ctx)
        // Aufzeichnungsmodus aus den gecachten Einstellungen (pro Konto), offline-tauglich.
        recordMode = ctx.getSharedPreferences("pumpfoil", Context.MODE_PRIVATE)
            .getString("record_mode", "full") ?: "full"
        accelHzActual = if (recordMode == "lite") ACCEL_HZ_LITE else ACCEL_HZ
        uuid = UUID.randomUUID().toString()
        startMs = System.currentTimeMillis()
        // Lauf-Marke setzen: liegt sie beim naechsten App-Start noch da, ist die App waehrend
        // dieser Aufnahme gestorben (s. LocalStore.setzeLaufMarke).
        LocalStore.setzeLaufMarke(ctx)
        chunkIndex = 0
        synchronized(lock) { accel.clear(); gps.clear(); spWin.clear() }
        prevLat = Double.NaN; prevLon = Double.NaN; alteFixes = 0; lastHrMs = 0; letzteGpsT = -1; genauigkeit.reset()
        messwegGps = "lm"; messwegGpsNeu = 0; messwegGpsWechsel = ""; messwegAccel = "normal"; messwegWach = false
        messwegAccelNeu = 0; messwegAccelStillMs = 0L
        messwegDisplayAn = false; displayAn.value = false
        messwegAccelFifo = -1; messwegAmbientN = 0; messwegAmbientMs = 0L; ambientSeit = 0L; messwegGeweckt = 0
        messwegPulsNeu = 0; messwegPulsEnde = ""
        distM = 0.0; maxMps = 0.0; maxGlattWin.clear(); spdMaxGlatt = 0.0; hrSum = 0; hrCount = 0; maxHrV = 0; lastHr = 0
        val meta = JSONObject()
            .put("session_uuid", uuid)
            .put("started_at", nowIso())
            .put("sport", "pumpfoil")
            .put("gps_hz", 1)
            .put("accel_hz", accelHzActual)
            .put("accel_scale", ACCEL_SCALE.toInt())
        // Eigene App-Version zur Session (Server: sessions.app_version). Zum Aufnahmezeitpunkt in
        // meta.json festgeschrieben -> ein spät hochgeladener Alt-Mitschnitt behält die Version, mit
        // der er aufgenommen wurde (der Fallback über DeviceToken.app_version wäre dann schon weiter).
        // Leerer Wert würde die Server-Prüfung verletzen -> weglassen.
        appVersion(ctx).takeIf { it.isNotBlank() }?.let { meta.put("app_version", it) }
        sessionFoilId?.let { meta.put("foil_id", it) }   // gewählte Foil (Metadaten), unabhängig vom Alarm
        sessionSportClass?.let { meta.put("sport_class", it) }   // gewaehlte Sportart; Server: owner
        LocalStore.writeMeta(ctx, uuid, meta)
        running = true
        foiling = false; foilEnterStreak = 0; foilExitStreak = 0; runEndedMs = -100000L
        runCount = 0; runStartMs = 0; runStartDist = 0.0; runMaxMps = 0.0
        markDistN = 0; markTimeN = 0
        lastRunDurMs = 0; lastRunDistM = 0.0; lastRunAvgMps = 0.0; lastRunMaxMps = 0.0
        lastRunStartMs = 0L; lastRunStartDist = 0.0; minSpeedSeitEnde = 99.0; runIstFortsetzung = false
        luecke = LaufLuecke()
        laufSumme.reset()
        runMaxHr = 0; lastRunMaxHr = 0
        paused = false; pausedMs = 0L; pauseStartMs = 0L; pauseBeiMs = 0; pauseListe.clear()
        _state.value = State(recording = true, status = I18n.t("rec.recording"),
            pendingCount = LocalStore.pendingCount(ctx))
        scope.launch { flushLoop() }
    }

    /**
     * Aufnahme PAUSIEREN. Sensoren schaltet der Dienst ab (er haelt sie), hier faellt die
     * Zeitrechnung an — und das Bisherige darf hochgehen.
     */
    fun pause(ctx: Context) {
        if (!running || paused) return
        pauseBeiMs = elapsedMs()          // Position auf der aktiven Achse, VOR dem Anhalten
        paused = true
        pauseStartMs = System.currentTimeMillis()
        LocalStore.loescheLaufMarke(ctx)  // in der Pause ist nichts „mitten in der Aufnahme"
        _state.value = _state.value.copy(paused = true, status = I18n.t("rec.paused"))
        scope.launch { teilUpload(ctx) }
    }

    /** Aufnahme FORTSETZEN: Pausendauer aufaddieren, Fenster festhalten. */
    /** Aus PauseMahnung: die Pause ist wieder 10 min alt. */
    fun pauseMahnen() {
        if (!running || !paused) return
        _state.value = _state.value.copy(pauseMahnung = _state.value.pauseMahnung + 1)
    }

    fun resume(ctx: Context) {
        if (!running || !paused) return
        val dauer = System.currentTimeMillis() - pauseStartMs
        if (dauer > 0) {
            pausedMs += dauer
            pauseListe.add(pauseBeiMs to dauer.toInt())
        }
        paused = false
        luecke = LaufLuecke()   // eine Luecke ueber die Pause hinweg ist keine
        LocalStore.setzeLaufMarke(ctx)
        _state.value = _state.value.copy(paused = false, status = I18n.t("rec.recording"), pauseMahnung = 0)
    }

    /**
     * Die LAUFENDE Session einmal senden, ohne sie abzuschliessen.
     *
     * Getrennt von `drain`: das arbeitet fertige Aufnahmen ab und raeumt sie danach lokal weg.
     * Hier darf beides nicht passieren — die Aufnahme laeuft weiter und braucht ihre Dateien.
     * Abgeschlossen wird mit /analyze statt /complete; der Server rechnet durch und haelt die
     * Session auf `live`, damit die Laeufe auf dem Handy schon zu sehen sind.
     */
    private suspend fun teilUpload(ctx: Context) {
        if (!paused || Api.deviceToken == null || !Api.isOnline(ctx)) return
        try {
            flushAll()
            val dir = LocalStore.dir(ctx, uuid)
            val start = LocalStore.readJson(java.io.File(dir, "session.json")) ?: return
            Api.startSession(start)
            // In Sammel-Anfragen (s. Api.uploadChunks); nach jeder pruefen, ob fortgesetzt wurde.
            for (paket in Sammel.pakete(LocalStore.chunkFiles(dir), Sammel.GROESSE)) {
                if (!paused) return          // fortgesetzt -> nicht weiter senden
                val chunks = paket.mapNotNull { LocalStore.readJson(it) }
                if (chunks.isNotEmpty()) Api.uploadChunks(uuid, chunks)
            }
            if (paused) Api.analyze(uuid)
        } catch (e: Exception) {
            // Folgenlos: es geht nichts verloren, und beim Beenden laeuft der normale Weg
            // ohnehin noch einmal.
        }
    }

    fun stop() {
        if (!running) return
        running = false
        val ctx = appCtx ?: return
        scope.launch {
            _state.value = _state.value.copy(recording = false, status = I18n.t("rec.saving"))
            flushAll()
            // Puls-Diagnose mitschreiben (15.09.2026). Ohne sie ist ein Puls-Ausfall von
            // aussen nicht von „Nutzer traegt die Uhr zu locker" zu unterscheiden — genau daran
            // haben wir bei einem Nutzer eine Woche verloren, waehrend die Ursache eine
            // Plattform-Regression auf seiner Uhr war. Jetzt steht in jeder Aufnahme, ob
            // ueberhaupt gemessen wurde und wie viele Werte ankamen.
            LocalStore.loescheLaufMarke(ctx)   // sauberes Ende -> keine Absturz-Meldung
            // Aus der Pause heraus beenden: das offene Fenster zaehlt noch mit, sonst faellt die
            // letzte Pause unter den Tisch und `ended_at` waere um ihre Dauer zu frueh.
            if (paused) {
                val dauer = System.currentTimeMillis() - pauseStartMs
                if (dauer > 0) { pausedMs += dauer; pauseListe.add(pauseBeiMs to dauer.toInt()) }
                paused = false
            }
            val pausenJson = org.json.JSONArray()
            for ((pos, dauer) in pauseListe) {
                pausenJson.put(org.json.JSONArray().put(pos).put(dauer))
            }
            LocalStore.writeComplete(ctx, uuid, JSONObject()
                .put("ended_at", nowIso()).put("total_chunks", chunkIndex)
                .apply { if (pausenJson.length() > 0) put("pauses", pausenJson) }
                .put("hr_samples", hrCount)
                .put("messweg", JSONObject().put("gps", messwegGps).put("gps_neu", messwegGpsNeu)
                    .put("gps_wechsel", messwegGpsWechsel).put("accel", messwegAccel)
                    .put("puls_neu", messwegPulsNeu).put("puls_ende", messwegPulsEnde).put("wach", messwegWach)
                    .put("accel_neu", messwegAccelNeu).put("accel_still_s", (messwegAccelStillMs / 1000L).toInt())
                    .put("display_an", messwegDisplayAn)
                    .put("accel_fifo", messwegAccelFifo).put("ambient_n", messwegAmbientN)
                    .put("ambient_s", ((messwegAmbientMs + ambientLaufendMs()) / 1000L).toInt()).put("geweckt", messwegGeweckt))
                .put("hr_source", when {
                    hrCount == 0 -> "none"
                    _state.value.pulsMessung -> "active"
                    else -> "passive"
                }))
            _state.value = _state.value.copy(
                status = I18n.t("saved.title"), pendingCount = LocalStore.pendingCount(ctx))
            drain(ctx)   // sofort hochladen, falls gepairt + online
        }
    }

    /** Aufnahme VERWERFEN: beenden und lokal löschen — KEIN complete, KEIN Upload. Ganzer
     *  Session-Ordner weg (kein meta.json) -> wird auch nicht als „interrupted" später hochgeladen. */
    fun discard() {
        if (!running) return
        running = false   // stoppt flushLoop + Sensor-Ingestion
        val ctx = appCtx ?: return
        val sid = uuid
        scope.launch {
            LocalStore.loescheLaufMarke(ctx)   // verworfen ist auch ein sauberes Ende
            LocalStore.delete(ctx, sid)
            _state.value = _state.value.copy(
                recording = false, status = "", pendingCount = LocalStore.pendingCount(ctx))
        }
    }

    fun refreshPending(ctx: Context) {
        appCtx = ctx.applicationContext
        _state.value = _state.value.copy(pendingCount = LocalStore.pendingCount(ctx))
    }

    /** Nur für Screenshots/Debug: setzt einen aktiven Aufnahme-Zustand mit festen Werten,
     *  ohne echte Sensoren/GPS (siehe DemoReceiver + scripts/wear-demo.sh). */
    fun demo(speedKmh: Double, hr: Int, pulsMessung: Boolean = true) {
        running = false   // echte Sensor-/GPS-Callbacks ignorieren, sonst überschreiben sie die Demo-Werte
        _state.value = _state.value.copy(
            recording = true, starting = false, status = "", pulsMessung = pulsMessung,
            speedKmh = speedKmh, speed3sKmh = speedKmh, maxSpeedKmh = speedKmh + 1.2, avgSpeedKmh = speedKmh - 0.8,
            distanceM = 1234.0, elapsedSec = 312, isFoiling = true, runCount = 3,
            runDurationMs = 84_000, runDistanceM = 420.0, runMaxSpeedKmh = speedKmh + 1.2,
            lastRunDurationMs = 96_000, lastRunDistanceM = 480.0,
            lastRunAvgSpeedKmh = speedKmh - 0.5, lastRunMaxSpeedKmh = speedKmh + 0.9,
            allRunsDistanceM = 1380.0, allRunsDurationMs = 276_000,
            hr = hr, maxHr = hr + 6, avgHr = hr - 4, hrSamples = 1,
            // Demo: „passiv" heisst hier ein alter Wert (59 s), sonst ein frischer.
            hrAlterS = if (pulsMessung) 0 else 59,
        )
    }

    /** Lädt fertig aufgezeichnete Sessions hoch, sobald gepairt + online. */
    fun drain(ctx: Context) {
        if (draining) return
        if (Api.deviceToken == null) return
        draining = true
        scope.launch {
            var failed = false
            try {
                // Gestrandete Aufnahmen (Crash/Kill vor Stop) finalisieren -> kein Datenverlust.
                // Läuft auch offline (rein lokal); danach zählen sie als „fertig" zum Upload.
                recoverInterrupted(ctx)
                val pend = LocalStore.pendingCount(ctx)
                _state.value = _state.value.copy(pendingCount = pend)
                if (!Api.isOnline(ctx)) {
                    if (pend > 0) _state.value = _state.value.copy(uploadError = "offline", uploading = false)
                    return@launch
                }
                _state.value = _state.value.copy(uploadError = "")
                for (dir in LocalStore.completedSessions(ctx)) {
                    try {
                        uploadSession(ctx, dir)
                        _state.value = _state.value.copy(uploadsFertig = _state.value.uploadsFertig + 1)
                    }
                    catch (e: ApiException) {
                        failed = true
                        if (e.status == 401) {
                            // Token serverseitig ungültig -> frisches vom Phone anfordern (Companion).
                            // Weiteres Hämmern mit dem schlechten Token ist sinnlos -> abbrechen.
                            _state.value = _state.value.copy(uploadError = "auth")
                            WearLink.requestToken(ctx)
                            break
                        }
                        _state.value = _state.value.copy(
                            uploadError = if (Api.isOnline(ctx)) "server" else "offline")
                    }
                    catch (e: Exception) {
                        // Chunks/Session bleiben lokal -> später erneut. Ursache fürs UI festhalten.
                        failed = true
                        _state.value = _state.value.copy(
                            uploadError = if (Api.isOnline(ctx)) "server" else "offline")
                    }
                }
            } finally {
                draining = false
                _state.value = _state.value.copy(
                    uploading = false,
                    status = "",   // „lade hoch…" wieder entfernen (blieb sonst hängen)
                    pendingCount = LocalStore.pendingCount(ctx),
                    uploadSent = 0, uploadTotal = 0,
                    uploadError = if (!failed) "" else _state.value.uploadError)
            }
        }
    }

    // Abgebrochene Aufnahmen (kein complete.json) finalisieren: synthetisches complete.json
    // mit der Anzahl persistierter Chunks -> Session wird normal hochgeladen statt zu stranden.
    // Die gerade laufende Aufnahme bleibt ausgenommen.
    //
    // ENDZEITPUNKT AUS DEN DATEN, nicht `nowIso()` — bis 17.09.2026 stand hier die Uhrzeit der
    // RETTUNG. Eine so wiederhergestellte Session behauptete damit Zeit, fuer die sie keine
    // Daten hat: bei Fahrer A (Session A) lief sie angeblich 30,5 Minuten, GPS UND Accel enden aber (Fall 2026-09-17-c)
    // beide auf Sekunde 1619 von 1831 — die App war 3 Minuten 32 vorher gestorben, und er ist
    // ahnungslos weitergefahren. Die Auswertung stoert das nicht (sie trimmt auf die Daten),
    // die angezeigte Dauer und jede Abdeckungs-Rechnung aber schon.
    private fun recoverInterrupted(ctx: Context) {
        val active = if (running) uuid else null
        for (dir in LocalStore.interruptedSessions(ctx, active)) {
            val chunks = LocalStore.chunkFiles(dir)
            if (chunks.isEmpty()) { continue }
            LocalStore.writeComplete(ctx, dir.name, JSONObject()
                .put("ended_at", endeAusDaten(dir, chunks)).put("total_chunks", chunks.size))
        }
    }

    /**
     * Wann hat diese abgebrochene Aufnahme wirklich aufgehoert?
     *
     * Erste Wahl ist der letzte GPS-Messpunkt: seine Millisekunde ist relativ zum Start, und
     * `started_at` steht in der meta.json — zusammen ergibt das den echten Zeitpunkt. Gibt es
     * keine GPS-Chunks (reine Accel-Aufnahme, Uhr ohne Fix), bleibt die Schreibzeit der juengsten
     * Chunk-Datei: der Puffer wird alle 10 s geleert, die liegt also hoechstens 10 s daneben.
     * Faellt beides aus, lieber `nowIso()` als gar nichts — dann ist es wie vorher.
     */
    private fun endeAusDaten(dir: java.io.File, chunks: List<java.io.File>): String = try {
        val start = LocalStore.readJson(java.io.File(dir, "meta.json"))?.optString("started_at")
        val letzteGps = chunks.filter { LocalStore.chunkKind(it) == "gps" }.maxByOrNull { it.name }
        var iso: String? = null
        if (start != null && start.isNotEmpty() && letzteGps != null) {
            val data = LocalStore.readJson(letzteGps)?.optJSONArray("data")
            if (data != null && data.length() > 0) {
                // Ein GPS-Sample ist [elapsedMs, lat, lon, …] — s. flushGps().
                val ms = data.optJSONArray(data.length() - 1)?.optLong(0) ?: 0L
                if (ms > 0) iso = isoPlusMs(start, ms)
            }
        }
        iso ?: isoVonMillis(chunks.maxOf { it.lastModified() })
    } catch (_: Throwable) {
        nowIso()
    }

    // Wie viele Chunks parallel? Über eigenes Netz der Uhr (WLAN/LTE/Ethernet) aggressiv (6),
    // über die Bluetooth-Proxy-Verbindung zum Telefon sanft (2). Fehlerfrei defensiv -> 2.
    private fun uploadPool(ctx: Context): Int {
        return try {
            val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as android.net.ConnectivityManager
            val caps = cm.getNetworkCapabilities(cm.activeNetwork)
            val fast = caps != null && (
                caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) ||
                caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_CELLULAR) ||
                caps.hasTransport(android.net.NetworkCapabilities.TRANSPORT_ETHERNET))
            if (fast) 6 else 2
        } catch (_: Throwable) { 2 }
    }

    private suspend fun uploadSession(ctx: Context, dir: java.io.File) {
        val meta = LocalStore.readJson(java.io.File(dir, "meta.json")) ?: return
        val sid = meta.getString("session_uuid")
        // GPS-first: GPS-Chunks zuerst in den Pool einreihen (stabil -> Index-Reihenfolge bleibt
        // je Gruppe erhalten). Bei abgebrochenem Upload ist damit die GPS-Spur zuerst vollständig
        // -> Session server-seitig als gps_only analysierbar statt hängend. Parität zu Server/Web.
        val chunkFiles = LocalStore.chunkFiles(dir).sortedBy { if (LocalStore.chunkKind(it) == "gps") 0 else 1 }
        // Chunks werden erst nach bestätigtem /complete gelöscht -> kein Datenverlust;
        // bereits empfangene Chunks (received_chunks) werden übersprungen (Resume).
        // expected_chunks: der Server macht daraus `upload_total` (sessions.py:199) und alle
        // Oberflaechen zeigen dann "x von y" statt eines unbestimmten Balkens. Hier ist die Zahl
        // exakt bekannt — die Aufnahme ist fertig, die Chunks liegen auf der Platte. Waehrend
        // einer LAUFENDEN Aufnahme darf sie NICHT gesendet werden: sie waere zu klein, und der
        // Fortschritt liefe ueber sein eigenes Ziel hinaus.
        meta.put("expected_chunks", chunkFiles.size)
        // Uhr-Modell MIT DER AUFNAHME melden — bis 17.09.2026 tat das nur die Apple Watch, und
        // der Server ist laengst darauf eingerichtet (`naming.modell_aus_session` nennt „Wear:
        // SM-R915F" als Beispiel, `ingest.py` zieht daraus das Geraete-Label nach).
        //
        // Warum es noetig ist: beim PAIRING kommt das Label nicht immer von der Uhr. Von 122
        // Wear-Aufnahmen der letzten 45 Tage liefen 77 unter der blossen Gattung „Wear OS", von
        // 15 verschiedenen Nutzern — wir wussten also bei der Mehrheit unserer Wear-Flotte nicht,
        // welche Uhr das ueberhaupt ist. Aufgefallen bei der Puls-Untersuchung zu Fahrer A: sein (Fall 2026-09-17-d)
        // aelteres Token trug noch „Xiaomi Watch 2 Pro", sein aktuelles nur noch „Wear OS".
        //
        // MANUFACTURER nur als Rueckfall: `Build.MODEL` ist der Name, den auch das Pairing nimmt,
        // und ein doppelter Hersteller davor macht aus „SM-L705F" nur „samsung SM-L705F". Ist
        // MODEL leer — genau der Fall, der oben zur Gattung gefuehrt hat —, ist der Hersteller
        // immer noch besser als nichts. Bleibt beides leer, schicken wir das Feld GAR NICHT:
        // ein leerer Wert wuerde ein bereits aufgeloestes Label ueberschreiben.
        val geraet = android.os.Build.MODEL?.trim()?.takeIf { it.isNotEmpty() }
            ?: android.os.Build.MANUFACTURER?.trim()?.takeIf { it.isNotEmpty() }
        if (geraet != null) {
            meta.put("device_model", "$geraet · Wear OS (Android ${android.os.Build.VERSION.RELEASE})")
        }
        val res = Api.startSession(meta)
        val received = HashSet<Int>()
        res.optJSONArray("received_chunks")?.let { a ->
            for (i in 0 until a.length()) received.add(a.getInt(i))
        }
        _state.value = _state.value.copy(
            uploading = true, status = I18n.t("saved.uploading"), uploadError = "",
            uploadTotal = chunkFiles.size, uploadSent = received.size.coerceAtMost(chunkFiles.size))
        // Chunks PARALLEL hochladen (Server nimmt sie in beliebiger Reihenfolge, je Index eigene
        // Datei/Zeile -> kollisionsfrei). Pool adaptiv: über eigenes WLAN/LTE der Uhr aggressiv,
        // über die Bluetooth-Bridge zum Telefon sanft. JSON erst im Permit lesen (Speicher bremsen).
        val sent = AtomicInteger(received.size.coerceAtMost(chunkFiles.size))
        val sem = Semaphore(uploadPool(ctx))
        // SAMMEL-ANFRAGEN (29.09.2026): bis zu `Sammel.GROESSE` Chunks je Anfrage statt einer.
        // Die Chunks selbst bleiben dieselben (gleiche Indizes, Resume, Vollstaendigkeit), nur die
        // Anfragen werden weniger. Schon Empfangenes faellt vorher heraus (Index aus dem Namen),
        // die GPS-first-Reihenfolge bleibt.
        val offen = chunkFiles.filter { f -> LocalStore.chunkIndex(f.name)?.let { it !in received } ?: true }
        coroutineScope {
            Sammel.pakete(offen, Sammel.GROESSE).map { paket ->
                async(Dispatchers.IO) {
                    sem.withPermit {
                        val chunks = paket.mapNotNull { LocalStore.readJson(it) }
                        if (chunks.isEmpty()) return@withPermit
                        val gesendet = chunks.map { it.optInt("index", -1) }.toSet()
                        val ok = Api.uploadChunks(sid, chunks)
                        // Nur quittiert zaehlt. Fehlt etwas, schlaegt der Upload fehl und laeuft
                        // spaeter erneut — wie frueher bei einem abgelehnten Einzel-Chunk.
                        if (!ok.containsAll(gesendet)) throw ApiException(400, "chunk rejected")
                        _state.value = _state.value.copy(uploadSent = sent.addAndGet(chunks.size).coerceAtMost(chunkFiles.size))
                    }
                }
            }.awaitAll()
        }
        val comp = LocalStore.readJson(java.io.File(dir, "complete.json"))
        Api.complete(sid, comp?.optString("ended_at") ?: nowIso(), comp?.optInt("total_chunks") ?: chunkIndex,
                     // -1 / null = nicht gemeldet; der Server laesst das Feld dann in Ruhe.
                     // Abgebrochene Aufnahmen (synthetisches complete.json) haben es nicht.
                     comp?.optInt("hr_samples", -1)?.takeIf { it >= 0 },
                     comp?.optString("hr_source")?.takeIf { it.isNotEmpty() },
                     // Pausenfenster aus complete.json — sie stehen dort seit 24.09. und
                     // muessen den Weg ueber die Warteschlange ueberstehen, weil zwischen Stop
                     // und Upload ein App-Neustart liegen kann.
                     comp?.optJSONArray("pauses"),
                     messweg = comp?.optJSONObject("messweg"))
        LocalStore.delete(ctx, sid)   // erst NACH /complete -> serverseitig sicher vorhanden
    }

    // --- Sensor-Eingang (vom Service aufgerufen) ---

    /** @param alterMs Alter der MESSUNG (aus `SensorEvent.timestamp`), -1 = unbekannt. Mit
     *  Hardware-Batching kommen die Werte gebuendelt und verspaetet an (Wear 1.2.40) — der Block
     *  beginnt dann, wann sein erster Wert GEMESSEN wurde, nicht wann er ankam. */
    fun addAccel(x: Float, y: Float, z: Float, alterMs: Long = -1L) {
        if (!running) return
        synchronized(lock) {
            if (accel.isEmpty()) accelT0 = if (alterMs >= 0) (elapsedMs() - alterMs).toInt().coerceAtLeast(0)
                                           else elapsedMs()
            accel.add(toI16(x / G * ACCEL_SCALE))
            accel.add(toI16(y / G * ACCEL_SCALE))
            accel.add(toI16(z / G * ACCEL_SCALE))
        }
    }
    // Vom RecorderService gesetzt, wenn requestLocationUpdates an der fehlenden Berechtigung
    // scheitert (SecurityException). Ohne Positionen ist der Mitschnitt fuer die Auswertung
    // wertlos -> die UI sagt es, statt stumm Accel zu sammeln.
    fun setGpsDenied(v: Boolean) {
        _state.value = _state.value.copy(gpsDenied = v)
    }

    // Messweg-Diagnose fuer den Server (Wear 1.2.40): woher kam das GPS, wie oft musste es neu
    // angefordert werden, lief die Beschleunigung gebuendelt. Ohne das waere ein GPS-Abbruch wie
    // bei Fahrer A/Fahrer B (07.10.2026) wieder nur aus den Daten zu erraten. (Fall 2026-10-07-b)
    @Volatile var messwegGps = "lm"          // "hs" = Health Services, "lm" = LocationManager (Uhr-GNSS)
    @Volatile var messwegGpsNeu = 0          // GPS neu angefordert (Waechter)
    @Volatile var messwegGpsWechsel = ""     // Grund, falls von Health Services zurueckgefallen
    @Volatile var messwegAccel = "normal"    // "batch" = Wake-up + Hardware-Batching, "normal"
    @Volatile var messwegWach = false        // CPU per WakeLock wach gehalten (normaler Accel, ab 1.2.44)
    @Volatile var messwegAccelNeu = 0        // normaler Accel nach Stille neu angemeldet (Accel-Waechter, 1.2.54)
    @Volatile var messwegAccelStillMs = 0L   // Summe der Accel-Stillen ueber 2 s waehrend der Aufnahme (1.2.54)
    @Volatile var messwegDisplayAn = false   // Display waehrend der Aufnahme angelassen (Sensor-Pausen, 1.2.54)
    // 1.2.55: Puffergroesse des normalen Accel (-1 = nicht angemeldet), Ambient-Phasen waehrend der Aufnahme
    // (Anzahl, Dauer) und wie oft der Bildschirm aus dem Ambient geweckt wurde (displayAn = "wecken").
    @Volatile var messwegAccelFifo = -1
    @Volatile var messwegAmbientN = 0
    @Volatile var messwegAmbientMs = 0L
    @Volatile var messwegGeweckt = 0
    @Volatile private var ambientSeit = 0L
    private fun ambientLaufendMs(): Long = if (ambientSeit > 0L) android.os.SystemClock.elapsedRealtime() - ambientSeit else 0L
    /** MainActivity.onEnterAmbient / onExitAmbient — zaehlt nur bei laufender, nicht pausierter Aufnahme. */
    fun ambientRein() {
        val st = _state.value
        if (!st.recording || st.paused || ambientSeit > 0L) return
        ambientSeit = android.os.SystemClock.elapsedRealtime(); messwegAmbientN++
    }
    fun ambientRaus() {
        if (ambientSeit > 0L) { messwegAmbientMs += ambientLaufendMs(); ambientSeit = 0L }
    }
    /** Display anlassen, solange aufgezeichnet wird (RecorderService.displayAnlassen; MainActivity setzt das Fenster-Flag). */
    val displayAn = MutableStateFlow(false)
    @Volatile var messwegPulsNeu = 0         // Uebung vom Puls-Waechter neu angefordert (1.2.43)
    @Volatile var messwegPulsEnde = ""       // fremdes Ende der Uebung: "ZUSTAND/endReason" (1.2.43)

    fun setGpsOhneHardware(v: Boolean) {
        _state.value = _state.value.copy(gpsOhneHardware = v)
    }

    // Standschwelle fuer die LIVE-Distanz. Ohne sie summiert jeder GPS-Fix seinen Abstand zum
    // Vorgaenger auf — auch wenn die Uhr am Steg liegt und nur der Empfang zittert. Gemessen an
    // 400 echten Sessions (26.08.): die ungefilterte Punkt-zu-Punkt-Summe liegt bis zu 53 %
    // ueber der ausgewerteten Distanz. Betroffen war nur die ANZEIGE (und die Lauf-Distanz, die
    // sich daraus ergibt) — die Rohdaten gehen unveraendert zum Server, der rechnet selbst.
    // Entschieden wird auf dem DOPPLER-Wert, nicht auf dem Abstand: er ist unabhaengig vom
    // Positions-Zittern. Nur wenn das Geraet keine Geschwindigkeit liefert (negativ = unbekannt),
    // faellt es auf eine Mindest-Verschiebung zurueck. Idee aus dem Zepp-PR eines Beitragenden, dort ueber ein
    // 5-s-Netto-Fenster geloest, weil Zepp weder Genauigkeit noch Doppler liefert.
    // Ab wann ein Fix „alt" ist, und wie viele alte hintereinander wir brauchen, bevor wir es
    // dem Nutzer sagen. 5 s ist grosszuegig (ein frischer Fix ist 0-2 s alt), 20 Fixes bei 1 Hz
    // sind rund 20 Sekunden — lang genug, dass ein einzelner Aussetzer beim Start keine Warnung
    // ausloest, kurz genug, dass niemand eine Stunde umsonst pumpt.
    // Wie alt ein Pulswert hoechstens sein darf, um noch mitgeschrieben zu werden. Bleibt der
    // Sensor stehen, schrieben wir bisher den LETZTEN bekannten Wert in jeden GPS-Punkt weiter —
    // in einem gemeldeten Fall stand so 1658 Sekunden lang derselbe Puls in der Aufnahme. Der
    // Server urteilt anhand der Puls-Antwort darueber, ob ein Lauf aus eigener Kraft war; ein
    // stehender Wert ergibt Antwort 0 und liess drei echte Laeufe als „Fremdkraft" aussortieren
    // (Meldung 03.09., Session A). Lieber KEIN Wert als ein erfundener. (Fall 2026-08-26-a)
    private const val PULS_ALT_MS = 10_000

    private const val FIX_ALT_MS = 5_000L
    private const val FIX_ALT_ANZAHL = 20

    private const val STAND_MPS = 0.5       // darunter gilt: wir stehen (1,8 km/h)
    private const val STAND_SCHRITT_M = 1.5 // Rueckfall ohne Doppler: Mindest-Verschiebung je Fix

    /** @param fixAlterMs Alter der MESSUNG (elapsedRealtime), nicht der Zustellung. -1 = unbekannt. */
    fun addGps(lat: Double, lon: Double, speedMps: Double, accuracyM: Double, fixAlterMs: Long = -1L) {
        if (!running) return
        // MESSZEIT statt Zustellzeit (s. `GpsZeit`). Bis 1.2.36 stand hier `elapsedMs()` — die Uhr
        // haelt Fixes manchmal minutenlang zurueck und liefert sie gebuendelt, dann landeten
        // hunderte Punkte in wenigen Sekunden und die Laeufe hatten 0 s Dauer.
        val tMs = synchronized(lock) { GpsZeit.stempel(elapsedMs(), fixAlterMs, letzteGpsT).also { letzteGpsT = it } }
        val spRaw = maxOf(0.0, speedMps)
        // Veraltete Fixes zaehlen. Wir verlassen uns bewusst NICHT darauf, dass sich die
        // Koordinaten nicht aendern — wer am Steg steht, steht auch wirklich still; ein echter
        // Fix ist trotzdem jede Sekunde neu GEMESSEN. Das Alter trennt beides sauber.
        if (fixAlterMs >= 0) {
            if (fixAlterMs > FIX_ALT_MS) alteFixes++ else alteFixes = 0
        }
        val stale = alteFixes >= FIX_ALT_ANZAHL
        // Qualitaets-Gate fuer alles Live (Anzeige, Max, Lauf-Erkennung): hAcc > 20 m -> 0.
        // Eine eingefrorene Ortung gehoert genauso hierher: ihre Position ist alt, ihr Tempo
        // ist 0, und ein daraus gebauter „Lauf" waere frei erfunden.
        // Eine Genauigkeit, die sich nie bewegt, ist KEINE Messung (s. `Genauigkeit`) — dann
        // entscheidet nur noch das Alter des Fixes.
        genauigkeit.sehen(accuracyM)
        val poor = genauigkeit.zuUngenau(accuracyM) || stale
        val sp = if (poor) 0.0 else spRaw
        synchronized(lock) {
            // 0 = kein Puls (der Server behandelt 0 wie „fehlt"): ein veralteter Wert waere
            // eine Erfindung, s. PULS_ALT_MS.
            // Betrag: der Fix kann jetzt AELTER sein als der letzte Pulswert (nachgereichte
            // Fixes) — dann gehoert ein Puls von „gerade eben" nicht zu ihm.
            val pulsFrisch = if (lastHr > 0 && kotlin.math.abs(tMs - lastHrMs) <= PULS_ALT_MS) lastHr else 0
            gps.add(doubleArrayOf(tMs.toDouble(), lat, lon, spRaw, pulsFrisch.toDouble(), accuracyM))
            // Distanz aufsummieren (Haversine zwischen Punkten) — aber nur, wenn wir uns
            // wirklich bewegen (s. STAND_MPS).
            if (!prevLat.isNaN()) {
                val schritt = haversine(prevLat, prevLon, lat, lon)
                val bewegt = if (speedMps >= 0.0) spRaw > STAND_MPS else schritt >= STAND_SCHRITT_M
                if (!poor && bewegt) distM += schritt
            }
            prevLat = lat; prevLon = lon
            spdMaxClean = maxKandidat(sp)
            maxGlattWin.add(doubleArrayOf(tMs.toDouble(), spdMaxClean))
            while (maxGlattWin.isNotEmpty() && tMs - maxGlattWin[0][0] > 3000) maxGlattWin.removeAt(0)
            spdMaxGlatt = maxGlattWin.map { it[1] }.sorted()[maxGlattWin.size / 2]
            // 3-s-Fenster pflegen.
            spWin.add(doubleArrayOf(tMs.toDouble(), sp))
            while (spWin.isNotEmpty() && tMs - spWin[0][0] > 3000) spWin.removeAt(0)
        }
        val sec = (tMs / 1000.0).coerceAtLeast(1.0)
        // MEDIAN statt Mittel — wie Garmin (speed3sMed), Zepp und der Server
        // (SMOOTH_WINDOW_S + _running_median). Ein einzelner Ausreisser haelt den Mittelwert
        // drei Sekunden lang oben und kann so einen Phantom-Lauf starten.
        val sp3 = if (spWin.isEmpty()) sp else spWin.map { it[1] }.sorted()[spWin.size / 2]
        luecke.fix(tMs.toLong(), distM, lat, lon, sp, !poor, runMaxHr, foiling)
        val nowFoiling = updateFoilingRun(sp3 * 3.6, tMs.toLong(), distM, sp)
        if (nowFoiling) pruefeMarken(tMs.toLong(), distM)
        // aktueller Lauf live (solange foilend), sonst letzter Lauf
        val runDur = if (nowFoiling) (tMs.toLong() - runStartMs).coerceAtLeast(0) else lastRunDurMs
        val runDist = if (nowFoiling) (distM - runStartDist).coerceAtLeast(0.0) else lastRunDistM
        val runMax = if (nowFoiling) runMaxMps else lastRunMaxMps
        // Summe aller Laeufe: gewertete + der laufende live. runIstFortsetzung gilt hier noch fuer
        // den laufenden Lauf (zurueckgesetzt wird sie erst an dessen Ende).
        val allDist = laufSumme.distM(if (nowFoiling) runDist else null, runIstFortsetzung)
        val allDur = laufSumme.durMs(if (nowFoiling) runDur else null, runIstFortsetzung)
        _state.value = _state.value.copy(
            gpsPoor = poor,
            gpsStale = stale,
            gpsFixes = _state.value.gpsFixes + 1,
            gpsLetzteMs = SystemClock.elapsedRealtime(),
            gpsGutMs = if (poor) _state.value.gpsGutMs else SystemClock.elapsedRealtime(),
            speedKmh = sp * 3.6,
            speed3sKmh = sp3 * 3.6,
            // gewertete Laeufe, dazu der laufende, sobald er die Mindestdauer hat
            maxSpeedKmh = (if (nowFoiling && tMs.toLong() - runStartMs >= MIN_RUN_MS) maxOf(maxMps, runMaxMps) else maxMps) * 3.6,
            distanceM = distM,
            avgSpeedKmh = distM / sec * 3.6,
            elapsedSec = (tMs / 1000).toLong(),
            hrAlterS = if (lastHrMs > 0) ((tMs - lastHrMs) / 1000).toInt() else -1,
            isFoiling = nowFoiling,
            runCount = runCount,
            runDurationMs = runDur,
            runDistanceM = runDist,
            runMaxSpeedKmh = runMax * 3.6,
            lastRunDurationMs = lastRunDurMs,
            lastRunDistanceM = lastRunDistM,
            lastRunAvgSpeedKmh = lastRunAvgMps * 3.6,
            lastRunMaxSpeedKmh = lastRunMaxMps * 3.6,
            lastRunMaxHr = lastRunMaxHr,
            allRunsDistanceM = allDist,
            allRunsDurationMs = allDur,
        )
    }
    /** Vom RecorderService gesetzt: misst Health Services gerade aktiv (true) oder nicht. */
    fun setPulsMessung(aktiv: Boolean) {
        if (_state.value.pulsMessung != aktiv) _state.value = _state.value.copy(pulsMessung = aktiv)
    }

    fun setHr(bpm: Int) {
        lastHr = bpm
        if (bpm > 0) lastHrMs = elapsedMs()
        if (bpm > 0) { hrSum += bpm; hrCount++; if (bpm > maxHrV) maxHrV = bpm }
        if (running) _state.value = _state.value.copy(
            hr = bpm, maxHr = maxHrV, avgHr = if (hrCount > 0) (hrSum / hrCount).toInt() else 0,
            hrSamples = hrCount, hrAlterS = if (bpm > 0) 0 else _state.value.hrAlterS)
    }

    private fun haversine(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val r = 6371000.0
        val p1 = Math.toRadians(lat1); val p2 = Math.toRadians(lat2)
        val dp = Math.toRadians(lat2 - lat1); val dl = Math.toRadians(lon2 - lon1)
        val a = Math.sin(dp / 2) * Math.sin(dp / 2) +
            Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2)
        return 2 * r * Math.asin(Math.min(1.0, Math.sqrt(a)))
    }

    private fun toI16(v: Double): Short =
        maxOf(-32768.0, minOf(32767.0, Math.round(v).toDouble())).toInt().toShort()

    // --- Flush / Upload ---

    private suspend fun flushLoop() {
        while (running) {
            delay(10_000)
            flushAll()
        }
    }
    // Chunks werden persistent lokal abgelegt (kein Netz). Upload via drain().
    private fun flushAll() { flushAccel(); flushGps() }

    private fun flushAccel() {
        val ctx = appCtx ?: return
        val buf: ShortArray; val t0: Int
        synchronized(lock) {
            if (accel.isEmpty()) return
            buf = ShortArray(accel.size) { accel[it] }; t0 = accelT0
            accel.clear()
        }
        val bb = ByteBuffer.allocate(buf.size * 2).order(ByteOrder.LITTLE_ENDIAN)
        for (s in buf) bb.putShort(s)
        val b64 = Base64.encodeToString(bb.array(), Base64.NO_WRAP)
        LocalStore.writeChunk(ctx, uuid, chunkIndex, JSONObject()
            .put("index", chunkIndex).put("kind", "accel").put("encoding", "int16-b64")
            .put("t0_ms", t0).put("count", buf.size / 3).put("data", b64))
        chunkIndex++
    }

    private fun flushGps() {
        val ctx = appCtx ?: return
        val buf: List<DoubleArray>
        synchronized(lock) {
            if (gps.isEmpty()) return
            buf = ArrayList(gps); gps.clear()
        }
        val arr = JSONArray()
        for (s in buf) { val a = JSONArray(); for (v in s) a.put(v); arr.put(a) }
        LocalStore.writeChunk(ctx, uuid, chunkIndex, JSONObject()
            .put("index", chunkIndex).put("kind", "gps").put("encoding", "json")
            .put("t0_ms", buf.first()[0].toInt()).put("count", buf.size).put("data", arr))
        chunkIndex++
    }
}

/**
 * Zeitstempel eines GPS-Punkts: wann er GEMESSEN wurde, nicht wann er ankam.
 *
 * Belegt an 9 Sessions zweier Galaxy Watch 4 Classic (SM-L715F, Fahrer A/Fahrer B, Wear 1.2.18-1.2.28; (Fall 2026-10-01-a)
 * Session A: 709 Punkte in 6 s): die Uhr haelt Fixes zurueck und liefert Minuten davon auf einmal. Mit
 * der Zustellzeit stauchte das die Zeitachse, die Laeufe hatten 0 s. Jan, 01.10.2026: „klingt nach
 * einem BUG, bitte beheben".
 *
 * Regel: Messzeit = jetzt − Alter der Messung — aber NUR, wenn sie nicht negativ ist und nach dem
 * letzten Punkt liegt. Sonst wie bisher die Zustellzeit, streng steigend. Damit bleiben zwei Faelle
 * genau wie vorher:
 *  - eine EINGEFRORENE Ortung (dasselbe alte Fix immer wieder, Alter waechst) ergaebe jedes Mal
 *    dieselbe Messzeit — die liegt nicht nach dem letzten Punkt, also Zustellzeit;
 *  - ueber eine PAUSE hinweg: `jetzt` ist aktive Zeit, das Alter Wanduhr-Zeit — ein vor der Pause
 *    gemessenes Fix faellt dadurch vor den letzten Punkt und bekommt die Zustellzeit.
 * Der Server verlangt steigende Zeitstempel je Session; das bleibt garantiert.
 */
object GpsZeit {
    fun stempel(jetztMs: Int, alterMs: Long, letzteMs: Int): Int {
        if (alterMs in 0..jetztMs.toLong()) {
            val gemessen = (jetztMs - alterMs).toInt()
            if (gemessen > letzteMs) return gemessen
        }
        return maxOf(jetztMs, letzteMs + 1)
    }
}

/**
 * Ist die gemeldete GPS-Genauigkeit eine MESSUNG oder ein Platzhalter?
 *
 * Meldet eine Uhr Fix fuer Fix exakt denselben Wert, misst sie nichts — sie fuellt das Feld.
 * Belegt an der OnePlus-Uhr OPWWE251 (zwei Nutzer, alle Sessions): 4619 von 4619 Fixes mit genau
 * 125,0 m, waehrend die Positionen einwandfrei sind (bis 17 km/h, der Server findet 8–15 Laeufe).
 * Unser 20-m-Gate hielt das fuer schlechtes GPS: vor dem Start stand ewig „GPS suchen…", waehrend
 * der Aufnahme Tempo 0 und keine Lauf-Erkennung (Nutzermeldung 28.09.2026). Jan: „wenn die
 * genauigkeit unveraendert bleibt sollte es nicht als messung sondern als datenfehler gelten und
 * dann trotzdem anzeigen".
 *
 * Dieselbe Regel wie am Server (`analysis/gps.py`, `detect_v2.py`: keine Streuung ueber die ganze
 * Aufnahme = kein Gate) — nur live: nach [KONSTANT_MIN] gleichen Werten in Folge gilt die Angabe
 * als Platzhalter, bis sie sich einmal bewegt; ab dann ist sie fuer diese Aufnahme eine Messung.
 * Ein Geraet, das ehrlich schwankt, bleibt also unveraendert gegated. Das Alter des Fixes
 * (eingefrorene Ortung) prueft der Aufrufer weiter selbst.
 */
class Genauigkeit {
    private var erster = Double.NaN
    private var anzahl = 0
    private var variiert = false

    fun reset() { erster = Double.NaN; anzahl = 0; variiert = false }

    fun sehen(accuracyM: Double) {
        if (accuracyM.isNaN()) return
        if (anzahl == 0) erster = accuracyM else if (accuracyM != erster) variiert = true
        anzahl++
    }

    /** true = seit [KONSTANT_MIN] Fixes unveraendert: kein Messwert. */
    val platzhalter: Boolean get() = !variiert && anzahl >= KONSTANT_MIN

    /** Das 20-m-Gate — greift nur, wenn die Angabe eine Messung ist. */
    fun zuUngenau(accuracyM: Double): Boolean = !platzhalter && accuracyM > MAX_M

    companion object {
        const val MAX_M = 20.0
        const val KONSTANT_MIN = 20
    }
}

/**
 * Summe aller erkannten Laeufe (Felder 22 „Alle Laeufe: Strecke" und 23 „Alle Laeufe: Zeit").
 * Wunsch 28.09.2026: Feld 4 zaehlt Steg-Gang, Zurueckschwimmen und Fehlstarts mit — hier nur, was
 * die Uhr als Lauf gewertet hat, der laufende Lauf live dazu.
 *
 * Die Falle ist die FORTSETZUNG (runIstFortsetzung): ein Lauf, der nach einem kurzen Einbruch
 * ohne echten Stopp weitergeht, erbt Start und Strecke des vorigen — dessen „Ende" wird
 * zurueckgenommen. Deshalb merkt sich die Klasse den Beitrag des zuletzt gewerteten Laufs und
 * nimmt ihn bei einer Fortsetzung wieder heraus, bevor der GANZE Lauf neu hineinkommt.
 * Sonst stuende der erste Teil doppelt drin.
 */
class LaufSumme {
    private var fertigDistM = 0.0
    private var fertigDurMs = 0L
    private var letzterDistM = 0.0   // Beitrag des zuletzt gewerteten Laufs
    private var letzterDurMs = 0L

    fun reset() { fertigDistM = 0.0; fertigDurMs = 0L; letzterDistM = 0.0; letzterDurMs = 0L }

    /** Lauf gewertet. [distM]/[durMs] sind die des GANZEN Laufs — bei einer Fortsetzung inkl. des
     *  vorigen Teils (Recorder setzt runStartMs/runStartDist dann auf dessen Start zurueck). */
    fun laufEnde(distM: Double, durMs: Long, fortsetzung: Boolean) {
        if (fortsetzung) { fertigDistM -= letzterDistM; fertigDurMs -= letzterDurMs }
        fertigDistM += distM; fertigDurMs += durMs
        letzterDistM = distM; letzterDurMs = durMs
    }

    /** Anzeige-Strecke. Waehrend eines Laufs ([live] = Strecke seit runStartDist) kommt der live
     *  dazu; bei einer Fortsetzung steckt der vorige Teil schon in [live]. */
    fun distM(live: Double?, fortsetzung: Boolean): Double {
        if (live == null) return fertigDistM
        val basis = if (fortsetzung) fertigDistM - letzterDistM else fertigDistM
        return (basis + live).coerceAtLeast(0.0)
    }

    fun durMs(live: Long?, fortsetzung: Boolean): Long {
        if (live == null) return fertigDurMs
        val basis = if (fortsetzung) fertigDurMs - letzterDurMs else fertigDurMs
        return (basis + live).coerceAtLeast(0L)
    }
}


/** Sammel-Upload: Liste in Pakete schneiden (rein, damit testbar — s. SammelTest). */
object Sammel {
    /** Chunks je Anfrage. Der Server nimmt bis 30; 20 sind gut drei Minuten Aufnahme. */
    const val GROESSE = 20

    fun <T> pakete(liste: List<T>, groesse: Int): List<List<T>> =
        if (groesse <= 0) listOf(liste) else liste.chunked(groesse)
}
