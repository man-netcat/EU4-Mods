#pragma once
#include "config.h"
#include "engine_api.h"
#include "entries.h"
#include "modroot.h"
#include "rankdata.h"
#include "types.h"
#include <cstdint>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <vector>

namespace dynname {
// Stub-visible flag state (written by FlagResolver under its lock,
// read by stubs.S). Layout is ABI for the asm stubs: DynRuntime is
// { FlagResolver* flags; FlagStubState stub; } so from the runtime
// base: tex@+8, fake@+16, packed@+24, origGetFlag@+32,
// origTagIndexToTextureIndex@+40, origGetMatrixDimensions@+48,
// origGetTexture@+56, origHasFlag@+64. Keep in sync with stubs.S.
struct FlagStubState {
    void* tex = nullptr;
    int fake = -1;
    uint64_t packed = 0;
    void* origGetFlag = nullptr;
    void* origTagIndexToTextureIndex = nullptr;
    void* origGetMatrixDimensions = nullptr;
    void* origGetTexture = nullptr;
    void* origHasFlag = nullptr;
};
class FlagResolver;
struct DynRuntime {
    FlagResolver* flags = nullptr;
    FlagStubState stub;
};
// Set-once handle for the asm stubs; assigned by the composition
// root during preload init, never reassigned afterwards.
extern "C" DynRuntime* dynflag_runtimePtr;

// Dynamic flag selection: flag_<TAG> defined-text entry evaluated
// live at the virtual rank, served from pre-rendered per-def TGA
// files through the engine texture handler (disc atlas fallback).
class FlagResolver {
public:
    FlagResolver(DynRuntime& runtime, const CountryApi& countries, const TextureApi& textures,
                 IEntryEvaluator& entries, ShimConfig& config, RankData& ranks, ModRootProvider& root)
        : runtime_(runtime), countries_(countries), textures_(textures), entries_(entries),
          config_(config), ranks_(ranks), root_(root) {}
    void* getTexture(void* texmap, int tagIdx, bool interfaceFlag = false);
    uint64_t getFlagPacked(void* texmap, int tagIdx, bool interfaceFlag = false);
    bool hasFlag(void* texmap, int tagIdx);
    bool hasRevolutionaryOverride(void* country);
    bool hasColonialFlag(void* country);
    void setWideAtlasReady(bool ready) { wideAtlasReady_ = ready; }
private:
    struct Slot {
        std::string key;
        int fakeIdx = -1;
        void* custTex = nullptr;
        std::string custKey;
        uint64_t lastMs = 0;
        bool valid = false;
        bool revolutionary = false;
        bool interfaceFlag = false;
    };
    struct ResolvedFlag {
        int fake = -1;
        void* tex = nullptr;
        std::string key;
        uint64_t packed = 0; // snapshot for stubs (sign bit set = custom tex)
    };
    void ensureLoaded();
    std::string evaluateFlagEntry(void* country, const std::string& tag, const std::string& entryName);
    std::string revolutionaryKeyLocked(void* country, const std::string& tag);
    std::string colonialKeyLocked(void* country, const std::string& tag);
    std::string genericColonyKey(void* country, const std::string& regionFlag);
    std::string plainFlagFile(void* country);
    std::string flagPath(const std::string& key) const;
    bool hasAtlasFlag(void* texmap, int tagIdx) const;
    void* getOrCreateCustomTexture(const std::string& fileKey, void* texmap);
    ResolvedFlag resolveLocked(void* texmap, int tagIdx, bool interfaceFlag);
    ResolvedFlag resolveWithLock(void* texmap, int tagIdx, bool interfaceFlag);
    DynRuntime& runtime_;
    const CountryApi& countries_;
    const TextureApi& textures_;
    IEntryEvaluator& entries_;
    ShimConfig& config_;
    RankData& ranks_;
    ModRootProvider& root_;
    std::mutex mu_;
    std::mutex coaMu_;
    bool generated_ = false;
    bool manifestMissingLogged_ = false;
    bool swept_ = false;
    bool wideAtlasReady_ = false;
    std::map<std::string, std::string> manifest_;
    std::map<std::string, void*> gpuCache_;
    std::map<std::string, std::string> composed_; // colony flags made in this session: key -> file for the VFS
    std::set<std::string> eu4ctxStems_;
    bool shipped(const std::string& key) const;
    struct TimedPick {
        std::string key;
        uint64_t checkedAt;
    };
    std::string pickLocked(std::map<std::string, TimedPick>& picks, void* country, const std::string& tag,
                           const std::string& entryName);
    std::map<std::string, TimedPick> revolutionaryPicks_, colonialPicks_;
    std::vector<Slot> slots_;
};
} // namespace dynname
