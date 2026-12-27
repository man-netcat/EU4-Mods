#pragma once
#include "engine_api.h"
#include "flags.h"
#include "names.h"
#include <vector>

namespace dynname {
using Bytes = std::vector<unsigned char>;

// An engine function to redirect. `prologue` is what must stand at `target`:
// whole instructions, at least 5 bytes, that can run from another address.
struct HookSpec {
    const char* name; // as in the binary's symbol table
    uintptr_t target;
    Bytes prologue;
    void* hook;
    void** original;
};
// Code bytes to replace in place.
struct BytePatch {
    const char* name;
    uintptr_t address;
    Bytes expected, replacement;
};

// Everything the shim changes in the game's code. tests/test_main.cpp checks
// these tables against the real binary.
std::vector<HookSpec> nameHooks();
std::vector<HookSpec> flagHooks(FlagStubState& stub);
HookSpec interfaceFlagHook();
HookSpec colonialFlagHook();
BytePatch colonialTextFlagPatch();
BytePatch mapNameCasePatch();
std::vector<BytePatch> badboyListPatches();
BytePatch textFlagGapPatch();
std::vector<BytePatch> wideFlagAtlasPatches();

// Writes hooks and patches. Each one happens completely or not at all, and
// only over the bytes it expects.
class CodeWriter {
public:
    bool install(const HookSpec& hook);
    // All patches of the group, or none of them.
    static bool apply(const std::vector<BytePatch>& patches);
private:
    unsigned char* nextTrampoline();
    static bool write(uintptr_t address, const Bytes& bytes);
    unsigned char* page_ = nullptr;
    size_t used_ = 0;
};

void installAll(const char* exe, DynRuntime& runtime, NameResolver& names, FlagResolver& flags);
} // namespace dynname
