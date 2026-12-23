// Emulator der Huawei-Lite-Uhren: offene ACE-Lite-Engine + ui_lite, bedient ueber ein Skript (README.md).
#include <sys/stat.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <iostream>
#include <sstream>
#include <vector>
#include "async_task_manager.h"
#include "common/graphic_startup.h"
#include "common/input_device_manager.h"
#include "common/screen.h"
#include "common/task_manager.h"
#include "component_utils.h"
#include "dock/focus_manager.h"
#include "dock/pointer_input_device.h"
#include "dock/rotate_input_device.h"
#include "dock/vibrator_manager.h"
#include "emu.h"
#include "engines/gfx/soft_engine.h"
#include "font/ui_font.h"
#include "font/ui_font_vector.h"
#include "js_ability.h"
#include "js_async_work.h"
#include "js_ability_impl.h"
#include "js_app_context.h"
#include "js_debugger_config.h"
#include "js_page_state_machine.h"
#include "js_router.h"
#include "message_queue_utils.h"
#include "product_adapter.h"

using namespace OHOS;
using namespace OHOS::ACELite;
Module *pfModule(uint16_t &n);

// --- Bildschirm
class Schirm : public SoftEngine {
public:
    std::vector<uint32_t> px, alt;
    BufferInfo info{};
    void start()
    {
        px.assign(emu::breite * emu::hoehe, 0xff000000);
        info.rect = {0, 0, int16_t(emu::breite - 1), int16_t(emu::hoehe - 1)};
        info.mode = ARGB8888; info.color = 0; info.virAddr = info.phyAddr = reinterpret_cast<uint8_t *>(px.data());
        info.stride = emu::breite * 4; info.width = emu::breite; info.height = emu::hoehe;
        screenWidth_ = emu::breite; screenHeight_ = emu::hoehe; screenShape_ = emu::rund ? CIRCLE : RECTANGLE;
        BaseGfxEngine::InitGfxEngine(this);
    }
    BufferInfo *GetFBBufferInfo() override { return &info; }
    uint16_t GetScreenWidth() override { return emu::breite; }
    uint16_t GetScreenHeight() override { return emu::hoehe; }
};
static Schirm schirm;

static uint32_t crcTab[256];
static uint32_t crc(uint32_t c, const uint8_t *p, size_t n) { while (n--) c = crcTab[(c ^ *p++) & 255] ^ (c >> 8); return c; }
static bool png(const std::string &datei)
{
    if (!crcTab[1]) for (uint32_t i = 0; i < 256; i++) { uint32_t c = i; for (int k = 0; k < 8; k++) c = c & 1 ? 0xedb88320u ^ (c >> 1) : c >> 1; crcTab[i] = c; }
    int w = emu::breite, h = emu::hoehe;
    std::vector<uint8_t> roh;
    double rx = (w - 1) / 2.0, ry = (h - 1) / 2.0;
    for (int y = 0; y < h; y++) {
        roh.push_back(0);
        for (int x = 0; x < w; x++) {
            uint32_t p = schirm.px[y * w + x];
            // rund: was ausserhalb des Glases liegt, grau
            if (emu::rund && hypot((x - rx) / rx, (y - ry) / ry) > 1.0) p = 0x505050;
            roh.push_back(p >> 16); roh.push_back(p >> 8); roh.push_back(p);
        }
    }
    std::vector<uint8_t> z = {0x78, 1};
    uint32_t a = 1, b = 0;
    for (uint8_t v : roh) { a = (a + v) % 65521; b = (b + a) % 65521; }
    for (size_t i = 0; i < roh.size(); i += 65535) {
        size_t n = std::min<size_t>(65535, roh.size() - i);
        z.push_back(i + n == roh.size()); z.push_back(n); z.push_back(n >> 8); z.push_back(~n); z.push_back(~n >> 8);
        z.insert(z.end(), roh.begin() + i, roh.begin() + i + n);
    }
    uint32_t ad = b << 16 | a;
    for (int s = 24; s >= 0; s -= 8) z.push_back(ad >> s);
    FILE *f = fopen(datei.c_str(), "wb");
    if (!f) return false;
    auto stueck = [&](const char *art, const std::vector<uint8_t> &d) {
        auto z32 = [&](uint32_t v) { uint8_t q[4] = {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)}; fwrite(q, 1, 4, f); };
        z32(d.size()); fwrite(art, 1, 4, f); fwrite(d.data(), 1, d.size(), f);
        z32(~crc(crc(~0u, reinterpret_cast<const uint8_t *>(art), 4), d.data(), d.size()));
    };
    fwrite("\x89PNG\r\n\x1a\n", 1, 8, f);
    std::vector<uint8_t> k = {uint8_t(w >> 24), uint8_t(w >> 16), uint8_t(w >> 8), uint8_t(w), uint8_t(h >> 24), uint8_t(h >> 16), uint8_t(h >> 8), uint8_t(h), 8, 2, 0, 0, 0};
    stueck("IHDR", k); stueck("IDAT", z); stueck("IEND", {});
    fclose(f);
    return true;
}

