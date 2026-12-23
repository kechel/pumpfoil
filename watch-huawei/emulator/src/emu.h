// Gemeinsamer Zustand des Emulators (src/main.cpp, module.cpp, plattform.cpp).
#pragma once
#include <cstdint>
#include <functional>
#include <string>

namespace emu {
extern uint32_t jetzt;       // virtuelle Zeit in ms seit Start (die Engine sieht nur diese Uhr)
extern double wandStart;     // Unix-ms zum Zeitpunkt 0
extern bool schnappschuss;   // .bc statt .js laden (wie auf der Uhr)
extern bool beendet;         // app.terminate
extern std::string daten;    // Ordner fuer internal://app
extern std::string sprache, region;
extern int breite, hoehe;
extern bool rund, laut;      // laut = auch Meldungen der Engine
extern std::string modell;

// Einspeisung
extern bool accelDa, gpsAn, accelAn, pulsAn;
extern std::string cert, handyCert;   // Signatur: von der Uhr erwartet / der Handy-App ("" = jede)
extern int handyCode;        // 207 | 206 | 0 = nie eine Antwort
extern int handyMs;          // Dauer einer Uebertragung

void sagen(const char *art, const std::string &text);   // Protokollzeile mit virtueller Zeit
void nach(uint32_t ms, std::function<void()> fn);       // C++-Zeitgeber der Attrappen
void gps(double lat, double lon, double acc);
void accel(double x, double y, double z);
void puls(int bpm);
void vomHandy(const std::string &text);
void zeitgeberLauf();        // faellige Zeitgeber (JS und Attrappen) ausfuehren
bool schlangeLauf();         // Nachrichtenschlange der App abarbeiten
}
