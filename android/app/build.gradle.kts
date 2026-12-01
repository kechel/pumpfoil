import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.serialization")
}

// API-Basis-URL. Committet ist IMMER Produktion (auch für Debug-Builds) -> `git pull` +
// bauen ergibt nie versehentlich eine Dev-URL. Wer lokal gegen einen eigenen Server testet
// (z. B. Emulator -> 10.0.2.2), setzt `apiBase=http://10.0.2.2:8090` in local.properties
// (gitignored, kann nicht committet/gepullt werden). Greift NUR im Debug-Build.
val PROD_API = "https://pumpfoil.org"
val localApiBase: String = Properties().apply {
    val f = rootProject.file("local.properties")
    if (f.exists()) f.inputStream().use { load(it) }
}.getProperty("apiBase") ?: PROD_API

android {
    namespace = "org.pumpfoil.app"
    compileSdk = 36

    defaultConfig {
        applicationId = "org.pumpfoil.app"
        minSdk = 26
        // Ab 31.08.2026 nimmt Google Play nur noch Updates an, die hoechstens ein Jahr hinter
        // der neuesten Android-Version liegen — API 36 (Android 16). Geprueft, was daran haengt:
        // Edge-to-Edge wird ab 36 erzwungen (wir rufen enableEdgeToEdge() ohnehin schon),
        // Ausrichtungs-Sperren werden auf grossen Displays ignoriert (wir sperren keine),
        // Predictive Back ist Standard (Compose-BackHandler traegt das mit), und die
        // 16-KB-Seitengroesse betrifft nur Apps mit nativen Bibliotheken (wir haben keine).
        targetSdk = 36
        // Versionsschema (siehe wear/build.gradle.kts): PHONE = versionName 1.1.x + kleiner
        // versionCode; WEAR = 1.2.x + 1xxx. Das „x" ist bei beiden gleich (gemeinsam hochzählen).
        // 1.1.22/36: Paritaets-Rueckstand zur PWA abgearbeitet (docs/PARITY-AUDIT.md,
        // 9 Punkte). Der Sprung ueber die noch nicht freigegebene 1.1.21 ist Absicht — Play
        // hat sie schon, ein zweites Einreichen derselben Nummer geht nicht.
        // Nebeneffekt: das „x" stimmt damit wieder mit WEAR (1.2.22) zusammen.
        // HUAWEI-Uhren (Wear Engine, 07.10.2026). Platzhalter, bis die Kennungen aus AppGallery
        // Connect da sind (watch-huawei/README.md): App-ID der Android-App beim Wear-Engine-Antrag,
        // Bundle-Name und Signatur-Fingerabdruck der Uhren-App. Ohne gueltige Werte bleibt die
        // Bruecke aus und meldet das sichtbar (HuaweiBruecke.bereit).
        // App-ID aus dem HUAWEI-ID-Produkt „Pumpfoil" (09.10.2026; Paket org.pumpfoil.app, Fingerabdruecke:
        // Play-Signatur, Upload, Debug Mac, Debug VM). HMS erwartet das Praefix „appid=". Das zugehoerige
        // GEHEIMNIS braucht die App nicht und gehoert NICHT ins Repo.
        manifestPlaceholders["huaweiAppId"] = "appid=119274989"
        // Uhren-App GT/Fit/D (Lite) seit 13.11.2026 org.pumpfoil.gt: AppGallery verlangt einen eigenen Paketnamen, weil
        // org.pumpfoil.huawei die Watch-5-App (HarmonyOS NEXT, Direkt-Upload ohne Bruecke) belegt.
        buildConfigField("String", "HUAWEI_WATCH_PKG", "\"org.pumpfoil.gt\"")
        // Mehrere durch Komma: die ArkTS-Linie (Watch 5, watch-huawei/arkts) kann anders signiert
        // sein als Lite/JS-FA — dann beide eintragen, die Bruecke meldet sich fuer jeden an.
        // Lite-Uhren-App (GT/Fit/D), 13.11.2026 — KANDIDATEN, durch Komma, wahrscheinlichster zuerst (Jan: „moeglichst
        // mehrere probieren"; HuaweiBruecke.reihenfolge probiert sie nacheinander und merkt sich, was ging/abgelehnt wurde):
        //  1. Huawei-Anleitung fuer Uhren-Apps: <Paket>_<Base64 ROHER oeffentlicher Schluessel> (EC-Punkt 0x04…, 152 Zeichen)
        //  2. SHA-256 hex des Zertifikats (Form wie Handy-Fingerabdruck auf der Uhr)
        //  3. <Paket>_<Base64 DER-Schluessel> (Ausgabe von openssl x509 -pubkey)
        //  4. roher Schluessel ohne Paket
        // Alles aus pumpfoil-release.cer (P-384) — oeffentlich, kein Geheimnis.
        buildConfigField("String", "HUAWEI_WATCH_FP", "\"org.pumpfoil.gt_BFonZBpw0jsN/xxNsthh5fn6VgSGuUviJZza7BlL8AtSNkFr7agh1psBZRSvecyl4jPLPcld1VV4e4rzfGSTt0guTdUwq7wdpaRzAcHM+AwNJIBwjJv8A3nOpDh8dcbwkQ==,DF21A3C09F7954579305F85C64F80CAD86F79853EE3A887C1DEC95D218DF3A37,org.pumpfoil.gt_MHYwEAYHKoZIzj0CAQYFK4EEACIDYgAEWidkGnDSOw3/HE2y2GHl+fpWBIa5S+IlnNrsGUvwC1I2QWvtqCHWmwFlFK95zKXiM8s9yV3VVXh7ivN8ZJO3SC5N1TCrvB2lpHMBwcz4DA0kgHCMm/wDec6kOHx1xvCR,BFonZBpw0jsN/xxNsthh5fn6VgSGuUviJZza7BlL8AtSNkFr7agh1psBZRSvecyl4jPLPcld1VV4e4rzfGSTt0guTdUwq7wdpaRzAcHM+AwNJIBwjJv8A3nOpDh8dcbwkQ==\"")
        versionCode = 65
        versionName = "1.1.50"
    }
    buildFeatures { compose = true; buildConfig = true }
    composeOptions { kotlinCompilerExtensionVersion = "1.5.14" }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            buildConfigField("String", "API_BASE", "\"$PROD_API\"")   // Release: IMMER Produktion
        }
        debug {
            buildConfigField("String", "API_BASE", "\"$localApiBase\"")  // Default Prod; lokal per local.properties überschreibbar
        }
    }
}

