// Unterbau der Engine: Uhrzeit, Zeitgeber, Nachrichtenschlange, Sprache — alles an EINER virtuellen Uhr, damit jeder
// Lauf gleich ausgeht. Die Rechenzeit der echten Uhr ist NICHT nachgebildet: Code kostet hier 0 ms.
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <deque>
#include <list>
#include <map>
#include "emu.h"
#include "global.h"
#include "graphic_timer.h"
#include "hal_tick.h"
#include "js_async_work.h"
#include "js_fwk_common.h"
#include "jerryscript-port.h"
#include "message_queue_utils.h"
#include "nativeapi_timer_task.h"
#include "platform_adapter.h"
#include "ace_log.h"

namespace emu {
uint32_t jetzt = 1000;
double wandStart = 1798016400000.0;
bool schnappschuss = false, beendet = false, rund = true, laut = false;
std::string daten = "daten", sprache = "de", region = "DE", modell = "GT 6";
int breite = 466, hoehe = 466;

void sagen(const char *art, const std::string &text)
{
    printf("%8.3f %-7s %s\n", (jetzt - 1000) / 1000.0, art, text.c_str());
    fflush(stdout);
}

struct Wecker { uint32_t am; uint32_t takt; std::function<void()> fn; };
static std::map<intptr_t, Wecker> wecker;
static intptr_t naechster = 1;

void nach(uint32_t ms, std::function<void()> fn) { wecker[naechster++] = {jetzt + ms, 0, fn}; }

void zeitgeberLauf()
{
    std::list<std::pair<uint32_t, intptr_t>> faellig;
    for (auto &w : wecker) if (w.second.am <= jetzt) faellig.push_back({w.second.am, w.first});
    faellig.sort();
    for (auto &f : faellig) {
        auto it = wecker.find(f.second);
        if (it == wecker.end()) continue;
        auto fn = it->second.fn;
        if (it->second.takt) it->second.am += it->second.takt; else wecker.erase(it);
        fn();
    }
}
}

extern "C" {
int InitTimerTask() { return 0; }
int StartTimerTask(bool isPeriodic, const unsigned int delay, void *cb, void *ctx, timerHandle_t *h)
{
    auto fn = reinterpret_cast<void (*)(void *)>(cb);
    intptr_t id = emu::naechster++;
    emu::wecker[id] = {emu::jetzt + delay, isPeriodic ? delay : 0, [fn, ctx]() { fn(ctx); }};
    *h = reinterpret_cast<timerHandle_t>(id);
    return 0;
}
int StopTimerTask(const timerHandle_t h) { emu::wecker.erase(reinterpret_cast<intptr_t>(h)); return 0; }

void GLOBAL_ConfigLanguage(const char *) {}
int32_t GLOBAL_GetLanguage(char *z, uint8_t len) { snprintf(z, len, "%s", emu::sprache.c_str()); return 0; }
int32_t GLOBAL_GetRegion(char *z, uint8_t len) { snprintf(z, len, "%s", emu::region.c_str()); return 0; }
const char *GetDataPath() { return emu::daten.c_str(); }

double jerry_port_get_current_time(void) { return emu::wandStart + emu::jetzt; }
double jerry_port_get_local_time_zone_adjustment(double ms, bool)
{
    time_t t = static_cast<time_t>(ms / 1000);
    struct tm tm;
    localtime_r(&t, &tm);
    return static_cast<double>(tm.tm_gmtoff) * 1000;
}
}

