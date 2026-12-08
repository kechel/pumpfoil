# Android-App in Google Play UND Huawei AppGallery

Stand 08.12.2026. Anlass: Die AppGallery-Prüfer der Uhren-App Pumpfoil GT fanden die Android-App nicht im
„mobile app store" ihres Prüfhandys (wohl AppGallery auf einem Huawei-Handy). Ohne die Android-App lässt sich die
Uhr nicht koppeln. Dazu kommen Huawei-Nutzer ohne Google Play.

## Grundsatz: ein Code, ein Bau, zwei Ausgaben

Es gibt **keine Build-Varianten und keinen eigenen Code-Zweig** für Huawei. Jan, 07.12.2026: „wie machen wir das so,
dass wir auch weiterhin schnell android erweitern können". Die App entscheidet **zur Laufzeit**, siehe
`android/app/src/main/java/org/pumpfoil/app/Dienste.kt`:

| Stelle | mit Google-Diensten | ohne Google-Dienste (neuere Huawei-Handys) |
|---|---|---|
| „Mit Google anmelden" (LoginScreen) | sichtbar | ausgeblendet (E-Mail und Browser-Anbieter bleiben) |
| Bewerten (RatingDialog) | Play-Overlay, wenn aus Play installiert | Store-Seite der Quelle (AppGallery) |
| Update-Hinweis (HomeScreen) | Play-Seite | AppGallery-Seite |
| Wear-OS-Kopplung (WatchSync) | wie bisher | tut nichts (Wear OS braucht Google-Dienste) |
| Huawei-Uhren (Wear Engine) | wie bisher | wie bisher, das ist der eigentliche Zweck |

Der Store richtet sich nach der Installationsquelle (`getInstallSourceInfo`): `com.android.vending` bedeutet Play,
`com.huawei.appmarket` bedeutet AppGallery. Bei einem direkt installierten APK zählt, ob Google-Dienste da sind.

**Regel für neue Abhängigkeiten von Google** (Play-Dienste, Firebase, Play-Bibliotheken): Vorher prüfen, dass sie
ohne Google-Dienste still ausfallen und keinen System-Dialog „Google Play-Dienste erforderlich" zeigen. Dann eine
Weiche in `Dienste.kt` ergänzen und hier in die Tabelle eintragen. Build-Varianten (Flavors) braucht es erst, wenn
Huawei-eigene Bibliotheken dazukommen (HMS Push, HUAWEI ID Login). Die gehören nicht in den Play-Bau.

## Je Release

1. Wie bisher: **AAB** für Google Play (Android Studio › Build › Generate Signed App Bundle).
2. Zusätzlich aus demselben Stand ein **APK** für die AppGallery: Android Studio › Build › Generate Signed App
   Bundle or APK › **APK** › Modul `app` › **Upload-Schlüssel** › `release`. Gleiche versionCode/versionName wie
   in Play.
   - Warum nicht das AAB? Google signiert Play-Auslieferungen mit seinem eigenen Schlüssel neu. Das AppGallery-APK
     trägt den Upload-Schlüssel. Beide Fingerabdrücke stehen schon beim HUAWEI-ID-Produkt „Pumpfoil" (App-ID
     119274989) und damit auch für Wear Engine.
   - Wegen der unterschiedlichen Signaturen kann ein Nutzer nicht ohne Neuinstallation zwischen Play- und
     AppGallery-Fassung wechseln.
3. Vor dem Einreichen im Emulator **ohne Google-Dienste** prüfen (AOSP-Abbild, nicht „Google APIs"): kein
   Google-Knopf, Bewerten bzw. Update öffnen die AppGallery-Webseite, kein Fehlerdialog.
4. Die AppGallery-Einreichung darf eine Fassung hinter Play herlaufen.
5. Changelog/Release-Tabelle: eigene Zeile **„Android phone (AppGallery)"** (`appmeta.py`: `_APP_META["android-appgallery"]`,
   `GRUPPEN`, `PRUEFER`), getrennt von „Android phone + Wear OS" (Jan, 08.12.2026). Eingereicht → Eintrag von NAECHSTES
   nach IN_REVIEW; freigegeben → `latest` und `store_url` setzen, IN_REVIEW-Eintrag raus; abgelehnt → ABGELEHNT.

## Erste Einreichung in AppGallery Connect (Jan)

1. AppGallery Connect › My apps › **Pumpfoil** (Android, `org.pumpfoil.app`, App-ID 119274989). Die App existiert
   seit 09.10.2026 für HUAWEI ID / Wear Engine. Es braucht keine neue App, nur die erste Veröffentlichung.
2. Distribute › App information: Name, Kurz- und Langbeschreibung (Vorlage: `brand/stores/huawei/listing-*.md`,
   für das Handy: `brand/stores/huawei-android/listing-en.md`), Kategorie Sport, Icon `brand/app-icons/android-512.png`, Screenshots wie in Play: `screenshots/mobile/android-store-en/01–08.png`, Datenschutz-URL
   https://pumpfoil.org/datenschutz, Altersfreigabe, Länder.
3. Version information › Software version: das signierte APK hochladen.
4. Prüfhinweis (Remarks): Anmeldung mit Test-Konto (Store-Testkonten wie bei Play), Hinweis auf die Uhren-Kopplung
   (HUAWEI WATCH GT/Fit/D über die Huawei-Brücke).
5. Einreichen. Danach in den Prüfer-Hinweisen der GT (`brand/stores/huawei-gt/`) auf die AppGallery-Seite der
   Android-App verweisen.
