#pragma once
#include "blocks.h"
#include "config.h"
#include "engine_api.h"
#include "locdb.h"
#include "modroot.h"
#include "types.h"
#include <map>
#include <mutex>
#include <string>
#include <vector>

namespace dynname {
// EU5 setup ranks + EU4 start ranks (tools/setup_ranks.txt,
// tools/eu4_ranks.txt): virtual-rank translation between the EU5
// tier a text was authored for and the EU4 rank field.
class RankData {
public:
    RankData(const RankApi& ranks, const CountryApi& countries, ShimConfig& config,
             ModRootProvider& root, ILocDb& loc)
        : ranks_(ranks), countries_(countries), config_(config), root_(root), loc_(loc) {}
    int virtualNameRank(void* country, const std::string& tag, int eu4Rank, std::string& govNameOut);
    int virtualFlagRank(void* country, const std::string& tag, int eu4Rank);
    bool govNameIs(const CString& gn, const char* key);
    bool isExoticGovName(const CString& gn);
    // See withoutTitle (blocks.h).
    CString shortName(const CString& name);
private:
    void ensureSetupLoaded();
    void ensureExoticLoaded();
    void ensureEu4Loaded();
    const RankApi& ranks_;
    const CountryApi& countries_;
    ShimConfig& config_;
    ModRootProvider& root_;
    ILocDb& loc_;
    std::map<std::string, int> setupRanks_, eu4Ranks_;
    bool triedSetup_ = false, triedEu4_ = false;
    std::map<std::string, CString> govNameCache_;
    std::vector<std::string> exoticKeys_;
    bool exoticTried_ = false;
    std::mutex mu_;
    bool exoticMissingLogged_ = false;
    TitleWords titleWords_;
    bool titlesTried_ = false;
};
} // namespace dynname
