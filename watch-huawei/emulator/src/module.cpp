// Attrappen der Systemmodule, die unsere App benutzt: file (Original aus commonlibrary_utils_lite, samt 4-KB-Lesegrenze),
// device, sensor, geolocation, vibrator, brightness, wearengine. router, app, Zeitgeber, console: Original der Engine.
#include <cstring>
#include "emu.h"
#include "js_async_work.h"
#include "jsi.h"
#include "nativeapi_fs.h"
#include "product_adapter.h"

using namespace OHOS::ACELite;

namespace OHOS { namespace ACELite { void InitNativeApiFs(JSIValue exports); } }

namespace emu {
bool accelDa = true, gpsAn = false, accelAn = false, pulsAn = false;
std::string cert, handyCert;
int handyCode = 206, handyMs = 120;

// Rueckrufe eines Abos (success/fail) festhalten
struct Abo {
    JSIValue args = nullptr;
    void setze(JSIValue a) { loese(); args = JSI::AcquireValue(a); }
    void loese() { if (args) JSI::ReleaseValue(args); args = nullptr; }
    void ruf(const char *name, JSIValue *argv, int n)
    {
        if (!args) return;
        JSIValue halt = JSI::AcquireValue(args);
        JSIValue f = JSI::GetNamedProperty(halt, name);
        JSIValue u = JSI::CreateUndefined();
        if (JSI::ValueIsFunction(f)) JSI::CallFunction(f, u, argv, n);
        JSI::ReleaseValueList(f, u, halt, ARGS_END);
    }
};
static Abo aAccel, aPuls, aGps, aMsg;

static void ruf(JSIValue args, const char *name, JSIValue *argv, int n)
{
    JSIValue f = JSI::GetNamedProperty(args, name);
    JSIValue u = JSI::CreateUndefined();
    if (JSI::ValueIsFunction(f)) JSI::CallFunction(f, u, argv, n);
    JSI::ReleaseValueList(f, u, ARGS_END);
}

void accel(double x, double y, double z)
{
    if (!aAccel.args) return;
    JSIValue o = JSI::CreateObject();
    JSI::SetNumberProperty(o, "x", x); JSI::SetNumberProperty(o, "y", y); JSI::SetNumberProperty(o, "z", z);
    aAccel.ruf("success", &o, 1);
    JSI::ReleaseValue(o);
}
void puls(int bpm)
{
    if (!aPuls.args) return;
    JSIValue o = JSI::CreateObject();
    JSI::SetNumberProperty(o, "heartRate", bpm);
    aPuls.ruf("success", &o, 1);
    JSI::ReleaseValue(o);
}
void gps(double lat, double lon, double acc)
{
    if (!aGps.args) return;
    JSIValue o = JSI::CreateObject();
    JSI::SetNumberProperty(o, "latitude", lat); JSI::SetNumberProperty(o, "longitude", lon);
    JSI::SetNumberProperty(o, "accuracy", acc); JSI::SetNumberProperty(o, "time", wandStart + jetzt);
    aGps.ruf("success", &o, 1);
    JSI::ReleaseValue(o);
}
void vomHandy(const std::string &t)
{
    if (!aMsg.args) { sagen("HANDY", "Nachricht an die Uhr verworfen: kein Empfaenger angemeldet"); return; }
    JSIValue o = JSI::CreateObject();
    JSI::SetStringProperty(o, "message", t.c_str());
    aMsg.ruf("success", &o, 1);
    JSI::ReleaseValue(o);
}
}

using emu::sagen;
#define FN(name) static JSIValue name(const JSIValue thisVal, const JSIValue *args, uint8_t n)
#define U JSI::CreateUndefined()

FN(AccelAb) { emu::aAccel.setze(args[0]); emu::accelAn = true; sagen("SENSOR", "Beschleunigung an"); return U; }
FN(AccelWeg) { if (emu::aAccel.args) sagen("SENSOR", "Beschleunigung aus"); emu::aAccel.loese(); emu::accelAn = false; return U; }
FN(PulsAb) { emu::aPuls.setze(args[0]); emu::pulsAn = true; sagen("SENSOR", "Puls an"); return U; }
FN(PulsWeg) { if (emu::aPuls.args) sagen("SENSOR", "Puls aus"); emu::aPuls.loese(); emu::pulsAn = false; return U; }
FN(GpsAb) { emu::aGps.setze(args[0]); emu::gpsAn = true; sagen("SENSOR", "GPS an"); return U; }
FN(GpsWeg) { if (emu::aGps.args) sagen("SENSOR", "GPS aus"); emu::aGps.loese(); emu::gpsAn = false; return U; }
FN(Vib)
{
    char *m = n ? JSI::GetStringProperty(args[0], "mode") : nullptr;
    sagen("VIBRA", m ? m : "long");
    JSI::ReleaseString(m);
    return U;
}
FN(Wach) { sagen("DISPLAY", JSI::GetBooleanProperty(args[0], "keepScreenOn") ? "bleibt an" : "darf ausgehen"); return U; }

