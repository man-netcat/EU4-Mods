#pragma once
#include "modroot.h"
#include "types.h"
#include <map>
#include <mutex>
#include <string>

namespace dynname {
// tools/shim_config.txt tunables + entry-name conventions.
// Defaults match the shipped config file and apply until it loads.
class ShimConfig {
public:
    explicit ShimConfig(ModRootProvider& root) : root_(root) {}
    void ensureLoaded();
    int throttleMs() { ensureLoaded(); return throttleMs_; }
    int devTierStep() { ensureLoaded(); return devTierStep_; }
    int religionCount() { ensureLoaded(); return religionCount_; }
    int mapPlainBelow() { ensureLoaded(); return mapPlainBelow_; }
    double mapMinScale() { ensureLoaded(); return mapMinScale_; }
    std::string str(const char* key, const char* dflt);
private:
    ModRootProvider& root_;
    bool loaded_ = false;
    bool missingLogged_ = false;
    std::mutex mu_;
    std::map<std::string, std::string> values_;
    int throttleMs_ = 200;
    int devTierStep_ = 100;
    int religionCount_ = 63;
    int mapPlainBelow_ = 2;
    double mapMinScale_ = 0.22;
};

// tools/rank_floors.txt adjudicated per-tag rank floors.
class RankFloors {
public:
    explicit RankFloors(ModRootProvider& root) : root_(root) {}
    void ensureLoaded();
    int floorFor(const std::string& tag);
private:
    ModRootProvider& root_;
    bool tried_ = false;
    std::map<std::string, int> floors_;
    std::mutex mu_;
};
} // namespace dynname