// --- Finger und Krone
class Finger : public PointerInputDevice {
public:
    Point p{0, 0}; bool unten = false;
    bool Read(DeviceData &d) override { d.point = p; d.state = unten ? STATE_PRESS : STATE_RELEASE; return false; }
};
class Krone : public RotateInputDevice {
public:
    std::deque<int> lauf;   // je Abfrage (alle 10 ms bzw. je Bild) ein Wert; danach 0 = steht
    bool Read(DeviceData &d) override { d = DeviceData{}; d.rotate = 0; if (!lauf.empty()) { d.rotate = lauf.front(); lauf.pop_front(); } return false; }
};
static Finger finger;
static Krone krone;

// --- Beobachtung: wann aendert sich das Bild, und wohin laeuft der Inhalt
static bool beobachten = false;
static uint32_t abZeit = 0;
static int summe = 0;
static int verschiebung()
{
    int w = emu::breite, h = emu::hoehe, best = 0; double bw = 1e18;
    for (int d = -h / 2; d <= h / 2; d++) {
        double s = 0; long n = 0;
        for (int y = std::max(0, d); y < std::min(h, h + d); y += 2)
            for (int x = 4; x < w; x += 4) {
                uint32_t a = schirm.px[y * w + x], b = schirm.alt[(y - d) * w + x];
                s += std::abs(int(a & 255) - int(b & 255)) + std::abs(int(a >> 8 & 255) - int(b >> 8 & 255)); n++;
            }
        s = s / n + std::abs(d) * 1e-4;
        if (s < bw) { bw = s; best = d; }
    }
    return best;
}
static void bildPruefen()
{
    if (!beobachten || schirm.px == schirm.alt) return;
    int d = verschiebung();
    summe += d;
    char t[160];
    snprintf(t, sizeof t, "+%u ms: Inhalt %s (Summe %+d px)", emu::jetzt - abZeit,
        d ? (std::to_string(std::abs(d)) + (d > 0 ? " px nach unten" : " px nach oben")).c_str() : "neu gezeichnet", summe);
    emu::sagen("BILD", t);
    schirm.alt = schirm.px;
}

// --- Ablauf
static JSAbility *app;
static int bildMs = 16;
static double heap() { jerry_heap_stats_t s{}; jerry_get_memory_stats(&s); return s.allocated_bytes; }

struct Fahrt { bool an = false; double lat, lon, kurs, kmh; uint32_t bis, naechster; } fahrt;
struct Rad { bool an = false; double hz, amp; uint32_t naechster; } pumpen;
static uint32_t pulsNaechster = 0; static int pulsWert = 0;

