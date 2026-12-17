#include "hooks.h"
#include "log.h"
#include <cstring>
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
FlagResolver* g_flags = nullptr;
Fn_GetName orig_GetName = nullptr;
Fn_GetAdjective orig_GetAdjective = nullptr;
Fn_NeedsUpdate orig_NeedsUpdate = nullptr;
const CString* hook_GetName(const TagObj* self, bool a, bool b, bool c) {
    // Map-name generation lives in CEU3GraphicalMap::SetMapNameMode
    // (0x1c29bd0-0x1c2c3b4): calls from there are map context.
    try {
        uintptr_t ra = (uintptr_t)__builtin_return_address(0);
        bool isMap = (ra >= 0x1c29bd0 && ra < 0x1c2c3b4);
        if (const CString* dyn = g_names->resolve(self, false, isMap)) return dyn;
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


using Fn_NeedsUpdate = bool (*)(void* self, const CString& folder, std::vector<CString>* files);
bool hook_NeedsUpdate(void* self, const CString& folder, std::vector<CString>* files) {
    try {
        if (folder.find("flags") != std::string::npos) g_flags->registerVariants(self, files);
    } catch (...) {
        // Exception firewall: never throw through engine frames.
    }
    return orig_NeedsUpdate(self, folder, files);
}

struct ResolvedFlag {
    int fake = -1;
    void* tex = nullptr;
    std::string key;
};


// ---- inline hook machinery ----
unsigned char* lowPage_ = nullptr;

bool rel32Fits(uintptr_t from, uintptr_t to) {
    int64_t d = (int64_t)to - (int64_t)(from + 5);
    return d >= INT32_MIN && d <= INT32_MAX;
}


} // namespace

bool HookInstaller::installHook(uintptr_t target, void* hookFunc, int stolenLen, void** trampolineOut, unsigned char* page) {
    unsigned char* t = page;
    // entry stub (jumped to from target): movabs rax, hookFunc ; jmp rax
    unsigned char* p = t;
    *p++ = 0x48; *p++ = 0xB8; memcpy(p, &hookFunc, 8); p += 8;
    *p++ = 0xFF; *p++ = 0xE0;
    // alignment pad
    while ((uintptr_t)p % 16) *p++ = 0xCC;
    unsigned char* origStub = p;
    memcpy(p, (void*)target, stolenLen); p += stolenLen;
    *p++ = 0xE9;
    // rel32 is relative to the end of the jmp instruction (disp field + 4)
    int32_t back = (int32_t)((int64_t)(target + stolenLen) - (int64_t)((uintptr_t)p + 4));
    memcpy(p, &back, 4); p += 4;
    __builtin___clear_cache((char*)t, (char*)p);

    if (!rel32Fits(target, (uintptr_t)t)) { logline("rel32 overflow for target %p", (void*)target); return false; }

    uintptr_t pageBase = target & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        logline("mprotect failed for %p", (void*)target); return false;
    }
    unsigned char* dst = (unsigned char*)target;
    int32_t rel = (int32_t)((int64_t)(uintptr_t)t - (int64_t)(target + 5));
    dst[0] = 0xE9; memcpy(dst + 1, &rel, 4);
    for (int i = 5; i < stolenLen; ++i) dst[i] = 0x90;
    __builtin___clear_cache((char*)target, (char*)target + stolenLen);
    mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
    *trampolineOut = origStub;
    return true;
}

bool HookInstaller::allocLowPage() {
    const uintptr_t hints[] = {0x08000000, 0x10000000, 0x20000000, 0x30000000, 0x01000000};
    for (uintptr_t h : hints) {
        void* m = mmap((void*)h, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) continue;
        if (rel32Fits(ADDR_GetName, (uintptr_t)m) && rel32Fits(ADDR_GetAdjective, (uintptr_t)m)) {
            lowPage_ = (unsigned char*)m;
            logline("trampoline page at %p", m);
            return true;
        }
        munmap(m, 4096);
    }
    logline("could not allocate low trampoline page");
    return false;
}


