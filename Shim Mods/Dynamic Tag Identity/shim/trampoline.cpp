#include "hooks.h"
#include "log.h"
#include <cstring>
#include <limits.h>
#include <sys/mman.h>

namespace dynname {

bool HookInstaller::rel32Fits(uintptr_t from, uintptr_t to) {
    int64_t d = (int64_t)to - (int64_t)(from + 5);
    return d >= INT32_MIN && d <= INT32_MAX;
}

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



} // namespace dynname
