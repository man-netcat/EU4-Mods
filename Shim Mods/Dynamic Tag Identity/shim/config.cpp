#include "config.h"
#include "log.h"
#include <cstdlib>
#include <fstream>
#include <sstream>

namespace dynname {
void ShimConfig::ensureLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (loaded_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/tools/shim_config.txt");
    if (!in) {
        if (!missingLogged_) { missingLogged_ = true; logline("shim-config: no tools/shim_config.txt (built-in defaults)"); }
        return;
    }
    loaded_ = true;
    auto trim = [](const std::string& s) {
        size_t a = s.find_first_not_of(" \t");
        if (a == std::string::npos) return std::string();
        size_t b = s.find_last_not_of(" \t");
        return s.substr(a, b - a + 1);
    };
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        size_t hash = line.find('#');
        if (hash != std::string::npos) line = line.substr(0, hash);
        size_t eq = line.find('=');
        if (eq == std::string::npos) continue;
        values_[trim(line.substr(0, eq))] = trim(line.substr(eq + 1));
    }
    auto cfgInt = [this](const char* k, int d) {
        auto it = values_.find(k);
        return it == values_.end() ? d : atoi(it->second.c_str());
    };
    throttleMs_ = cfgInt("throttle_ms", throttleMs_);
    devTierStep_ = cfgInt("dev_tier_step", devTierStep_);
    religionCount_ = cfgInt("religion_count", religionCount_);
    mapPlainBelow_ = cfgInt("map_plain_below_rank", mapPlainBelow_);
    { auto it = values_.find("map_min_scale");
      if (it != values_.end()) mapMinScale_ = atof(it->second.c_str()); }
    logline("shim-config: %zu keys loaded", values_.size());
}
std::string ShimConfig::str(const char* key, const char* dflt) {
    ensureLoaded();
    auto it = values_.find(key);
    return it == values_.end() ? std::string(dflt) : it->second;
}
void RankFloors::ensureLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (tried_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/tools/rank_floors.txt");
    if (!in) return;
    tried_ = true;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (!line.empty() && line[0] == '#') continue;
        std::istringstream iss(line);
        std::string t; int f;
        if (iss >> t >> f) floors_[t] = f;
    }
}
int RankFloors::floorFor(const std::string& tag) {
    ensureLoaded();
    auto it = floors_.find(tag);
    return it == floors_.end() ? 0 : it->second;
}
} // namespace dynname
