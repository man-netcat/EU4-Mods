#include "hooks.h"
#include "log.h"
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>

namespace dynname {

void HookInstaller::applyBytePatches() {
    // Map names: EU4 uppercases them in CGenerateNamesWork::AddNameArea
    // (CString::ToUpper call at ADDR_MapNameToUpperCall on a temp CString). NOP the call
    // so map text keeps the constructed mixed-case name (EU5-style with
    // our Cormorant map font). DYN_MAP_UPPER=1 keeps vanilla behavior.
    {
        const char* keepUpper = getenv("DYN_MAP_UPPER");
        bool skip = keepUpper && strcmp(keepUpper, "1") == 0;
        unsigned char* p = reinterpret_cast<unsigned char*>(ADDR_MapNameToUpperCall);
        static const unsigned char expectCall[] = {0xe8, 0x25, 0xf2, 0x9e, 0x00};
        if (skip) {
            logline("mapname ToUpper patch: disabled by DYN_MAP_UPPER=1");
        } else if (memcmp(p, expectCall, sizeof(expectCall)) != 0) {
            logline("mapname ToUpper patch: call bytes mismatch at 0x1b5dcd4, skipped");
        } else {
            uintptr_t pageBase = ADDR_MapNameToUpperCall & ~uintptr_t(4095);
            if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) == 0) {
                memset(p, 0x90, 5);
                __builtin___clear_cache((char*)p, (char*)p + 5);
                mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
                logline("mapname ToUpper patch: NOPed call in AddNameArea");
            }
        }
    }

    // Wide flag atlas (EU5 3:2 banners): widen CFlagTexturemap cells
    // 128x128 -> 192x128 and atlas page width 2048 -> 4096.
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
        auto patchByte = [&](uintptr_t addr, unsigned char expect, unsigned char value, const char* what) -> bool {
            unsigned char* p = reinterpret_cast<unsigned char*>(addr);
            if (*p != expect) {
                logline("wide flag atlas: %s byte mismatch at 0x%lx (0x%02x), skipped", what, (unsigned long)addr, *p);
                return false;
            }
            uintptr_t pageBase = addr & ~uintptr_t(4095);
            if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) return false;
            *p = value;
            __builtin___clear_cache((char*)addr, (char*)addr + 1);
            mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
            logline("wide flag atlas: patched %s", what);
            return true;
        };
        if (wide) {
            const bool flagWidth = patchByte(ADDR_FlagWidthImm, 0x80, 0xc0, "flagWidth 128->192");
            const bool texWidth = patchByte(ADDR_TexWidthImm, 0x08, 0x10, "texWidth 2048->4096");
            const bool rowDivisor = patchByte(ADDR_FlagRowDivisor, 0xff, 0xfd, "row-count divisor flagW->flagH");
            flags_.setWideAtlasReady(flagWidth && texWidth && rowDivisor);
        }
    }
}

} // namespace dynname