void HookInstaller::installAll(const char* exe) {
    g_names = &names_;
    g_flags = &flags_;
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


    // NeedsUpdate hook: registers variant flag files into the atlas build.
    {
        static const unsigned char expectNU[] = {0x55,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53};
        void* pg = mmap((void*)0x0f000000, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (memcmp((void*)ADDR_NeedsUpdate, expectNU, sizeof(expectNU)) != 0) {
            logline("NeedsUpdate: prologue MISMATCH, skipped");
        } else if (pg == MAP_FAILED || !rel32Fits(ADDR_NeedsUpdate, (uintptr_t)pg)) {
            logline("NeedsUpdate: no trampoline page");
        } else if (installHook(ADDR_NeedsUpdate, (void*)&hook_NeedsUpdate, 10, (void**)&orig_NeedsUpdate, (unsigned char*)pg)) {
            logline("hooked CFlagTexturemap::NeedsUpdate");
        }
    }

    // Map names: EU4 uppercases them in CGenerateNamesWork::AddNameArea
    // (CString::ToUpper call at 0x1b5dcd4 on a temp CString). NOP the call
    // so map text keeps the constructed mixed-case name (EU5-style with
    // our Cormorant map font). DYN_MAP_UPPER=1 keeps vanilla behavior.
    {
        const char* keepUpper = getenv("DYN_MAP_UPPER");
        bool skip = keepUpper && strcmp(keepUpper, "1") == 0;
        unsigned char* p = reinterpret_cast<unsigned char*>(0x1b5dcd4);
        static const unsigned char expectCall[] = {0xe8, 0x25, 0xf2, 0x9e, 0x00};
        if (skip) {
            logline("mapname ToUpper patch: disabled by DYN_MAP_UPPER=1");
        } else if (memcmp(p, expectCall, sizeof(expectCall)) != 0) {
            logline("mapname ToUpper patch: call bytes mismatch at 0x1b5dcd4, skipped");
        } else {
            uintptr_t pageBase = 0x1b5dcd4 & ~uintptr_t(4095);
            if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) == 0) {
                memset(p, 0x90, 5);
                __builtin___clear_cache((char*)p, (char*)p + 5);
                mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
                logline("mapname ToUpper patch: NOPed call in AddNameArea");
            }
        }
    }

    // Wide flag atlas (EU5 3:2 banners): widen CFlagTexturemap cells
    // 128x128 -> 192x128 and atlas page width 2048 -> 4096. OFF by default:
    // Pre-rendered flag files are 192x128 wide (EU5 3:2 banners), so the
    // disc atlas must be wide for them (and EU4ctx conversions) to pack
    // correctly. Opt out with DYNFLAGS_WIDE=0 (vanilla square cells; only
    // sensible if the pre-rendered files are absent).
    // (CEU3Graphics ctor passes flagWidth=0x80 in %esi at 0x1c333d6 and
    // texWidth=0x800 in %ecx at 0x1c333e0.) Per-page counts, POT page
    // sizes and grid UVs derive from these parameters.
    // One extra patch fixes an engine bug the square cells hid: in
    // CreateTexturesFromDisc the TextureData row count is computed as
    // POTheight/flagWidth (idiv %r15d at 0x1c49403, correct only when
    // flagWidth==flagHeight). With wide cells that yields 10 rows for a
    // 16-row page and the packing loop writes row 10 out of bounds.
    // Patch the divisor register to flagHeight (%r13d): 41 f7 ff -> 41 f7 fd.
    // Wide cells by default (pre-rendered 192x128 files); DYNFLAGS_WIDE=0
    // restores vanilla square cells.
    {
        const char* wideEnv = getenv("DYNFLAGS_WIDE");
        bool wide = !(wideEnv && strcmp(wideEnv, "0") == 0);
        auto patchByte = [&](uintptr_t addr, unsigned char expect, unsigned char value, const char* what) {
            unsigned char* p = reinterpret_cast<unsigned char*>(addr);
            if (*p != expect) {
                logline("wide flag atlas: %s byte mismatch at 0x%lx (0x%02x), skipped", what, (unsigned long)addr, *p);
                return;
            }
            uintptr_t pageBase = addr & ~uintptr_t(4095);
            if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) return;
            *p = value;
            __builtin___clear_cache((char*)addr, (char*)addr + 1);
            mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
            logline("wide flag atlas: patched %s", what);
        };
        if (wide) {
            patchByte(0x1c333d7, 0x80, 0xc0, "flagWidth 128->192");
            patchByte(0x1c333e2, 0x08, 0x10, "texWidth 2048->4096");
            patchByte(0x1c49405, 0xff, 0xfd, "row-count divisor flagW->flagH");
        }
    }
}

} // namespace dynname