static void geraet(void *d)
{
    JSIValue a = static_cast<JSIValue>(d);
    JSIValue o = JSI::CreateObject();
    JSI::SetStringProperty(o, "brand", "HUAWEI"); JSI::SetStringProperty(o, "manufacturer", "HUAWEI");
    JSI::SetStringProperty(o, "model", emu::modell.c_str()); JSI::SetStringProperty(o, "product", emu::modell.c_str());
    JSI::SetStringProperty(o, "language", emu::sprache.c_str()); JSI::SetStringProperty(o, "region", emu::region.c_str());
    JSI::SetNumberProperty(o, "windowWidth", emu::breite); JSI::SetNumberProperty(o, "windowHeight", emu::hoehe);
    JSI::SetNumberProperty(o, "screenDensity", 2); JSI::SetStringProperty(o, "screenShape", emu::rund ? "circle" : "rect");
    JSI::SetNumberProperty(o, "apiVersion", 10); JSI::SetStringProperty(o, "deviceType", "liteWearable");
    emu::ruf(a, "success", &o, 1); emu::ruf(a, "complete", &o, 1);
    JSI::ReleaseValueList(o, a, ARGS_END);
}
FN(Info) { if (n) JsAsyncWork::DispatchAsyncWork(geraet, JSI::AcquireValue(args[0])); return U; }

// --- Wear Engine: Dienstfassung 401 (die JS-SDK-Datei der App ruft dann sendMsg/subscribeMsg)
FN(WeVersion)
{
    JSIValue v = JSI::CreateString("5.0.2.401");
    emu::ruf(args[0], "complete", &v, 1);
    JSI::ReleaseValue(v);
    return U;
}
FN(WeCert)
{
    char *c = JSI::GetStringProperty(args[0], "appCert");
    emu::cert = c ? c : "";
    JSI::ReleaseString(c);
    emu::ruf(args[0], "complete", nullptr, 0);
    return U;
}
FN(WeDa) { emu::ruf(args[0], "success", nullptr, 0); return U; }   // detect: Handy-App installiert
FN(WeOk) { emu::ruf(args[0], "complete", nullptr, 0); return U; }
FN(WeEmpfang) { emu::aMsg.setze(args[0]); sagen("WEAR", "Empfaenger angemeldet"); return U; }
FN(WeAb) { emu::aMsg.loese(); return U; }
FN(WeSenden)
{
    char *t = JSI::GetStringProperty(args[0], "message");
    char *b = JSI::GetStringProperty(args[0], "bundleName");
    std::string s = t ? t : "(ohne Text)";
    sagen("WEAR>", std::string(b ? b : "?") + " " + std::to_string(s.size()) + " B: " + s);
    JSI::ReleaseString(t); JSI::ReleaseString(b);
    if (emu::handyCode == 0) return U;
    JSIValue a = JSI::AcquireValue(args[0]);
    bool passt = emu::cert.compare(0, emu::handyCert.size(), emu::handyCert) == 0;   // Signatur der Handy-App
    if (!passt) sagen("WEAR", "abgewiesen: Uhr erwartet Signatur " + emu::cert.substr(0, 8) + ", Handy-App hat " + emu::handyCert);
    emu::nach(emu::handyMs, [a, passt]() {
        if (emu::handyCode == 207 && passt) emu::ruf(a, "success", nullptr, 0);
        else {
            JSIValue v[2] = {JSI::CreateString("send fail"), JSI::CreateNumber(passt ? emu::handyCode : 206)};
            emu::ruf(a, "fail", v, 2);
            JSI::ReleaseValueList(v[0], v[1], ARGS_END);
        }
        JSI::ReleaseValue(a);
    });
    return U;
}

static void InitSensor(JSIValue e)
{
    if (emu::accelDa) { JSI::SetModuleAPI(e, "subscribeAccelerometer", AccelAb); JSI::SetModuleAPI(e, "unsubscribeAccelerometer", AccelWeg); }
    JSI::SetModuleAPI(e, "subscribeHeartRate", PulsAb); JSI::SetModuleAPI(e, "unsubscribeHeartRate", PulsWeg);
}
static void InitGeo(JSIValue e) { JSI::SetModuleAPI(e, "subscribe", GpsAb); JSI::SetModuleAPI(e, "unsubscribe", GpsWeg); }
static void InitVib(JSIValue e) { JSI::SetModuleAPI(e, "vibrate", Vib); }
static void InitHell(JSIValue e) { JSI::SetModuleAPI(e, "setKeepScreenOn", Wach); }
static void InitGeraet(JSIValue e) { JSI::SetModuleAPI(e, "getInfo", Info); }
static void InitWear(JSIValue e)
{
    JSI::SetModuleAPI(e, "getWearEngineVersion", WeVersion);
    JSI::SetModuleAPI(e, "setPackageName", WeOk); JSI::SetModuleAPI(e, "setFingerprint", WeCert); JSI::SetModuleAPI(e, "detect", WeDa);
    JSI::SetModuleAPI(e, "subscribeMsg", WeEmpfang); JSI::SetModuleAPI(e, "unsubscribeMsg", WeAb);
    JSI::SetModuleAPI(e, "sendMsg", WeSenden);
}
static Module MODULE[] = {{"file", InitNativeApiFs}, {"sensor", InitSensor}, {"geolocation", InitGeo}, {"vibrator", InitVib},
    {"brightness", InitHell}, {"device", InitGeraet}, {"wearengine", InitWear}};
Module *pfModule(uint16_t &n) { n = sizeof(MODULE) / sizeof(Module); return MODULE; }
