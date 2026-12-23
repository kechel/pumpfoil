/*
 * Kennungen fuer die Verbindung Uhr <-> Handy (Wear Engine). EINZIGE Stelle im JS-Code; die
 * zweite ist `supportLists` in entry/src/main/config.json beider Projekte (gleiche Werte).
 *
 * PHONE_FP = SHA-256 des Signierschluessels der Android-App, ohne Doppelpunkte. Es gibt ZWEI: Google Play signiert mit
 * Googles Schluessel, das APK fuer AppGallery und den Direkt-Download traegt unseren Upload-Schluessel. Bis 1.0.11 stand
 * hier nur der von Play: wer die App aus der AppGallery hatte (jeder Pruefer), bekam bei jeder Uebertragung 206
 * (Wear-Engine-FAQ: „fingerprint does not match"). Gefunden 23.12.2026. Die Uhr probiert beide (kern.Gegenstelle).
 * supportLists in config.json gilt nur fuer Uhren vor HarmonyOS 2.0 (Huawei „App-to-App Message Communications").
 */
var PHONE_PKG = "org.pumpfoil.app";
var PHONE_FP = "50A78D3EE9627F96B63A13C7E8750250778E996F0CD3E48A586F38CD7A450FBB";
var PHONE_FP_APPGALLERY = "B1D61D8B191945D1776BFC15374145E7C529A86ECFF8FDA03236E5F470C98C1D";
/**
 * iOS-App (watch-apple, Bundle org.pumpfoil.coolwatch). iOS-Apps haben laut Huawei keinen
 * Fingerabdruck — „you can enter any text"; wir nehmen den Bundle-Namen.
 */
var IOS_PKG = "org.pumpfoil.coolwatch";
var IOS_FP = "org.pumpfoil.coolwatch";
/** Reihenfolge = Erstversuch; die Uhr merkt sich, welche zuletzt angenommen hat (kern.Gegenstelle). */
var GEGENSTELLEN = [[PHONE_PKG, PHONE_FP], [PHONE_PKG, PHONE_FP_APPGALLERY], [IOS_PKG, IOS_FP]];
var APP_VERSION = "1.0.12";

export default { GEGENSTELLEN: GEGENSTELLEN, APP_VERSION: APP_VERSION };