namespace OHOS {
HALTick &HALTick::GetInstance() { static HALTick i; return i; }
uint32_t HALTick::GetTime() { return emu::jetzt; }
uint32_t HALTick::GetElapseTime(uint32_t s) { return emu::jetzt - s; }

GraphicTimer::GraphicTimer(int32_t p, GraphicTimerCb cb, void *arg, bool per) : periodMs_(p), cb_(cb), arg_(arg), isPeriodic_(per) { timer_ = nullptr; }
GraphicTimer::~GraphicTimer() { Stop(); }
bool GraphicTimer::Start()
{
    Stop();
    timerHandle_t h;
    StartTimerTask(isPeriodic_, periodMs_, reinterpret_cast<void *>(+[](void *t) { static_cast<GraphicTimer *>(t)->Callback(); }), this, &h);
    timer_ = reinterpret_cast<decltype(timer_)>(h);
    return true;
}
bool GraphicTimer::SetPeriod(int32_t p) { periodMs_ = p; return true; }
void GraphicTimer::Stop() { if (timer_) StopTimerTask(reinterpret_cast<timerHandle_t>(timer_)); timer_ = nullptr; }

namespace ACELite {
static std::deque<AbilityInnerMsg> schlange;
QueueHandler MessageQueueUtils::CreateMessageQueue(uint32_t, uint32_t) { return &schlange; }
int8_t MessageQueueUtils::DeleteMessageQueue(QueueHandler) { return MSGQ_OK; }
int8_t MessageQueueUtils::PutMessage(QueueHandler, const void *m, uint32_t)
{
    schlange.push_back(*static_cast<const AbilityInnerMsg *>(m));
    return MSGQ_OK;
}
int8_t MessageQueueUtils::GetMessage(QueueHandler, void *, uint32_t) { return MSGQ_FAIL; }

void PrintVersionTrace() {}
void SetEngineSnapshotMode(bool &m) { m = emu::schnappschuss; }
void SetEngineSnapshotModeManually(bool &m) { m = emu::schnappschuss; }
void Terminate(uint16_t) { emu::beendet = true; emu::sagen("ENDE", "app.terminate"); }
void Srand(unsigned) { srand(1); }

// Protokoll: Meldungen der App (console.*) immer, die der Engine nur Fehler — alle mit --laut.
static void ausgeben(const char *art, const char *msg, va_list a, bool immer)
{
    if (!immer && !emu::laut) return;
    std::string f(msg);
    for (size_t p; (p = f.find("{public}")) != std::string::npos;) f.erase(p, 8);
    char b[1024];
    vsnprintf(b, sizeof b, f.c_str(), a);
    // Rauschen ohne Aussage: file.writeText ohne `append`, Show direkt nach Launch
    if (!emu::laut && (strstr(b, "ValueToBoolean params invalid") || strstr(b, "current state(2) is invalid"))) return;
    emu::sagen(art, b);
}
#define LOGFN(name, art, immer) void name(HiLogModuleType, const char *msg, ...) { va_list a; va_start(a, msg); ausgeben(art, msg, a, immer); va_end(a); }
LOGFN(HILOG_FATAL, "ENGINE!", true)
LOGFN(HILOG_ERROR, "ENGINE!", true)
LOGFN(HILOG_WARN, "engine", false)
LOGFN(HILOG_INFO, "engine", false)
LOGFN(HILOG_DEBUG, "engine", false)
}
}

int pfAusgabe(const char *format, ...)
{
    static std::string z;
    char b[1024];
    va_list a;
    va_start(a, format);
    int n = vsnprintf(b, sizeof b, format, a);
    va_end(a);
    z += b;
    for (size_t p; (p = z.find('\n')) != std::string::npos; z.erase(0, p + 1)) emu::sagen("APP", z.substr(0, p));
    return n;
}

namespace emu {
bool schlangeLauf()
{
    using namespace OHOS::ACELite;
    bool etwas = false;
    // nur was JETZT ansteht: neue Arbeit kommt in der naechsten Runde dran (wie die Hauptschleife der App)
    for (size_t n = schlange.size(); n > 0 && !schlange.empty(); n--) {
        AbilityInnerMsg m = schlange.front();
        schlange.pop_front();
        etwas = true;
        if (m.msgId == ASYNCWORK) { AsyncWork *w = static_cast<AsyncWork *>(m.data); JsAsyncWork::ExecuteAsyncWork(w); }
    }
    return etwas;
}
}
