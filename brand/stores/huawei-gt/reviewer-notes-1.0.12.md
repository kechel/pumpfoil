# Pumpfoil GT 1.0.12 — notes for the AppGallery reviewer

Thank you for the report on 1.0.11 (2026-12-23). Changes in 1.0.12:

1. Crown: the pages now move the other way when the crown is turned (start screen, data pages and settings). We also fixed a bug: the first crown step after opening a page was counted in the wrong direction.

Phone app and synchronisation:
- "Connection closed" during login means that the encrypted connection to our server (pumpfoil.org, hosted in Germany) was interrupted before the login reached us. The login itself works: the test account signed in successfully in the phone app on 2026-12-22 at 19:24 (Beijing time). The app is not offered in mainland China; please test with a network connection outside mainland China.
- Please enter the complete e-mail address of the test account as user name.
- After login: open the watch page in the phone app, tap "Connect HUAWEI watch" and allow access in HUAWEI Health. Recordings are then sent through Wear Engine.
- Test video of the synchronisation, round and square watch: [JAN: link]
- Phone app: "Pumpfoil" for Android in AppGallery (package org.pumpfoil.app, version 1.1.53). Direct download of the same signed APK: https://pumpfoil.org/media/dl/pumpfoil-android-1.1.53.apk
- Without the phone app the watch keeps every recording and shows "open app on phone"; recording itself works without the phone.

How to test:
- Tap START to record, swipe up/down (or turn the crown) to see the data pages. Hold PAUSE or STOP for 2 seconds, or tap twice; swiping right during a recording jumps to the STOP page.
- Swiping right on the start screen closes the app; swiping up (or turning the crown) opens the settings.