static void ms1()
{
    emu::jetzt++;
    emu::zeitgeberLauf();
    if (fahrt.an && emu::jetzt >= fahrt.naechster) {
        fahrt.naechster += 1000;
        double m = fahrt.kmh / 3.6;
        fahrt.lat += m * cos(fahrt.kurs * M_PI / 180) / 111320; fahrt.lon += m * sin(fahrt.kurs * M_PI / 180) / (111320 * cos(fahrt.lat * M_PI / 180));
        emu::gps(fahrt.lat, fahrt.lon, 5);
        if (emu::jetzt >= fahrt.bis) fahrt.an = false;
    }
    if (pumpen.an && emu::jetzt >= pumpen.naechster) {
        pumpen.naechster += 20;
        emu::accel(0.4, 0.3, 9.81 + pumpen.amp * sin(2 * M_PI * pumpen.hz * emu::jetzt / 1000));
    }
    if (pulsWert && emu::jetzt >= pulsNaechster) { pulsNaechster = emu::jetzt + 1000; emu::puls(pulsWert); }
    emu::schlangeLauf();
    if (!emu::beendet && emu::jetzt % bildMs == 0) { app->HandleRenderTick(); emu::schlangeLauf(); bildPruefen(); }
}
static void warte(int ms) { for (int i = 0; i < ms && !emu::beendet; i++) ms1(); }

static StateMachine *seite()
{
    auto *i = static_cast<JSAbilityImpl *>(app->jsAbilityImpl_);
    return i && i->router_ ? i->router_->currentSm_ : nullptr;
}
static std::string js(const std::string &ausdruck)
{
    if (!seite()) return "(keine Seite)";
    jerry_value_t g = jerry_get_global_object();
    jerry_value_t k = jerry_create_string(reinterpret_cast<const jerry_char_t *>("vm"));
    jerry_release_value(jerry_set_property(g, k, seite()->viewModel_));
    std::string q = "(function(){var v=(" + ausdruck + ");return typeof v==='object'?JSON.stringify(v):''+v;})()";
    jerry_value_t r = jerry_eval(reinterpret_cast<const jerry_char_t *>(q.c_str()), q.size(), JERRY_PARSE_NO_OPTS);
    std::string aus;
    bool f = jerry_value_is_error(r);
    if (f) r = jerry_get_value_from_error(r, true);
    jerry_value_t s = jerry_value_to_string(r);
    jerry_size_t n = jerry_get_utf8_string_size(s);
    aus.resize(n);
    jerry_string_to_utf8_char_buffer(s, reinterpret_cast<jerry_char_t *>(&aus[0]), n);
    jerry_release_value(s); jerry_release_value(r);
    jerry_release_value(jerry_delete_property(g, k) ? UNDEFINED : UNDEFINED);
    jerry_release_value(k); jerry_release_value(g);
    return (f ? "FEHLER " : "") + aus;
}
static void heapSagen(const char *wo)
{
    jerry_heap_stats_t s{};
    jerry_get_memory_stats(&s);
    char t[160];
    snprintf(t, sizeof t, "%s: jetzt %zu, Spitze %zu von %zu Byte JS-Heap", wo, s.allocated_bytes, s.peak_allocated_bytes, s.size);
    emu::sagen("HEAP", t);
}

