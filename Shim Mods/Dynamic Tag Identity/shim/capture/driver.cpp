// Starts a date in EU4 without a mouse, has the shim log every country on the
// first day, and quits. Loaded next to libdynname_core.so by
// tools/capture_engine_log.sh; never part of a normal launch.
// CAP_DATE: the date (1444.11.11), CAP_TAG: the country to play, CAP_SAVE: also
// write an autosave, which tells everything about every country.
#include "engine_api.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>
#include <sys/mman.h>
#include <unistd.h>

using namespace dynname;
namespace {
using Fn_Idle = void (*)(void*, bool);
enum class Step { Menu, Lobby, Country, Start, Wait };
// Frames between steps: commands run in the engine's own loop.
constexpr int SETTLE = 40, DAY_ONE = 25, GIVE_UP = 1500;
Step step = Step::Menu;
int frame = 0, since = 0;

void say(const char* what, long value = 0) {
    fprintf(stderr, "[capture] frame %d: %s %ld\n", frame, what, value);
    fflush(stderr);
}
template <class T> T& field(void* object, size_t offset) {
    return *reinterpret_cast<T*>(static_cast<char*>(object) + offset);
}
void* lobbyOf(void* frontEnd) { // as in CFrontEndState::ContinueGame
    void* views = field<void*>(frontEnd, OFF_FRONTEND_VIEWS);
    char* view = views ? field<char*>(views, OFF_VIEWS_SETUP) : nullptr;
    return view ? view - OFF_SETUP_AS_VIEW : nullptr;
}
void* countryOf(const char* tag) {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    if (!db) return nullptr;
    void** list = field<void**>(db, OFF_DB_COUNTRIES);
    for (int i = 0; i < field<int>(db, OFF_DB_COUNTRYCOUNT); ++i)
        if (list[i] && tagString(tagOf(list[i])) == tag) return list[i];
    return nullptr;
}
void next(Step to) { step = to; since = frame; }

void frontEndIdle(void* frontEnd, bool active) {
    reinterpret_cast<Fn_Idle>(ADDR_FrontEndIdle)(frontEnd, active);
    ++frame;
    if (frame - since < SETTLE) return;
    void* lobby = lobbyOf(frontEnd);
    if (step == Step::Menu) {
        reinterpret_cast<void (*)(void*)>(ADDR_OpenSinglePlayer)(frontEnd);
        next(Step::Lobby);
    } else if (step == Step::Lobby && lobby && field<int>(frontEnd, OFF_FRONTEND_VIEW) == FRONTEND_VIEW_LOBBY) {
        int date = 0;
        reinterpret_cast<void (*)(int*, const CString&)>(ADDR_DateFromString)(&date, CString(getenv("CAP_DATE")));
        reinterpret_cast<void (*)(void*, int)>(ADDR_SetupChangeDate)(lobby, date);
        say("date wanted", date);
        next(Step::Country);
    } else if (step == Step::Country) {
        say("date set", field<int>(lobby, OFF_SETUP_DATE));
        void* country = countryOf(getenv("CAP_TAG"));
        if (!country) { say("no such country"); _exit(3); }
        reinterpret_cast<void (*)(void*, const void*, bool)>(ADDR_SetupSelectCountry)(
            lobby, static_cast<char*>(country) + OFF_COUNTRY_TAGWORD, true);
        next(Step::Start);
    } else if (step == Step::Start) {
        say("start");
        reinterpret_cast<void (*)(void*)>(ADDR_SetupDoStart)(lobby);
        next(Step::Wait);
    }
}
bool logged(const char* text) {
    std::ifstream log(std::string(getenv("HOME")) + "/dynname_core.log");
    for (std::string line; std::getline(log, line);)
        if (line.find(text) != std::string::npos) return true;
    return false;
}
void inGameIdle(void* idler, bool active) {
    static int seen = 0;
    reinterpret_cast<Fn_Idle>(ADDR_InGameIdle)(idler, active);
    ++frame, ++seen;
    if (seen == DAY_ONE) { say("sweep"); setenv("DYN_VERIFY_ALL", "1", 1); }
    if (seen > DAY_ONE && seen % 5 == 0 && logged("verify-sweep: names done") && logged("verify-sweep: flags done")) {
        if (getenv("CAP_SAVE")) reinterpret_cast<void (*)()>(ADDR_Autosave)();
        say("done");
        _exit(0);
    }
    if (seen > GIVE_UP) { say("no sweep"); _exit(4); }
}
// Only a slot that still holds the expected function is replaced.
bool replaceSlot(uintptr_t vtable, uintptr_t expected, void* with) {
    uintptr_t* slots = reinterpret_cast<uintptr_t*>(vtable);
    for (int i = 0; i < 80; ++i) {
        if (slots[i] != expected) continue;
        mprotect(reinterpret_cast<void*>(reinterpret_cast<uintptr_t>(&slots[i]) & ~4095ul), 8192,
                 PROT_READ | PROT_WRITE | PROT_EXEC);
        slots[i] = reinterpret_cast<uintptr_t>(with);
        return true;
    }
    return false;
}
__attribute__((constructor)) void init() {
    char exe[4096];
    const ssize_t n = readlink("/proc/self/exe", exe, sizeof exe);
    if (n < 4 || std::string(exe, n).substr(n - 4) != "/eu4" || !getenv("CAP_DATE") || !getenv("CAP_TAG")) return;
    if (!replaceSlot(ADDR_FrontEndVtable, ADDR_FrontEndIdle, reinterpret_cast<void*>(frontEndIdle)) ||
        !replaceSlot(ADDR_InGameVtable, ADDR_InGameIdle, reinterpret_cast<void*>(inGameIdle))) {
        say("another version of the game");
        _exit(5);
    }
}
} // namespace
