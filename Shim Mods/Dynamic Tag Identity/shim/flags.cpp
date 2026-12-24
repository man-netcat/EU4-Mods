#include "flags.h"
#include "colony_flags.h"
#include "guard.h"
#include "live_rank.h"
#include "log.h"
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>

extern "C" int dynflag_arr0Ok(void* texmap, int idx);
extern "C" int dynflag_arr30Ok(void* texmap, int idx);

namespace dynname {
extern "C" {
DynRuntime* dynflag_runtimePtr = nullptr;
}
// ---- Pre-rendered flags (no runtime composition) -------------------------
// The mod ships only pre-rendered gfx/flags/<stem>.tga files (generated
// offline by tools/build_flag_tgas.py from EU5/EU5-1444 defs). Standalone
// variants load through the engine texture handler on demand. Base picks
// reuse their tag-stem atlas cell when the wide atlas is available.

// Load manifest + EU4ctx list once (runtime lookups only).
void FlagResolver::ensureLoaded() {
    if (generated_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream man(root + "/tools/flag_manifest.txt");
    if (!man) {
        if (!manifestMissingLogged_) { manifestMissingLogged_ = true; logline("coa-compose: no manifest (root=%s)", root.c_str()); }
        return;
    }
    generated_ = true;
    std::string line;
    while (std::getline(man, line)) {
        std::istringstream ss(line);
        std::string stem, defkey;
        if (ss >> stem >> defkey) manifest_[stem] = defkey;
    }
    {
        std::ifstream ex(root + "/tools/eu4ctx_stems.txt");
        std::string s2;
        while (std::getline(ex, s2)) {
            if (!s2.empty() && s2.back() == '\r') s2.pop_back();
            if (!s2.empty()) eu4ctxStems_.insert(s2);
        }
    }
    logline("coa-compose: manifest=%zu eu4ctx=%zu", manifest_.size(), eu4ctxStems_.size());
}

bool FlagResolver::hasAtlasFlag(void* texmap, int tagIdx) const {
    auto original = reinterpret_cast<Fn_HasFlag>(runtime_.stub.origHasFlag);
    return original && dynflag_arr0Ok(texmap, tagIdx) && original(texmap, tagIdx);
}

std::string FlagResolver::evaluateFlagEntry(void* country, const std::string& tag, const std::string& entryName) {
    const void* entry = entries_.find(config_.str("flag_entry_prefix", "flag_") + entryName);
    if (!entry) return {};
    LiveRank rank(country);
    rank.set(ranks_.virtualFlagRank(country, tag, rank.actual()));
    HookGuard::Scope guard(HookGuard::inFlagHook);
    return entries_.eval(entry, country);
}

std::string FlagResolver::flagPath(const std::string& key) const {
    return root_.root() + "/gfx/flags/" + key + ".tga";
}
bool FlagResolver::shipped(const std::string& key) const {
    return manifest_.count(key) && std::ifstream(flagPath(key), std::ios::binary);
}

// The entry's flag, or "" when no text holds or its file is missing.
std::string FlagResolver::pickLocked(std::map<std::string, TimedPick>& picks, void* country, const std::string& tag,
                                     const std::string& entryName) {
    ensureLoaded();
    if (!generated_) return {};
    auto pick = picks.find(tag);
    const auto now = nowMs();
    if (pick != picks.end() && now - pick->second.checkedAt < (uint64_t)config_.throttleMs())
        return pick->second.key;
    std::string key = evaluateFlagEntry(country, tag, entryName);
    if (entryName == "colonial") key = genericColonyKey(country, key);
    if (!shipped(key) && !composed_.count(key)) key.clear();
    picks.insert_or_assign(tag, TimedPick{key, now});
    return key;
}

std::string FlagResolver::revolutionaryKeyLocked(void* country, const std::string& tag) {
    return pickLocked(revolutionaryPicks_, country, tag, "revolutionary_" + tag);
}

// Colonial nations share one entry.
std::string FlagResolver::colonialKeyLocked(void* country, const std::string& tag) {
    return isColonyTag(tag) ? pickLocked(colonialPicks_, country, tag, "colonial") : std::string();
}

// The file with the flag that a country shows now, or "" when EU4 paints it itself.
std::string FlagResolver::plainFlagFile(void* country) {
    const std::string tag = tagString(tagOf(country));
    std::string key;
    if (countries_.isRevolutionary(country)) {
        key = revolutionaryKeyLocked(country, tag);
        return key.empty() ? key : flagPath(key);
    }
    if (countries_.drawsCustomFlag(country, true, false)) return {};
    if (!eu4ctxStems_.count(tag)) key = evaluateFlagEntry(country, tag, tag);
    for (const std::string& file : {key, tag})
        if (shipped(file)) return flagPath(file);
    return root_.find("gfx/flags/" + tag + ".tga"); // a country of another mod
}

// Other keys stay as they are. A region's flag gets its field, from the colony's map
// colour, and (until it breaks away) the overlord's flag in the corner. "" if that fails.
std::string FlagResolver::genericColonyKey(void* country, const std::string& regionFlag) {
    const bool region = regionFlag.rfind(COLONY_REGION_FLAG, 0) == 0;
    if (!region && regionFlag.rfind(COLONY_FREE_FLAG, 0) != 0) return regionFlag;
    const float* color = reinterpret_cast<const float*>(
        static_cast<const char*>(country) + OFF_COUNTRY_COLORS + OFF_COLORS_MAP_RED);
    const std::string background = regionFlag + "_" + fieldForColor(color[0], color[1], color[2]);
    if (!region || !shipped(background)) return region ? std::string() : background;

    const int parent = countries_.colonialParent(country);
    void* overlord = parent < 0 ? nullptr : countries_.countryByIndex(parent, nullptr);
    const std::string corner = overlord ? plainFlagFile(overlord) : std::string();
    const std::string user = root_.writeDir();
    if (corner.empty() || user.empty()) return {};
    const std::string key = background + "__" + std::filesystem::path(corner).stem().string();
    if (composed_.count(key)) return key;

    // The texture handler only reads files that the game's file system knows.
    const std::string folder = "gfx/colony_flags/";
    std::error_code failed;
    std::filesystem::create_directories(user + "/" + folder, failed);
    if (!composeColonyFlag(flagPath(background), corner, user + "/" + folder + key + ".tga")) {
        logline("colony flag %s: could not be made from %s", key.c_str(), corner.c_str());
        return {};
    }
    composed_[key] = folder + key + ".tga";
    return key;
}

bool FlagResolver::hasColonialFlag(void* country) {
    if (!country || HookGuard::inFlagHook || HookGuard::inHook) return false;
    std::lock_guard<std::mutex> lock(mu_);
    return !colonialKeyLocked(country, tagString(tagOf(country))).empty();
}

bool FlagResolver::hasRevolutionaryOverride(void* country) {
    if (!country || HookGuard::inFlagHook || HookGuard::inHook || !countries_.isRevolutionary(country))
        return false;
    std::lock_guard<std::mutex> lock(mu_);
    return !revolutionaryKeyLocked(country, tagString(tagOf(country))).empty();
}

// Caller holds mu_ (see resolveWithLock).
FlagResolver::ResolvedFlag FlagResolver::resolveLocked(void* texmap, int tagIdx, bool interfaceFlag) {
    runtime_.stub.tex = nullptr;
    runtime_.stub.fake = -1;
    runtime_.stub.packed = 0;
    ResolvedFlag r;
    if (HookGuard::inFlagHook || HookGuard::inHook || tagIdx < 0) return r;
    ensureLoaded();
    if ((size_t)tagIdx >= slots_.size()) slots_.resize(tagIdx + 1);
    Slot& slot = slots_[tagIdx];
    void* country = countries_.countryByIndex(tagIdx, nullptr);
    if (!country) return r;
    const bool revolutionary = countries_.isRevolutionary(country);
    uint64_t now = nowMs();
    if (slot.valid && slot.revolutionary == revolutionary && (!revolutionary || slot.interfaceFlag == interfaceFlag) &&
        now - slot.lastMs < (uint64_t)config_.throttleMs()) {
        r.fake = slot.fakeIdx; r.tex = slot.custTex; r.key = slot.key;
        r.packed = r.tex ? (1ULL << 63) : 0;
        runtime_.stub.fake = r.fake; runtime_.stub.tex = r.tex;
        runtime_.stub.packed = r.packed;
        return r;
    }
    auto finish = [&](ResolvedFlag rr) {
        slot.key = rr.key; slot.fakeIdx = rr.fake; slot.custTex = rr.tex;
        slot.custKey = rr.tex ? rr.key : std::string();
        slot.revolutionary = revolutionary;
        slot.interfaceFlag = interfaceFlag;
        slot.valid = true; slot.lastMs = now;
        rr.packed = rr.tex ? (1ULL << 63) : 0;
        runtime_.stub.fake = rr.fake; runtime_.stub.tex = rr.tex;
        runtime_.stub.packed = rr.packed;
        return rr;
    };
    const std::string tagStr = tagString(tagOf(country));
    const int rank = LiveRank(country).actual();

    std::string dynKey;
    if (isColonyTag(tagStr)) dynKey = colonialKeyLocked(country, tagStr);
    else if (!revolutionary) dynKey = evaluateFlagEntry(country, tagStr, tagStr);
    else if (interfaceFlag) dynKey = revolutionaryKeyLocked(country, tagStr);
    if (getenv("DYN_RANK_DUMP")) {
        static std::set<std::string> s_dumped;
        if (!s_dumped.count(tagStr)) {
            s_dumped.insert(tagStr);
            logline("rank-dump: %s %d", tagStr.c_str(), rank);
        }
    }
    // <TAG>.tga holds the country's base arms, so a pick of those arms by
    // their own name is that file too (Saluzzo's SAL is in SZO.tga).
    const auto shipped = manifest_.find(tagStr);
    const bool base = dynKey.empty() || dynKey == tagStr ||
                      (shipped != manifest_.end() && dynKey == shipped->second);
    const std::string want = !base ? dynKey : shipped != manifest_.end() ? tagStr : std::string();
    // The wide disc atlas already holds the tag-stem artwork for base picks.
    // Use the texture handler for variants, or when that atlas cell is missing.
    if (wideAtlasReady_ && want == tagStr && hasAtlasFlag(texmap, tagIdx) && dynflag_arr30Ok(texmap, tagIdx)) {
        if (want != slot.key || slot.custTex)
            logline("flag tag %s -> atlas %s (rank %d)", tagStr.c_str(), want.c_str(), rank);
        r.key = want;
        return finish(r);
    }
    if (!want.empty() && texmap && !eu4ctxStems_.count(tagStr)) {
        void* tex = getOrCreateCustomTexture(want, texmap);
        if (tex) {
            r.tex = tex; r.key = want;
            if (want != slot.key || slot.custTex != tex)
                logline("flag tag %s -> custom %s (rank %d)", tagStr.c_str(), want.c_str(), rank);
            return finish(r);
        }
    }
    // Disc fallback (engine wide atlas of pre-rendered files): used when
    // the handler texture is unavailable (no texmap/handler yet), for
    // EU4ctx stems, and for tags with no manifest entry.
    r.key = dynKey;
    if (!dynKey.empty() && dynKey != tagStr && dynKey != slot.key)
        logline("flag tag %s -> key %s: keeping disc flag (rank %d)", tagStr.c_str(), dynKey.c_str(), rank);
    return finish(r);
}

FlagResolver::ResolvedFlag FlagResolver::resolveWithLock(void* texmap, int tagIdx, bool interfaceFlag) {
    if (HookGuard::inFlagHook || HookGuard::inHook || tagIdx < 0) {
        runtime_.stub.tex = nullptr;
        runtime_.stub.fake = -1;
        runtime_.stub.packed = 0;
        return ResolvedFlag();
    }
    std::lock_guard<std::mutex> lock(mu_);
    if (!swept_ && texmap && getenv("DYN_VERIFY_ALL")) {
        swept_ = true;
        int count = 0;
        (void)countries_.countryByIndex(0, &count);
        logline("verify-sweep: flags for %d tags", count);
        for (int i = 0; i < count; ++i) resolveLocked(texmap, i, interfaceFlag);
        logline("verify-sweep: flags done");
    }
    return resolveLocked(texmap, tagIdx, interfaceFlag);
}


void* FlagResolver::getTexture(void* texmap, int tagIdx, bool interfaceFlag) {
    return resolveWithLock(texmap, tagIdx, interfaceFlag).tex;
}
uint64_t FlagResolver::getFlagPacked(void* texmap, int tagIdx, bool interfaceFlag) {
    return resolveWithLock(texmap, tagIdx, interfaceFlag).packed;
}
bool FlagResolver::hasFlag(void* texmap, int tagIdx) {
    // Existence checks for an atlas-backed tag need no script or GPU work.
    // A mod can supply a dynamic file for a tag without a base flag cell.
    return texmap && (hasAtlasFlag(texmap, tagIdx) || getTexture(texmap, tagIdx));
}

} // namespace dynname

static bool isInterfaceFlagLookup(uintptr_t caller) {
    using namespace dynname;
    return (caller >= ADDR_BitmapFlagAtlasBegin && caller < ADDR_BitmapFlagAtlasEnd) ||
           (caller >= ADDR_ShieldFlagAtlasBegin && caller < ADDR_ShieldFlagAtlasEnd);
}

// The 3D flags on the map only read the atlas: with a texture of its own (UV 0,0,
// one cell) such a flag would show the whole sheet. They get the tag's own cell.
static bool atlasOnly(dynname::DynRuntime* rt, uintptr_t caller) {
    if (caller != dynname::ADDR_MapFlagDimensionsRet && caller != dynname::ADDR_MapFlagUvRet) return false;
    rt->stub.tex = nullptr;
    rt->stub.fake = -1;
    rt->stub.packed = 0;
    return true;
}

// Exception firewall: asm stubs call these from engine frames;
// nothing may throw across this boundary.
extern "C" void* dynflag_getTexture(void* texmap, int tagIdx, uintptr_t caller) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        if (rt && atlasOnly(rt, caller)) return nullptr;
        return rt && rt->flags ? rt->flags->getTexture(texmap, tagIdx, isInterfaceFlagLookup(caller)) : nullptr;
    } catch (...) { return nullptr; }
}
extern "C" uint64_t dynflag_getFlagPacked(void* texmap, int tagIdx, uintptr_t caller) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        if (rt && atlasOnly(rt, caller)) return 0;
        return rt && rt->flags ? rt->flags->getFlagPacked(texmap, tagIdx, isInterfaceFlagLookup(caller)) : 0;
    } catch (...) { return 0; }
}
extern "C" bool dynflag_hasFlag(void* texmap, int tagIdx) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        return rt && rt->flags && rt->flags->hasFlag(texmap, tagIdx);
    } catch (...) { return false; }
}
