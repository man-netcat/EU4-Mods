#include "hooks.h"
#include "log.h"
#include <cstring>
#include <new>
#include <limits.h>
#include <sys/mman.h>

extern "C" {
void dynstub_GetFlag();
void dynstub_TagIndexToTextureIndex();
void dynstub_GetMatrixDimensions();
void dynstub_GetTexture();
void dynstub_HasFlag();
}

namespace dynname {
namespace {
NameResolver* g_names = nullptr;
Fn_GetName orig_GetName = nullptr;
Fn_GetAdjective orig_GetAdjective = nullptr;
Fn_GetDisplayedNameAndRank orig_GetDisplayedNameAndRank = nullptr;
Fn_OnDailyUpdate orig_OnDailyUpdate = nullptr;
Fn_ShouldRenderCustomFlag orig_ShouldRenderCustomFlag = nullptr;

bool hook_ShouldRenderCustomFlag(void* country, bool allowCustom, bool skipRevolution) {
    const bool native = orig_ShouldRenderCustomFlag(country, allowCustom, skipRevolution);
    if (!native) return false;
    const auto caller = reinterpret_cast<uintptr_t>(__builtin_return_address(0));
    try {
        if ((caller == ADDR_CountryButtonFlagCustomRet || caller == ADDR_BitmapFlagCustomRet ||
             caller == ADDR_BitmapParentFlagCustomRet) &&
            dynflag_runtimePtr->flags->hasRevolutionaryOverride(country))
            return false;
    } catch (...) {
        // Keep the native flag when rule evaluation or asset lookup fails.
    }
    return true;
}

const CString* hook_GetName(const TagObj* self, bool a, bool b, bool c) {
    // Map-name generation lives in CEU3GraphicalMap::SetMapNameMode
    // (ADDR_MapNameModeBegin..End): calls from there are map context.
    try {
        uintptr_t ra = (uintptr_t)__builtin_return_address(0);
        bool isMap = (ra >= ADDR_MapNameModeBegin && ra < ADDR_MapNameModeEnd);
        // Rival selection list (CPossibleRivalEntry ctor): short plain
        // name only, the list box cannot fit full constructed titles.
        bool isRival = (ra >= ADDR_PossibleRivalEntryCtor && ra < ADDR_PossibleRivalEntryCtorEnd);
        bool isHeader = (ra == ADDR_LabelNationNameCallRet);
        if (isHeader) {
            if (const CString* dyn = g_names->resolveWrappedName(self)) return dyn;
        } else if (isRival) {
            if (const CString* dyn = g_names->resolveShortName(self)) return dyn;
        } else if (const CString* dyn = g_names->resolve(self, false, isMap)) return dyn;
    } catch (...) {
        // Exception firewall: never throw through engine frames.
    }
    return orig_GetName(self, a, b, c);
}
const CString* hook_GetAdjective(const TagObj* self) {
    try {
        if (const CString* dyn = g_names->resolve(self, true)) return dyn;
    } catch (...) {
        // Exception firewall: never throw through engine frames.
    }
    return orig_GetAdjective(self);
}


// CCountry::GetDisplayedNameAndRank composes "$RANK$ of $COUNTRY$" from
// GetGovernmentName + CCountryTag::GetName; with our full constructed
// name from GetName the tooltip reads "County of County of X". Its only
// callers are tooltip builders (CInGameIdler::GetInterfaceToolTip,
// CCountryDiplomacyView::GetToolTip), so return the full UI name here
// and skip the engine composition (which would also lose flavour-title
// words that differ from the EU4 govname word).
void hook_GetDisplayedNameAndRank(CString* out, void* self, bool b) {
    try {
        CString full;
        if (g_names->resolveFullForCountry(self, full)) {
            // sret object is uninitialised storage: construct, don't assign.
            new (out) CString(full);
            return;
        }
    } catch (...) {
        // Exception firewall: fall through to the engine original.
    }
    orig_GetDisplayedNameAndRank(out, self, b);
}

// After the engine updates the diplomacy view, replace the
// window_title text ("Diplomacy") with the full country name; the
// redundant label_nation beside the flag is parked offscreen in the
// mod gui, so the name lives only in the title banner.
void hook_OnDailyUpdate(void* self) {
    orig_OnDailyUpdate(self);
    try {
        g_names->applyDiplomacyTitle(self, orig_GetDisplayedNameAndRank);
    } catch (...) {
        // Exception firewall: vanilla title kept.
    }
}

// ---- inline hook machinery ----

} // namespace

void HookInstaller::installAll(const char* exe) {
    g_names = &names_;
    static const unsigned char expectGetName[] = {0x55,0x41,0x57,0x41,0x56,0x41,0x54,0x53};
    static const unsigned char expectGetAdj[]  = {0x41,0x57,0x41,0x56,0x53};
    bool okName = memcmp((void*)ADDR_GetName, expectGetName, sizeof(expectGetName)) == 0;
    bool okAdj  = memcmp((void*)ADDR_GetAdjective, expectGetAdj, sizeof(expectGetAdj)) == 0;
    logline("loaded into %s; GetName bytes %s, GetAdjective bytes %s", exe,
            okName ? "OK" : "MISMATCH", okAdj ? "OK" : "MISMATCH");
    if (!okName && !okAdj) return;
    if (!allocLowPage()) return;

    unsigned char* firstPage = lowPage_;
    void* m2 = mmap((void*)0x09000000, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                    MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (m2 == MAP_FAILED || !rel32Fits(ADDR_GetAdjective, (uintptr_t)m2)) m2 = nullptr;

    if (okName) {
        if (installHook(ADDR_GetName, (void*)&hook_GetName, 8, (void**)&orig_GetName, firstPage))
            logline("hooked CCountryTag::GetName");
    }
    if (okAdj && m2) {
        if (installHook(ADDR_GetAdjective, (void*)&hook_GetAdjective, 5, (void**)&orig_GetAdjective, (unsigned char*)m2))
            logline("hooked CCountryTag::GetAdjective");
    }

    // --- GetDisplayedNameAndRank hook (tooltip full-name) ---
    {
        static const unsigned char expectGDNAR[] = {0x41, 0x57, 0x41, 0x56, 0x53};
        void* pg = mmap((void*)0x06000000, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (memcmp((void*)ADDR_GetDisplayedNameAndRank, expectGDNAR, sizeof(expectGDNAR)) != 0) {
            logline("GetDisplayedNameAndRank: prologue MISMATCH, skipped");
        } else if (pg == MAP_FAILED || !rel32Fits(ADDR_GetDisplayedNameAndRank, (uintptr_t)pg)) {
            logline("GetDisplayedNameAndRank: no trampoline page");
        } else if (installHook(ADDR_GetDisplayedNameAndRank, (void*)&hook_GetDisplayedNameAndRank, 5,
                               (void**)&orig_GetDisplayedNameAndRank, (unsigned char*)pg)) {
            logline("hooked CCountry::GetDisplayedNameAndRank");
        }
    }

    // --- diplomacy title hook (OnDailyUpdate wrapper) ---
    {
        static const unsigned char expectODU[] = {0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55};
        void* pg = mmap((void*)0x07000000, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (memcmp((void*)ADDR_DiploView_OnDailyUpdate, expectODU, sizeof(expectODU)) != 0) {
            logline("OnDailyUpdate: prologue MISMATCH, skipped");
        } else if (pg == MAP_FAILED || !rel32Fits(ADDR_DiploView_OnDailyUpdate, (uintptr_t)pg)) {
            logline("OnDailyUpdate: no trampoline page");
        } else if (installHook(ADDR_DiploView_OnDailyUpdate, (void*)&hook_OnDailyUpdate, 7,
                               (void**)&orig_OnDailyUpdate, (unsigned char*)pg)) {
            logline("hooked CCountryDiplomacyView::OnDailyUpdate");
        }
    }

    // --- dynamic flag hooks (CFlagTexturemap) ---
    struct FlagHook { uintptr_t addr; void* stub; void** orig; int stolen; unsigned char expect[6]; const char* name; };
    static const FlagHook flagHooks[] = {
        {ADDR_GetFlag,          (void*)&dynstub_GetFlag,          &runtime_.stub.origGetFlag,          6, {0x89,0xf0,0x48,0x8b,0x4f,0x18}, "GetFlag"},
        {ADDR_TagIndexToTexIdx, (void*)&dynstub_TagIndexToTextureIndex, &runtime_.stub.origTagIndexToTextureIndex, 6, {0x89,0xf0,0x48,0x8b,0x4f,0x30}, "TagIndexToTextureIndex"},
        {ADDR_GetMatrixDim,     (void*)&dynstub_GetMatrixDimensions, &runtime_.stub.origGetMatrixDimensions, 6, {0x89,0xf0,0x48,0x8b,0x4f,0x18}, "GetMatrixDimensions"},
        {ADDR_GetTexture,       (void*)&dynstub_GetTexture,       &runtime_.stub.origGetTexture,       6, {0x89,0xf0,0x48,0x8b,0x4f,0x18}, "GetTexture"},
        {ADDR_HasFlag,          (void*)&dynstub_HasFlag,          &runtime_.stub.origHasFlag,          5, {0x89,0xf0,0x48,0x8b,0x0f,0x00}, "HasFlag"},
    };
    uintptr_t hints[] = {0x0a000000, 0x0b000000, 0x0c000000, 0x0d000000, 0x0e000000};
    for (int i = 0; i < 5; ++i) {
        const FlagHook& h = flagHooks[i];
        if (memcmp((void*)h.addr, h.expect, h.stolen) != 0) {
            logline("flag hook %s: prologue MISMATCH, skipped", h.name);
            continue;
        }
        void* pg = mmap((void*)hints[i], 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (pg == MAP_FAILED || !rel32Fits(h.addr, (uintptr_t)pg)) {
            logline("flag hook %s: no trampoline page", h.name);
            continue;
        }
        if (installHook(h.addr, h.stub, h.stolen, h.orig, (unsigned char*)pg))
            logline("hooked CFlagTexturemap::%s", h.name);
    }


    // The map's 3D flags bind the atlas separately from the UV lookup.
    // Only the interface callers use the full texture/UV/dimensions path.
    if (runtime_.stub.origGetFlag && runtime_.stub.origGetMatrixDimensions && runtime_.stub.origGetTexture) {
        static const unsigned char expected[] = {0x55,0x53,0x50,0x8a,0x47,0x22};
        auto* target = reinterpret_cast<const void*>(ADDR_ShouldRenderCustomFlag);
        if (memcmp(target, expected, sizeof(expected)) != 0) {
            logline("ShouldRenderCustomFlag: prologue MISMATCH, skipped");
        } else {
            void* page = mmap(nullptr, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                              MAP_PRIVATE | MAP_ANONYMOUS | MAP_32BIT, -1, 0);
            if (page == MAP_FAILED) {
                logline("ShouldRenderCustomFlag: no trampoline page");
            } else if (installHook(ADDR_ShouldRenderCustomFlag, (void*)&hook_ShouldRenderCustomFlag,
                                   sizeof(expected), (void**)&orig_ShouldRenderCustomFlag,
                                   static_cast<unsigned char*>(page))) {
                logline("hooked CCountry::ShouldRenderCustomFlag for interface flags");
            } else {
                munmap(page, 4096);
            }
        }
    }

    applyBytePatches();
}

} // namespace dynname
