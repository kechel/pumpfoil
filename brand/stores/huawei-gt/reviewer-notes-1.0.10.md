# Pumpfoil GT 1.0.10 — notes for the AppGallery reviewer

Thank you for the report on 1.0.9 (2026-12-07). Changes in 1.0.10:

1. Crown direction: turning the crown now moves through the pages in the same direction as the system lists. The crown also responds faster: the hidden crown control is no longer rebuilt on every step.
2. Swiping (start screen to settings, and during a recording): the first swipe is drawn immediately instead of after a short delay; only very fast series of swipes are combined.
3. Opening the settings: texts are loaded once per app start instead of every time the settings open.
4. Start time: before the first screen only the START label is loaded; the other texts and the crown control (now 21 instead of 61 hidden rows) follow right after the start screen is drawn. The app makes no network or phone connection before the first screen; the phone link starts one second later.

Phone app and synchronisation:
- Recordings are sent to the phone through Wear Engine. The phone app is "Pumpfoil" for Android (package org.pumpfoil.app), version 1.1.49 or later.
- The phone app is submitted to AppGallery (1.1.53, in review). Direct download of the same signed APK: https://pumpfoil.org/media/dl/pumpfoil-android-1.1.53.apk
- Test video of the synchronisation, round and square watch: [JAN: link]
- Without the phone app the watch keeps every recording and shows "open app on phone"; recording itself works without the phone.

How to test:
- Tap START to record, swipe up/down (or turn the crown) to see the data pages. Hold PAUSE or STOP for 2 seconds, or tap twice; swiping right during a recording jumps to the STOP page.
- Swiping right on the start screen closes the app; swiping up (or turning the crown) opens the settings.
