# Pumpfoil GT 1.0.9 — notes for the AppGallery reviewer

Thank you for the report on 1.0.8 (2026-12-01). Changes in 1.0.9:

1. Crown: the crown now has many more steps before it re-centres, so fast turning no longer runs into a stop; several steps in one turn move several pages (up to three). During a recording the crown also works while the touch lock is on (the lock is meant for water drops on the screen, not for the crown).
2. Start time: the start screen is drawn first; device information, saved recordings and the first data update are loaded right after it.
3. Fast swiping during a recording: the data screen is no longer rebuilt on every page change, and several quick swipes are combined into one screen update, so the display no longer flickers and the buttons respond right away.
4. STOP and PAUSE: holding for 2 seconds still works. A single tap now responds too: the button changes to "STOP?" (or "PAUSE?"), and a second tap within 4 seconds confirms. Without a second tap nothing happens, so a splash of water cannot end a recording.

Phone app and synchronisation:
- Recordings are sent to the phone through Wear Engine. The phone app is "Pumpfoil" for Android (package org.pumpfoil.app), version 1.1.49 or later.
- [JAN: where the reviewer gets the Android app — Google Play link and/or direct APK download]
- Test video (round and square watch): [JAN: link]
- Without the phone app the watch keeps every recording and shows "open app on phone"; recording itself works without the phone.

How to test:
- Tap START to record, swipe up/down (or turn the crown) to see the data pages. Hold PAUSE or STOP for 2 seconds, or tap twice; swiping right during a recording jumps to the STOP page.
- Swiping right on the start screen closes the app; swiping up (or turning the crown) opens the settings.
