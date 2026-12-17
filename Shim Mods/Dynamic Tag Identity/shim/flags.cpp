#include "flags.h"
#include "guard.h"
#include "log.h"
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <sys/mman.h>
#include <atomic>


namespace dynname {
extern "C" DynRuntime* dynflag_runtimePtr = nullptr;
// ---- Pre-rendered flags (no runtime composition) -------------------------
// The mod ships only pre-rendered gfx/flags/<stem>.tga files (generated
// offline by tools/build_flag_tgas.py from EU5/EU5-1444 defs). At runtime
// the shim loads the wanted per-def/stem file through the engine texture
// handler (AddTexture + GetTexture, the 566525d route): variant picks
// load gfx/flags/<defkey>.tga, base picks load gfx/flags/<tag>.tga (the
// stem file, whose artwork may differ from the plain defkey file for
// force-template codes -- e.g. SZO loads SZO.tga with scripted SAL art,
// while SAL.tga holds the Salish template art for the disc atlas).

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

// Load a pre-rendered flag file through the engine texture handler
// (cached per file key; failures NOT cached, disc atlas is fallback).
// texmap embedded in CEU3Graphics at +0x32608; handler at graphics+0x458.
void* FlagResolver::getOrCreateCustomTexture(const std::string& fileKey, void* texmap, const std::string& stem) {
    (void)stem;
    if (!texmap || fileKey.empty()) return nullptr;
    std::lock_guard<std::mutex> lock(coaMu_);
    auto it = gpuCache_.find(fileKey);
    if (it != gpuCache_.end()) return it->second;
    void* graphics = (char*)texmap - 0x32608;
    void* handler = *reinterpret_cast<void**>((char*)graphics + 0x458);
    if (!handler) {
        logline("coa-compose: no texture handler for %s (retry later)", fileKey.c_str());
        return nullptr;
    }
    const std::string rel = "gfx/flags/" + fileKey + ".tga";
    int idx = textures_.addTexture(handler, CString(rel), true, true, false, false, false, true, false, 0);
    void* tex = nullptr;
    if (idx >= 0) {
        tex = textures_.getTextureByIndex(handler, idx);
    }
    logline("coa-compose: AddTexture %s -> idx %d tex %p", fileKey.c_str(), idx, tex);
    if (!tex) {
        logline("coa-compose: texture creation failed for %s", fileKey.c_str());
        return nullptr;
    }
    gpuCache_[fileKey] = tex;
    return tex;
}

// Called from hook_NeedsUpdate (before the original runs). Pre-rendered
// flag files were written at load (before the engine enumerated mods),
// so the engine packs them itself; dynamic flags are served by loading
// the pre-rendered per-def file through the texture handler.
void FlagResolver::registerVariants(void* texmap, std::vector<CString>* files) {
    (void)texmap; (void)files;
    ensureLoaded();
}

// Caller must hold g_mu (see resolveFlag wrapper below).
FlagResolver::ResolvedFlag FlagResolver::resolveLocked(void* texmap, int tagIdx) {
    runtime_.stub.tex = nullptr;
    runtime_.stub.fake = -1;
    runtime_.stub.packed = 0;
    ResolvedFlag r;
    if (HookGuard::inFlagHook || HookGuard::inHook || tagIdx < 0) return r;
    ensureLoaded();
    if (slots_.capacity() < 8192) slots_.reserve(8192);
    if ((size_t)tagIdx >= slots_.size()) slots_.resize(tagIdx + 1);
    Slot& slot = slots_[tagIdx];
    uint64_t now = nowMs();
    if (slot.valid && now - slot.lastMs < (uint64_t)config_.throttleMs()) {
        r.fake = slot.fakeIdx; r.tex = slot.custTex; r.key = slot.key;
        r.packed = r.tex ? (1ULL << 63) : 0;
        runtime_.stub.fake = r.fake; runtime_.stub.tex = r.tex;
        runtime_.stub.packed = r.packed;
        return r;
    }
    auto finish = [&](ResolvedFlag rr) {
        slot.key = rr.key; slot.fakeIdx = rr.fake; slot.custTex = rr.tex;
        slot.custKey = rr.tex ? rr.key : std::string();
        slot.valid = true; slot.lastMs = now;
        rr.packed = rr.tex ? (1ULL << 63) : 0;
        runtime_.stub.fake = rr.fake; runtime_.stub.tex = rr.tex;
        runtime_.stub.packed = rr.packed;
        return rr;
    };
    void* country = countries_.countryByIndex(tagIdx, nullptr);
    if (!country) return finish(r);
    char tagbuf[5] = {0, 0, 0, 0, 0};
    memcpy(tagbuf, (char*)country + 0x1c, 4);
    std::string tagStr(tagbuf);

    std::string dynKey;
    const void* entry = entries_.find(config_.str("flag_entry_prefix", "flag_") + tagStr);
    if (entry && !countries_.isRevolutionary(country)) {
        int* rankField = reinterpret_cast<int*>((char*)country + 0x2838);
        int savedRank = *rankField;
        int virtRank = ranks_.virtualFlagRank(country, tagStr, savedRank);
        if (virtRank != savedRank) *rankField = virtRank;
        HookGuard::inFlagHook = true;
        dynKey = entries_.eval(entry, country);
        HookGuard::inFlagHook = false;
        *rankField = savedRank;
    }
    if (getenv("DYN_RANK_DUMP")) {
        static std::set<std::string> s_dumped;
        if (!s_dumped.count(tagStr)) {
            s_dumped.insert(tagStr);
            logline("rank-dump: %s %d", tagStr.c_str(), *reinterpret_cast<int*>((char*)country + 0x2838));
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
    int rank = *reinterpret_cast<int*>((char*)country + 0x2838);
    if (!want.empty() && texmap && !eu4ctxStems_.count(tagStr)) {
        void* tex = getOrCreateCustomTexture(want, texmap, tagStr);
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

FlagResolver::ResolvedFlag FlagResolver::resolveWithLock(void* texmap, int tagIdx) {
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
        for (int i = 0; i < count; ++i) resolveLocked(texmap, i);
        logline("verify-sweep: flags done");
    }
    return resolveLocked(texmap, tagIdx);
}


void* FlagResolver::getTexture(void* texmap, int tagIdx) {
    return resolveWithLock(texmap, tagIdx).tex;
}
uint64_t FlagResolver::getFlagPacked(void* texmap, int tagIdx) {
    return resolveWithLock(texmap, tagIdx).packed;
}
int FlagResolver::resolve(int tagIdx) {
    return resolveWithLock(nullptr, tagIdx).fake;
}

} // namespace dynname

// Exception firewall: asm stubs call these from engine frames;
// nothing may throw across this boundary.
extern "C" void* dynflag_getTexture(void* texmap, int tagIdx) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        return rt && rt->flags ? rt->flags->getTexture(texmap, tagIdx) : nullptr;
    } catch (...) { return nullptr; }
}
extern "C" uint64_t dynflag_getFlagPacked(void* texmap, int tagIdx) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        return rt && rt->flags ? rt->flags->getFlagPacked(texmap, tagIdx) : 0;
    } catch (...) { return 0; }
}
extern "C" int dynflag_resolve(int tagIdx) {
    try {
        dynname::DynRuntime* rt = dynname::dynflag_runtimePtr;
        return rt && rt->flags ? rt->flags->resolve(tagIdx) : -1;
    } catch (...) { return -1; }
}