static int fehler = 0;
static void befehl(const std::string &zeile)
{
    std::istringstream z(zeile);
    std::string b;
    if (!(z >> b) || b[0] == '#') return;
    emu::sagen("----", zeile);
    auto rest = [&]() { std::string r; std::getline(z, r); size_t p = r.find_first_not_of(' '); return p == std::string::npos ? "" : r.substr(p); };
    if (b == "warte") { int m = 0; z >> m; warte(m); }
    else if (b == "tipp") { int x, y; z >> x >> y; finger.p = {int16_t(x), int16_t(y)}; finger.unten = true; warte(60); finger.unten = false; warte(60); }
    else if (b == "halte") { int x, y, m; z >> x >> y >> m; finger.p = {int16_t(x), int16_t(y)}; finger.unten = true; warte(m); finger.unten = false; warte(60); }
    else if (b == "zieh" || b == "wisch") {
        int x1, y1, x2, y2, m = 150;
        if (b == "zieh") z >> x1 >> y1 >> x2 >> y2 >> m;
        else {
            std::string r; z >> r; int w = emu::breite, h = emu::hoehe; z >> m;
            x1 = x2 = w / 2; y1 = y2 = h / 2;
            if (r == "hoch") { y1 = h * 7 / 10; y2 = h * 3 / 10; } else if (r == "runter") { y1 = h * 3 / 10; y2 = h * 7 / 10; }
            else if (r == "rechts") { x1 = w * 2 / 10; x2 = w * 8 / 10; } else if (r == "links") { x1 = w * 8 / 10; x2 = w * 2 / 10; }
            else { emu::sagen("FEHLER", "wisch hoch|runter|links|rechts [ms]"); fehler++; }
            if (m <= 0) m = 150;
        }
        finger.p = {int16_t(x1), int16_t(y1)}; finger.unten = true; warte(20);
        for (int i = 1; i <= m; i++) { finger.p = {int16_t(x1 + (x2 - x1) * i / m), int16_t(y1 + (y2 - y1) * i / m)}; ms1(); }
        finger.unten = false; warte(20);
    }
    else if (b == "krone") {
        // krone <rasten> [einheiten je Raste] [Abfragen je Raste] [Pause ms zwischen Rasten]
        int n = 1, e = 20, a = 3, p = 0; z >> n; z >> e; if (!z) e = 20; z >> a; if (!z) a = 3; z >> p; if (!z) p = 0;
        for (int i = 0; i < std::abs(n); i++) {
            int offen = n > 0 ? e : -e;
            for (int k = a; k > 0; k--) { int t = offen / k; krone.lauf.push_back(t); offen -= t; }
            if (p) { warte(p); }
        }
    }
    else if (b == "beobachte") { std::string r = rest(); beobachten = r != "aus"; if (beobachten) { schirm.alt = schirm.px; abZeit = emu::jetzt; summe = 0; } }
    else if (b == "bild") { std::string d = rest(); if (!png(d)) { emu::sagen("FEHLER", "kann " + d + " nicht schreiben"); fehler++; } }
    else if (b == "js") emu::sagen("JS", js(rest()));
    else if (b == "pruefe") {   // pruefe <ausdruck> == <text>
        std::string r = rest(); size_t p = r.rfind(" == ");
        std::string ist = js(r.substr(0, p)), soll = r.substr(p + 4);
        bool ok = ist == soll; if (!ok) fehler++;
        emu::sagen(ok ? "OK" : "FEHLER", r.substr(0, p) + " = " + ist + (ok ? "" : ", erwartet " + soll));
    }
    else if (b == "gps") { double a, o, c = 5; z >> a >> o; z >> c; emu::gps(a, o, z ? c : 5); }
    else if (b == "fahrt") { double s; fahrt.an = true; z >> fahrt.lat >> fahrt.lon >> fahrt.kurs >> fahrt.kmh >> s; fahrt.naechster = emu::jetzt + 1; fahrt.bis = emu::jetzt + uint32_t(s * 1000); }
    else if (b == "pumpen") { std::string r; z >> r; pumpen.an = r != "aus"; pumpen.hz = atof(r.c_str()); pumpen.amp = 4; z >> pumpen.amp; pumpen.naechster = emu::jetzt + 1; }
    else if (b == "puls") { z >> pulsWert; pulsNaechster = emu::jetzt + 1; }
    else if (b == "handy" && zeile.find("signatur") != std::string::npos) { std::string r; z >> r >> emu::handyCert; }
    else if (b == "handy") { std::string r; z >> r; emu::handyCode = r == "stumm" ? 0 : atoi(r.c_str()); int m; if (z >> m) emu::handyMs = m; }
    else if (b == "vonhandy") emu::vomHandy(rest());
    else if (b == "verdeckt") { app->Hide(); }
    else if (b == "sichtbar") { app->Show(); }
    else if (b == "fokus") { UIView *v = FocusManager::GetInstance()->GetFocusedView(); emu::sagen("FOKUS", v ? "Ansicht Typ " + std::to_string(int(v->GetViewType())) + ", " + std::to_string(v->GetWidth()) + "x" + std::to_string(v->GetHeight()) : "keiner"); }
    else if (b == "heap") heapSagen("Stand");
    else { emu::sagen("FEHLER", "unbekannter Befehl " + b); fehler++; }
}

