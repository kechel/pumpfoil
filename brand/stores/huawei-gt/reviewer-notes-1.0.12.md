# Pumpfoil GT 1.0.12 — notes for the AppGallery reviewer

Thank you for the report on 1.0.11 (2026-12-23). We found the causes and rebuilt the affected parts.

1. Connection between phone and watch: this was our mistake. The watch app only accepted the phone app signed for Google Play.
   The phone app from AppGallery (and our direct APK) is signed with a different key, so the watch refused it every time.
   1.0.12 accepts both. The phone app also expected a wrong key from the watch app; this is fixed in phone app 1.1.57.
2. Crown: all pages are now standard swiper components that hold the crown focus themselves. The system moves the content
   while the crown is being turned, in the system direction. We no longer interpret the crown in our own code.
3. Slow response: during a recording the pages became slower the longer it ran. The data pages were rebuilt and stay equally
   fast.
4. Buttons: a swipe that started on the STOP button could end a recording. STOP and Pause now need a tap plus a confirming
   tap, or a long press.

How to connect:
- Phone app: "Pumpfoil" for Android in AppGallery (package org.pumpfoil.app), version 1.1.57 or later.
- HUAWEI Health must be installed and paired with the watch. On phones from other brands HMS Core is needed as well.
- Sign in with the test account (please enter the complete e-mail address). If the connection to our server in Germany is
  interrupted, the app says so and shows a short code. Please send us that code or a screenshot.
- Open the watch page in the phone app, tap "Connect HUAWEI watch" and allow access. The card shows every step: HUAWEI Health,
  permission, watch found, watch app installed, last message from the watch.
- Open Pumpfoil on the watch and keep it open. Recordings are sent to the phone automatically.
- The app is not offered in mainland China.

How to test on the watch:
- Turn the crown or swipe up on the start screen: settings. Swipe right: back to the start screen; once more closes the app.
- Tap START to record. Turn the crown or swipe up/down for the data pages. Swipe right jumps to the STOP page.
- Without the phone app the watch keeps every recording and shows "open app on phone".

## Submitted text (29 December 2026)

The "Remarks" field takes 300 characters at most, so this short version was submitted:

> Fixed: watch now pairs with the AppGallery phone app (Pumpfoil 1.1.57+ required, not offered in mainland China). Crown uses system direction, pages are faster. Connect: pair HUAWEI Health, sign in with test account, open watch page, tap Connect HUAWEI watch, keep watch app open.
