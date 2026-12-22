#include "rankdata.h"
#include "log.h"
#include <cctype>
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

// Virtual EU5 rank for name rank texts. County-ness is decided by
// EU4's OWN government-name selection, asked directly in-game: the
// engine picks a definition by its triggers in
// common/government_names/01_government_names.txt (hre_county:
// monarchy_mechanic + is_part_of_hre + NOT total_development = 50) and
// returns the rank loc key for the country's current EU4 rank. If that
// key is COUNTY, the virtual rank demotes to EU5 county (0) so EU5
// county flavour titles fire; otherwise the EU4 rank passes through.
// Mirrored in the offline simulator (audit_strings.simulate_name via
// eu4_govname_key, which replays the same picker over EU4 ctx data).
int RankData::virtualNameRank(void* country, const std::string& tagStr, int eu4Rank, std::string& govNameOut) {
    if (!country) return eu4Rank;
    // Ask the engine directly, for every title: CCountry::
    // GetGovernmentName evaluates EU4's government_names triggers
    // (hre_county, feudal defaults, culture/gov-specific defs) for the
    // country's current rank and returns the LOCALIZED title string
    // ("County", "Duchy", "Kingdom", ...). County-tier key at EU4
    // rank 1 demotes to EU5 county (0); KINGDOM/EMPIRE keys confirm
    // tiers 2/3; everything else passes the EU4 rank through.
    const CString* gn = ranks_.getGovernmentName(country);
    if (!gn) return eu4Rank;
    govNameOut = *gn;
    if (getenv("DYN_DEBUG_RANK"))
        logline("rankdebug %s eu4Rank=%d govname=%s", tagStr.c_str(), eu4Rank, gn->c_str());
    // County tier is EU4's hre_county trigger (dev < 50 inside it):
    // engine govname COUNTY at EU4 rank 1 -> virtual EU5 county (0).
    // Comparisons go through govNameIs (engine-localized govname keys).
    if (eu4Rank == 1 && govNameIs(*gn, "COUNTY")) return 0;
    if (govNameIs(*gn, "KINGDOM")) return 2;
    if (govNameIs(*gn, "EMPIRE")) return 3;
    return eu4Rank;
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
bool titleTakesPrefix(const CString& prefix, const CString& title) {
    if (title.find(' ') != std::string::npos) return false;
    const size_t root = 5;
    if (prefix.size() < root || title.size() < root) return true;
    for (size_t i = 0; i < root; i++)
        if (tolower((unsigned char)prefix[i]) != tolower((unsigned char)title[i])) return true;
    return false;
}

bool RankData::isExoticGovName(const CString& gn) {
    ensureExoticLoaded();
    for (const std::string& key : exoticKeys_) {
        if (govNameIs(gn, key.c_str())) return true;
    }
    return false;
}

} // namespace dynname