int main(int argc, char **argv)
{
    std::string buendel, skript, schrift; int heapKb = 256;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        auto w = [&]() -> std::string { return i + 1 < argc ? argv[++i] : ""; };
        if (a == "--schirm") { std::string s = w(); sscanf(s.c_str(), "%dx%d", &emu::breite, &emu::hoehe); }
        else if (a == "--rund") emu::rund = true; else if (a == "--eckig") emu::rund = false;
        else if (a == "--daten") emu::daten = w();
        else if (a == "--sprache") { std::string s = w(); emu::sprache = s.substr(0, 2); emu::region = s.size() > 4 ? s.substr(3, 2) : ""; }
        else if (a == "--modell") emu::modell = w();
        else if (a == "--heap") heapKb = atoi(w().c_str());
        else if (a == "--bc") emu::schnappschuss = true;
        else if (a == "--ohne-accel") emu::accelDa = false;
        else if (a == "--bildtakt") bildMs = atoi(w().c_str());
        else if (a == "--zeit") emu::wandStart = atof(w().c_str()) * 1000;
        else if (a == "--schrift") schrift = w();
        else if (a == "--laut") emu::laut = true;
        else if (a == "--skript") skript = w();
        else if (a[0] == '-') { fprintf(stderr, "unbekannt: %s (README.md)\n", a.c_str()); return 2; }
        else buendel = a;
    }
    if (buendel.empty()) { fprintf(stderr, "Aufruf: lite-emu [Schalter] <…/js/MainAbility> [--skript datei] — s. README.md\n"); return 2; }
    mkdir(emu::daten.c_str(), 0755);
    char voll[PATH_MAX];
    if (realpath(emu::daten.c_str(), voll)) emu::daten = voll;
    if (realpath(buendel.c_str(), voll)) buendel = voll;

    schirm.start();
    GraphicStartUp::Init();
    static uint8_t psram[MIN_FONT_PSRAM_LENGTH];
    if (schrift.empty()) schrift = std::string(getenv("HOME")) + "/huawei-lite-engine/quellen/arkui_ui_lite/tools/qt/simulator/font/";
    UIFont *f = UIFont::GetInstance();
    f->SetFont(new UIFontVector());
    f->SetPsramMemory(reinterpret_cast<uintptr_t>(psram), sizeof psram);
    if (f->SetFontPath(schrift.c_str(), BaseFont::DYNAMIC_FONT) != 0) emu::sagen("FEHLER", "Schrift fehlt: " + schrift);
    f->RegisterFontInfo("SourceHanSansSC-Regular.otf");
    f->SetCurrentLangId(0);
    ProductAdapter::SetDefaultFontStyle("SourceHanSansSC-Regular.otf", 30);
    ProductAdapter::SetScreenSize(emu::breite, emu::hoehe);
    ProductAdapter::InitDeviceInfo("liteWearable");
    ProductAdapter::InitExtraModulesGetter(pfModule, nullptr);
    ProductAdapter::RegTEHandlers({[]() { TaskManager::GetInstance()->TaskHandler(); }, nullptr});
    ProductAdapter::InitConsoleNativeHandler([](uint8_t, const char *t) { emu::sagen("APP", t); });
    JsAsyncWork::SetAppQueueHandler(MessageQueueUtils::CreateMessageQueue(64, sizeof(AbilityInnerMsg)));
    InputDeviceManager::GetInstance()->Add(&finger);
    InputDeviceManager::GetInstance()->Add(&krone);

    DebuggerConfig k{};
    k.heapSize = heapKb * 1024; k.snapshotMode = emu::schnappschuss; k.startDebuggerServer = false;
    Debugger::GetInstance().ConfigEngineDebugger(k);
    app = new JSAbility();
    app->Launch(buendel.c_str(), "org.pumpfoil.gt", 1);
    app->Show();
    heapSagen("nach dem Start");

    std::ifstream d(skript);
    std::istream &ein = skript.empty() ? std::cin : d;
    if (!skript.empty() && !d) { fprintf(stderr, "kein Skript %s\n", skript.c_str()); return 2; }
    std::string zeile;
    while (!emu::beendet && std::getline(ein, zeile)) befehl(zeile);
    heapSagen("am Ende");
    fflush(stdout);
    _Exit(fehler ? 1 : 0);   // ohne Aufraeumen: das Ende der App ist mit `app.terminate` gemeint, nicht das des Emulators
}