// Texmap array guards for the stubs' tail-jumps into the engine
// originals. The originals dereference texmap+0x30 (tag->texture
// array, also +0x18 textures / +0x0 has-flag bytes) unconditionally;
// on early frames after load those arrays are not built yet, and a
// custom-flag tag reaches TagIndexToTextureIndex with a null +0x30
// (its GetFlag/GetMatrixDimensions calls short-circuit in our stubs)
// -> SIGSEGV at TagIndexToTextureIndex+0x6. The same stack crashed
// intermittently in December with the array present but its page
// gone (freed/rebuilt mid-frame), so the guards also mincore-probe
// the exact element address before letting the stub tail. Return 0
// (not ok) so the stub serves a safe default for that frame.
static bool pageMapped(const void* addr) {
    unsigned char vec = 0;
    return ::mincore(const_cast<void*>(addr), 1, &vec) == 0;
}
extern "C" int dynflag_arr30Ok(void* texmap, int idx) {
    try {
    if (!texmap || idx < 0 || idx >= 65536) return 0;
    void* arr = *reinterpret_cast<void**>((char*)texmap + 0x30);
    if (!arr) return 0;
    return pageMapped((char*)arr + (size_t)idx * 4) ? 1 : 0;
    } catch (...) { return 0; }
}
extern "C" int dynflag_arr0Ok(void* texmap, int idx) {
    try {
    if (!texmap || idx < 0 || idx >= 65536) return 0;
    void* arr = *reinterpret_cast<void**>(texmap);
    if (!arr) return 0;
    return pageMapped((char*)arr + idx) ? 1 : 0;
    } catch (...) { return 0; }
}
extern "C" int dynflag_tagIndexGuard(void* texmap, int idx) {
    try {
    if (!texmap) return 1;
    void* arr = *reinterpret_cast<void**>((char*)texmap + 0x30);
    int div = *reinterpret_cast<int*>((char*)texmap + 0x58);
    bool mapped = arr && pageMapped((char*)arr + (size_t)(idx < 0 ? 0 : idx) * 4);
    if (!arr || idx < 0 || idx >= 65536 || div == 0 || !mapped) {
        static std::atomic<int> s_logged{0};
        if (s_logged.fetch_add(1) < 100) {
            logline("tagindex-guard block: texmap=%p arr30=%p idx=%d div=%d mapped=%d f34=%d f38=%d",
                    texmap, arr, idx, div, (int)mapped,
                    *reinterpret_cast<int*>((char*)texmap + 0x34),
                    *reinterpret_cast<int*>((char*)texmap + 0x38));
        }
        return 1;
    }
    return 0;
    } catch (...) { return 1; }
}
