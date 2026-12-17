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
// Dynamic flag selection: flag_<TAG> defined-text entry evaluated
// live at the virtual rank, served from pre-rendered per-def TGA
// files through the engine texture handler (disc atlas fallback).
class FlagResolver {
public:
    FlagResolver(const CountryApi& countries, const TextureApi& textures, IEntryEvaluator& entries,
                 ShimConfig& config, RankData& ranks, ModRootProvider& root, std::mutex& mu)
        : countries_(countries), textures_(textures), entries_(entries), config_(config), ranks_(ranks),
          root_(root), mu_(mu) {}
    void* getTexture(void* texmap, int tagIdx);
    uint64_t getFlagPacked(void* texmap, int tagIdx);
    int resolve(int tagIdx);
    void registerVariants(void* texmap, std::vector<CString>* files);
private:
    struct Slot {
        std::string key;
        int fakeIdx = -1;
        void* custTex = nullptr;
        std::string custKey;
        uint64_t lastMs = 0;
        bool valid = false;
    };
    struct ResolvedFlag {
        int fake = -1;
        void* tex = nullptr;
        std::string key;
    };
    void ensureLoaded();
    void* getOrCreateCustomTexture(const std::string& fileKey, void* texmap, const std::string& stem = "");
    ResolvedFlag resolveLocked(void* texmap, int tagIdx);
    ResolvedFlag resolveWithLock(void* texmap, int tagIdx);
    const CountryApi& countries_;
    const TextureApi& textures_;
    IEntryEvaluator& entries_;
    ShimConfig& config_;
    RankData& ranks_;
    ModRootProvider& root_;
    std::mutex& mu_;
    std::mutex coaMu_;
    bool generated_ = false;
    bool swept_ = false;
    std::map<std::string, std::string> manifest_;
    std::map<std::string, void*> gpuCache_;
    std::set<std::string> eu4ctxStems_;
    std::vector<Slot> slots_;
    std::map<std::string, int> variantRegistry_;
};
void setFlagResolverInstance(FlagResolver* r);
} // namespace dynname
