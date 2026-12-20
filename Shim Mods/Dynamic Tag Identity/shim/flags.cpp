#include "flags.h"
#include "guard.h"
#include "log.h"
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <sys/mman.h>
#include <atomic>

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
    int& rank = *reinterpret_cast<int*>(static_cast<char*>(country) + OFF_COUNTRY_RANK);
    struct RestoreRank {
        int& field;
        int saved;
        ~RestoreRank() { field = saved; }
    } restore{rank, rank};
    rank = ranks_.virtualFlagRank(country, tag, rank);
    HookGuard::Scope guard(HookGuard::inFlagHook);
    return entries_.eval(entry, country);
}

std::string FlagResolver::revolutionaryKeyLocked(void* country, const std::string& tag) {
    ensureLoaded();
    if (!generated_) return {};
    auto pick = revolutionaryPicks_.find(tag);
    const auto now = nowMs();
    if (pick != revolutionaryPicks_.end() && now - pick->second.checkedAt < (uint64_t)config_.throttleMs())
        return pick->second.key;

    std::string key = evaluateFlagEntry(country, tag, "revolutionary_" + tag);
    if (!manifest_.count(key) || !std::ifstream(root_.root() + "/gfx/flags/" + key + ".tga", std::ios::binary))
        key.clear();
    revolutionaryPicks_.insert_or_assign(tag, RevolutionaryPick{key, now});
    return key;
}

bool FlagResolver::hasRevolutionaryOverride(void* country) {
    if (!country || HookGuard::inFlagHook || HookGuard::inHook || !countries_.isRevolutionary(country))
        return false;
    char tag[5]{};
    std::memcpy(tag, static_cast<char*>(country) + OFF_COUNTRY_TAGWORD, 4);
    std::lock_guard<std::mutex> lock(mu_);
    return !revolutionaryKeyLocked(country, tag).empty();
}

// Caller must hold g_mu (see resolveFlag wrapper below).
FlagResolver::ResolvedFlag FlagResolver::resolveLocked(void* texmap, int tagIdx, bool interfaceFlag) {
    runtime_.stub.tex = nullptr;
    runtime_.stub.fake = -1;
    runtime_.stub.packed = 0;
    ResolvedFlag r;
    if (HookGuard::inFlagHook || HookGuard::inHook || tagIdx < 0) return r;
    ensureLoaded();
    if (slots_.capacity() < 8192) slots_.reserve(8192);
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
    char tagbuf[5] = {0, 0, 0, 0, 0};
    memcpy(tagbuf, (char*)country + OFF_COUNTRY_TAGWORD, 4);
    std::string tagStr(tagbuf);

    std::string dynKey;
    if (!revolutionary) dynKey = evaluateFlagEntry(country, tagStr, tagStr);
    else if (interfaceFlag) dynKey = revolutionaryKeyLocked(country, tagStr);
    if (getenv("DYN_RANK_DUMP")) {
        static std::set<std::string> s_dumped;
        if (!s_dumped.count(tagStr)) {
            s_dumped.insert(tagStr);
            logline("rank-dump: %s %d", tagStr.c_str(), *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK));
        }
    }
    // Pre-rendered files first: a variant dynKey loads its own per-def
    // file; the base pick (dynKey empty, == tag, or == the manifest's
    // resolved def for this tag) loads the tag stem file (correct
    // per-stem artwork, e.g. SZO.tga holds scripted SAL art for Saluzzo
    // while SAL.tga holds Salish template art). EU4ctx stems keep their
    // pre-rendered vanilla-art disc files.
    std::string want;
    {
        std::string resolvedDef = manifest_.count(tagStr) ? manifest_[tagStr] : "";
        std::string tsuffix = config_.str("template_suffix", "_template");
        if (resolvedDef.size() > tsuffix.size() &&
            resolvedDef.compare(resolvedDef.size() - tsuffix.size(), tsuffix.size(), tsuffix) == 0)
            resolvedDef = resolvedDef.substr(0, resolvedDef.size() - tsuffix.size());
        if (!dynKey.empty() && dynKey != tagStr && dynKey != resolvedDef) want = dynKey;
        else if (manifest_.count(tagStr)) want = tagStr;
        else if (!dynKey.empty() && dynKey != tagStr) want = dynKey;
    }
    int rank = *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK);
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

// Exception firewall: asm stubs call these from engine frames;
// nothing may throw across this boundary.
extern "C" void* dynflag_getTexture(void* texmap, int tagIdx, uintptr_t caller) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        return rt && rt->flags ? rt->flags->getTexture(texmap, tagIdx, isInterfaceFlagLookup(caller)) : nullptr;
    } catch (...) { return nullptr; }
}
extern "C" uint64_t dynflag_getFlagPacked(void* texmap, int tagIdx, uintptr_t caller) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        return rt && rt->flags ? rt->flags->getFlagPacked(texmap, tagIdx, isInterfaceFlagLookup(caller)) : 0;
    } catch (...) { return 0; }
}
extern "C" bool dynflag_hasFlag(void* texmap, int tagIdx) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        return rt && rt->flags && rt->flags->hasFlag(texmap, tagIdx);
    } catch (...) { return false; }
}
