// Support Independence Fix shim: guards the vanilla EU4 crash where
// CSupportIndependence::OnDisable dereferences an already-removed
// relation during peace-treaty annexation (ClearRelations -> Transfer).
//
// The shim tracks live CSupportIndependence objects: Link and OnEnable
// register, the deleting destructor unregisters. OnDisable for an
// unregistered (already torn down) object is skipped — the relation is
// already gone, so teardown is complete. Unregistered but plausible
// objects (created via paths bypassing Link/OnEnable, e.g. save load)
// fall back to a country-index plausibility check before calling orig.
//
// Hooks are installed by patching the CSupportIndependence vtable slots
// directly (no stolen-byte trampolines, so no RIP-relative relocation
// hazards and no low-page allocation competing with other shims).
#include "engine_api.h"
#include "shim_country.h"
#include "shim_log.h"

#include <cstdint>
#include <cstring>
#include <mutex>
#include <sys/mman.h>
#include <unordered_set>

namespace {

using VoidMethodFn = void (*)(void*);
VoidMethodFn g_origOnDisable = nullptr;
VoidMethodFn g_origLink = nullptr;
VoidMethodFn g_origOnEnable = nullptr;
VoidMethodFn g_origD0 = nullptr;

std::mutex g_mutex;
std::unordered_set<void*> g_live;

bool patchVtableSlot(uintptr_t slotAddr, void* wrapper, VoidMethodFn* origOut) {
    uintptr_t pageBase = slotAddr & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        shimlog::line("mprotect failed for vtable page %p", (void*)pageBase);
        return false;
    }
    *origOut = *(VoidMethodFn*)slotAddr;
    *(void**)slotAddr = wrapper;
    __builtin___clear_cache((char*)slotAddr, (char*)slotAddr + 8);
    mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
    return true;
}

void hookLink(void* self) {
    g_origLink(self);
    std::lock_guard<std::mutex> lock(g_mutex);
    g_live.insert(self);
}

void hookOnEnable(void* self) {
    g_origOnEnable(self);
    std::lock_guard<std::mutex> lock(g_mutex);
    g_live.insert(self);
}

void hookD0(void* self) {
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        g_live.erase(self);
    }
    g_origD0(self);
}

void hookOnDisable(void* self) {
    bool live = false;
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        auto it = g_live.find(self);
        if (it != g_live.end()) {
            g_live.erase(it);
            live = true;
        }
    }
    if (live) {
        g_origOnDisable(self);
        return;
    }
    // Unregistered: either already torn down (the crash case) or created
    // via a path bypassing Link/OnEnable. Plausibility-check the country
    // indices; only call orig if they are sane.
    int16_t oi = *(int16_t*)((char*)self + suppindfix::SI_OVERLORD_IDX_OFF);
    int16_t si = *(int16_t*)((char*)self + suppindfix::SI_SUBJECT_IDX_OFF);
    void* db = *(void**)suppindfix::ADDR_CountryDataBasePtr;
    int count = 0;
    if (db)
        shimcommon::countryByIndexAt(db, suppindfix::COUNTRIES_OFF,
                                     suppindfix::COUNT_OFF, 0, &count);
    if (count > 0 && oi >= 0 && si >= 0 && oi < count && si < count) {
        shimlog::line("SI OnDisable unregistered but plausible (%p idx %d/%d), calling orig",
                      self, (int)oi, (int)si);
        g_origOnDisable(self);
    } else {
        shimlog::line("SI OnDisable skipped for dead relation %p (idx %d/%d count %d)",
                      self, (int)oi, (int)si, count);
    }
}

__attribute__((constructor)) void init() {
    shimlog::init("support-independence-fix", "suppind_fix.log");
    shimlog::line("init start");
    struct GuardHook { const char* name; uintptr_t slot; void* fn; VoidMethodFn* orig; };
    GuardHook guards[] = {
        {"Link", suppindfix::VTABLE_SI_LINK, (void*)&hookLink, &g_origLink},
        {"OnEnable", suppindfix::VTABLE_SI_ONENABLE, (void*)&hookOnEnable, &g_origOnEnable},
        {"OnDisable", suppindfix::VTABLE_SI_ONDISABLE, (void*)&hookOnDisable, &g_origOnDisable},
        {"D0", suppindfix::VTABLE_SI_D0, (void*)&hookD0, &g_origD0},
    };
    for (auto& g : guards) {
        if (patchVtableSlot(g.slot, g.fn, g.orig) && *g.orig) {
            shimlog::line("hooked CSupportIndependence::%s via vtable (crash guard)", g.name);
        } else {
            shimlog::line("guard hook %s install failed (vanilla behaviour kept)", g.name);
        }
    }
}

}  // namespace
