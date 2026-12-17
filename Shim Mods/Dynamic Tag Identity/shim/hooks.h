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
    HookInstaller(NameResolver& names, FlagResolver& flags)
        : names_(names), flags_(flags) {}
    void installAll(const char* exe);
private:
    bool installHook(uintptr_t target, void* hookFunc, int stolenLen, void** trampolineOut, unsigned char* page);
    bool allocLowPage();
    NameResolver& names_;
    FlagResolver& flags_;
    unsigned char* lowPage_ = nullptr;
};
} // namespace dynname
