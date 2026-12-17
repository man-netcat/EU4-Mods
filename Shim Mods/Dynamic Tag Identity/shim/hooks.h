#pragma once
#include "engine_api.h"
#include "flags.h"
#include "names.h"

namespace dynname {
// Engine hook installation: trampoline machinery, GetName/
// GetAdjective hooks, CFlagTexturemap stub hooks, NeedsUpdate hook,
// and the AddNameArea ToUpper NOP + wide-atlas byte patches.
class HookInstaller {
public:
    HookInstaller(DynRuntime& runtime, NameResolver& names, FlagResolver& flags)
        : runtime_(runtime), names_(names), flags_(flags) {}
    void installAll(const char* exe);
private:
    bool installHook(uintptr_t target, void* hookFunc, int stolenLen, void** trampolineOut, unsigned char* page);
    void applyBytePatches();
    static bool rel32Fits(uintptr_t from, uintptr_t to);
    bool allocLowPage();
    DynRuntime& runtime_;
    NameResolver& names_;
    FlagResolver& flags_;
    unsigned char* lowPage_ = nullptr;
};
} // namespace dynname