dependencies {
    // HUAWEI Wear Engine: Dateien von Huawei-Uhren empfangen. Ohne native Bibliotheken (geprueft
    // 07.10.2026 — wichtig fuer Plays 16-KB-Seiten-Regel), zieht nur com.huawei.hmf:tasks nach.
    implementation("com.huawei.hms:wearengine:5.0.3.304")
    implementation(platform("androidx.compose:compose-bom:2024.06.00"))
    implementation("androidx.compose.runtime:runtime")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material")            // nur für pullRefresh (M3 1.2 hat's noch nicht)
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.activity:activity-compose:1.9.0")
    // Nur damit Lint die Version SIEHT. Aufgeloest wurde ohnehin schon 1.5.7, aber im
    // Abhaengigkeitsgraphen steht ueber eine Transitive noch `fragment:1.0.0` — und
    // `InvalidFragmentVersionForActivityResult` (Lint, seit AGP 8.9 scharf beim Release-Bau)
    // liest die Version VOR der Aufloesung und bricht den Release ab: "you must upgrade your
    // Fragment version to 1.3.0". Ein Fehlalarm, aber er blockiert `bundleRelease`. Explizit
    // deklariert ist er weg — ohne die Pruefung abzuschalten und ohne Verhaltensaenderung.
    implementation("androidx.fragment:fragment:1.5.7")
    implementation("androidx.core:core-splashscreen:1.0.1")
    implementation("androidx.navigation:navigation-compose:2.7.7")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.8.1")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.6.3")
    implementation("com.google.android.gms:play-services-wearable:18.1.0")
    implementation("androidx.wear:wear-remote-interactions:1.0.0")   // Play Store auf der Uhr öffnen
    implementation("com.google.android.play:review:2.0.2")           // In-App-Review-Overlay (bleibt in der App)
    implementation("org.osmdroid:osmdroid-android:6.1.18")   // FLOSS-Karte (OSM) für Spots
    implementation("io.coil-kt:coil-compose:2.6.0")          // Async-Bildladen (Fotos)
    implementation("com.google.zxing:core:3.5.3")            // QR-Codes der Team-Einladungslinks (Apache-2.0, offline erzeugt)
    implementation("androidx.credentials:credentials:1.3.0")                 // „Mit Google anmelden"
    implementation("androidx.credentials:credentials-play-services-auth:1.3.0")
    implementation("com.google.android.libraries.identity.googleid:googleid:1.1.1")
    testImplementation("junit:junit:4.13.2")
    // Echte org.json-Klassen fuer Unit-Tests (im Android-Stub sind sie nur Huellen ohne Inhalt).
    testImplementation("org.json:json:20240303")
}
