#include "rankdata.h"
#include "log.h"
#include <fstream>
#include <sstream>

namespace dynname {
// EU5 setup rank tiers per EU4 tag (tools/setup_ranks.txt, generated from
// EU5-1444 setup 10_countries.txt country_rank fields). Used only for
// bishopric rank texts: EU4's rank field does not distinguish EU5 county
// bishoprics from duchy bishoprics.
void RankData::ensureSetupLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (triedSetup_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/tools/setup_ranks.txt");
    if (!in) return;
    triedSetup_ = true;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream iss(line);
        std::string t; int r;
        if (iss >> t >> r) setupRanks_[t] = r;
    }
}

// EU4 start ranks per tag (tools/eu4_ranks.txt, in-engine dump). Used
// with setup ranks to compute the virtual EU5 rank for flag entry
// evaluation: EU5 rank triggers were authored against EU5 setup
// tiers, but the EU4 rank field starts some tags a tier higher
// (e.g. OLD: EU5 county vs EU4 duchy), which would fire duchy+
// variants at game start. Virtual rank = setup + (live EU4 rank -
// EU4 start rank), clamped 0..3, patched into the rank field only
// for the flag entry evaluation (mirrored in the offline simulator).
void RankData::ensureEu4Loaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (triedEu4_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/tools/eu4_ranks.txt");
    if (!in) return;
    triedEu4_ = true;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream iss(line);
        std::string t; int r;
        if (iss >> t >> r) eu4Ranks_[t] = r;
    }
}

bool RankData::govNameIs(const CString& gn, const char* key) {
    std::lock_guard<std::mutex> lock(mu_);
    auto it = govNameCache_.find(key);
    if (it == govNameCache_.end()) it = govNameCache_.emplace(key, loc_.localized(key)).first;
    return gn == it->second || gn == CString(key);
}

// EU5 tier for name texts. EU5 has a county tier below EU4's duchy: a country
// is on it when EU4's own government-name picker calls it a County (common/
// government_names: an HRE monarchy under 50 development). Every other country
// keeps its EU4 rank. Mirrored by virtual_name_rank() in tools/simulator.py.
int RankData::virtualNameRank(void* country, const std::string& tagStr, int eu4Rank, std::string& govNameOut) {
    const CString* gn = country ? ranks_.getGovernmentName(country) : nullptr;
    if (!gn) return eu4Rank;
    govNameOut = *gn;
    if (getenv("DYN_DEBUG_RANK"))
        logline("rankdebug %s eu4Rank=%d govname=%s", tagStr.c_str(), eu4Rank, gn->c_str());
    return eu4Rank == 1 && govNameIs(*gn, "COUNTY") ? 0 : eu4Rank;
}

int RankData::virtualFlagRank(void* country, const std::string& tagStr, int eu4Rank) {
    ensureSetupLoaded();
    ensureEu4Loaded();
    auto itS = setupRanks_.find(tagStr);
    auto itE = eu4Ranks_.find(tagStr);
    if (itS == setupRanks_.end() || itE == eu4Ranks_.end()) return eu4Rank;
    int v = itS->second + (eu4Rank - itE->second);
    if (itS->second != itE->second && countries_.countryDevelopment(country, config_.religionCount()) > config_.devTierStep()) v += 1;
    if (v < 0) v = 0;
    if (v > 3) v = 3;
    return v;
}


void RankData::ensureExoticLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (exoticTried_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/tools/exotic_govnames.txt");
    if (!in) {
        if (!exoticMissingLogged_) { exoticMissingLogged_ = true; logline("govnames: no exotic_govnames.txt (root=%s)", root.c_str()); }
        return;
    }
    exoticTried_ = true;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (!line.empty()) exoticKeys_.push_back(line);
    }
    logline("govnames: %zu exotic govname keys", exoticKeys_.size());
}
CString RankData::shortName(const CString& name) {
    std::lock_guard<std::mutex> lock(mu_);
    if (!titlesTried_ && !root_.root().empty()) {
        titlesTried_ = true;
        std::ifstream in(root_.root() + "/tools/title_words.txt");
        std::string line;
        while (std::getline(in, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            addTitleWord(titleWords_, line);
        }
        logline("title words: %zu titles", titleWords_.nouns.size());
    }
    return withoutTitle(name, titleWords_);
}
bool RankData::isExoticGovName(const CString& gn) {
    ensureExoticLoaded();
    for (const std::string& key : exoticKeys_) {
        if (govNameIs(gn, key.c_str())) return true;
    }
    return false;
}

} // namespace dynname
