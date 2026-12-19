#include "context.h"
#include "handlers.h"
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <unistd.h>
#include <vector>

namespace consolecmd {
// ---- own_area / own_region / own_core_area / own_core_region ----
// Give the target country every province in an area (map/area.txt) or
// region (map/region.txt), optionally adding cores. Ownership uses
// the vanilla own_core procedure (OnExecute_OwnCore): 
// CProvince::Conquer(tag, date, reason, true, params{0x010101}) per
// province, then CProvince::AddAsCore(tag, date, false) for cores.

static std::string readWholeFile(const std::string& path) {
    std::ifstream in(path);
    if (!in) return "";
    std::stringstream ss;
    ss << in.rdbuf();
    return ss.str();
}

static std::vector<std::string> tokenize(const std::string& s) {
    std::vector<std::string> out;
    size_t i = 0;
    while (i < s.size()) {
        char c = s[i];
        if (c == '#') { while (i < s.size() && s[i] != '\n') i++; continue; }
        if (isspace((unsigned char)c)) { i++; continue; }
        if (c == '{' || c == '}' || c == '=') { out.emplace_back(1, c); i++; continue; }
        size_t st = i;
        while (i < s.size() && (isalnum((unsigned char)s[i]) || s[i] == '_' || s[i] == '.')) i++;
        if (i == st) { i++; continue; }
        out.push_back(s.substr(st, i - st));
    }
    return out;
}

static bool parseAreas(const std::string& raw,
                       std::map<std::string, std::vector<int>>& out) {
    if (raw.empty()) return false;
    auto toks = tokenize(raw);
    size_t i = 0;
    while (i + 2 < toks.size()) {
        std::string name = toks[i];
        if (toks[i + 1] != "=" || toks[i + 2] != "{") { i++; continue; }
        i += 3;
        std::vector<int> ids;
        while (i < toks.size() && toks[i] != "}") {
            if (!toks[i].empty() && isdigit((unsigned char)toks[i][0]))
                ids.push_back(atoi(toks[i].c_str()));
            i++;
        }
        if (i < toks.size()) i++;
        if (!ids.empty()) out[toLowerStr(name)] = ids;
    }
    return !out.empty();
}

static bool parseRegions(const std::string& raw,
                         std::map<std::string, std::vector<std::string>>& out) {
    if (raw.empty()) return false;
    auto toks = tokenize(raw);
    size_t i = 0;
    while (i + 2 < toks.size()) {
        std::string name = toks[i];
        if (toks[i + 1] != "=" || toks[i + 2] != "{") { i++; continue; }
        i += 3;
        std::vector<std::string> areas;
        int depth = 1;
        while (i < toks.size() && depth > 0) {
            if (toks[i] == "areas") {
                i++;
                if (i < toks.size() && toks[i] == "=") i++;
                if (i < toks.size() && toks[i] == "{") {
                    i++;
                    while (i < toks.size() && toks[i] != "}") {
                        areas.push_back(toLowerStr(toks[i]));
                        i++;
                    }
                    if (i < toks.size()) i++;
                }
                continue;
            }
            if (toks[i] == "{") depth++;
            else if (toks[i] == "}") depth--;
            i++;
        }
        if (!areas.empty()) out[toLowerStr(name)] = areas;
    }
    return !out.empty();
}

static std::string exeDirOf() {
    char buf[1024];
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (n <= 0) return "";
    buf[n] = 0;
    std::string p(buf);
    auto slash = p.rfind('/');
    return slash == std::string::npos ? std::string() : p.substr(0, slash);
}

static std::string readFirstOf(const std::vector<std::string>& paths) {
    for (auto& p : paths) {
        if (p.empty()) continue;
        std::string raw = readWholeFile(p);
        if (!raw.empty()) return raw;
    }
    return "";
}

bool OwnHandler::loadData() {
    if (loaded_) return true;
    CString aloc = ctx_.engine.vfs.vfsGetLoc2(CString("map/area.txt"));
    CString rloc = ctx_.engine.vfs.vfsGetLoc2(CString("map/region.txt"));
    std::string ed = exeDirOf();
    std::vector<std::string> acands, rcands;
    if (!aloc.empty()) {
        acands.push_back(std::string(aloc.c_str()));
        acands.push_back(std::string(aloc.c_str()) + "/map/area.txt");
    }
    if (!rloc.empty()) {
        rcands.push_back(std::string(rloc.c_str()));
        rcands.push_back(std::string(rloc.c_str()) + "/map/region.txt");
    }
    if (!ed.empty()) {
        acands.push_back(ed + "/map/area.txt");
        rcands.push_back(ed + "/map/region.txt");
    }
    acands.push_back("map/area.txt");
    rcands.push_back("map/region.txt");
    logline("own-commands: area loc='%s' region loc='%s' exeDir='%s'",
            aloc.c_str(), rloc.c_str(), ed.c_str());
    std::string araw = readFirstOf(acands);
    std::string rraw = readFirstOf(rcands);
    logline("own-commands: area bytes=%zu region bytes=%zu", araw.size(), rraw.size());
    if (!parseAreas(araw, areas_)) return false;
    parseRegions(rraw, regions_);
    loaded_ = true;
    logline("own-commands: loaded %zu areas, %zu regions", areas_.size(), regions_.size());
    return true;
}

CmdResult OwnHandler::execute(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ctx_.registry.ensureApplied(ctx_.config);
    std::string usage = std::string("Usage: ") + label_ + (region_ ? " <region> [tag]" : " <area> [tag]");
    if (args.empty()) return fail(usage);
    if (!loadData()) return fail("Area data not ready");

    std::string name = toLowerStr(args[0].c_str());
    std::vector<int> pids;
    if (region_) {
        auto rit = regions_.find(name);
        if (rit == regions_.end()) return fail("Unknown region: " + std::string(args[0].c_str()));
        for (auto& an : rit->second) {
            auto ait = areas_.find(an);
            if (ait != areas_.end()) pids.insert(pids.end(), ait->second.begin(), ait->second.end());
        }
    } else {
        auto ait = areas_.find(name);
        if (ait == areas_.end()) return fail("Unknown area: " + std::string(args[0].c_str()));
        pids = ait->second;
    }
    if (pids.empty()) return fail("Unknown area/region: " + std::string(args[0].c_str()));

    auto tr = ctx_.engine.country.resolveTagCountry(args, 1);
    if (!tr.country) return fail("Unknown country");

    void* gs = ctx_.engine.province.gameState();
    if (!gs) return fail("No game running");
    void** begin = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_BEGIN);
    void** end = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_END);
    int count = begin && end ? (int)(end - begin) : 0;
    char* provBase = *reinterpret_cast<char**>((char*)gs + OFF_GS_PROVBASE);
    if (!provBase || count <= 0) return fail("No game running");
    const void* datePtr = (const char*)gs + OFF_GS_DATE;

    alignas(8) unsigned char params[32] = {};
    *reinterpret_cast<uint32_t*>(params) = 0x010101u;

    // Resolve a province id to its CProvince object through the
    // engine's own province pointer vector (GS+0x1c60 begin[]), the
    // same array the engine uses for id lookups — never assume the
    // object-array stride indexing matches the id. The resolved
    // object's id field (+0x1c, CProvince::GetProvinceID) must equal
    // the requested id; a mismatch means the mapping is off and the
    // take would hit the wrong province, so it is logged and skipped.
    auto resolveProvince = [&](int pid) -> void* {
        if (pid <= 0 || pid >= count || !begin) return nullptr;
        void* p = begin[pid];
        if (!p) return nullptr;
        int objId = *reinterpret_cast<int*>((char*)p + 0x1c);
        if (objId != pid) {
            logline("%s: pid %d resolved object id %d (vector mapping off)", label_, pid, objId);
            return nullptr;
        }
        return p;
    };

    int n = 0, mismatches = 0;
    for (int pid : pids) {
        void* prov = resolveProvince(pid);
        if (!prov) { mismatches++; continue; }
        int16_t ownerBefore = *reinterpret_cast<int16_t*>((char*)prov + 0x44c);
        ctx_.engine.province.conquer(prov, tr.word, datePtr, label_, true, params);
        // Conquer transfers ownership only; enemy-occupied provinces keep
        // their old controller (map shows controller colour). A bulk take
        // must transfer control too, like the vanilla `control` command.
        ctx_.engine.province.setController(prov, tr.word, datePtr, false, label_);
        if (core_) ctx_.engine.province.addAsCore(prov, tr.word, datePtr, false);
        int16_t ownerAfter = *reinterpret_cast<int16_t*>((char*)prov + 0x44c);
        if (ownerAfter != tr.idx)
            logline("%s: pid %d owner %d->%d target %d (take FAILED)", label_, pid,
                    (int)ownerBefore, (int)ownerAfter, (int)tr.idx);
        n++;
    }
    // Vanilla own_core finishes with RefreshKnowledge on the target
    // country; without it the taken provinces stay stale in the
    // target's knowledge (map colours/fog do not update).
    if (tr.country) ctx_.engine.province.refreshKnowledge(tr.country, label_);

    // Post-scan via the same pointer vector: every requested id must
    // now be owned by the target, and no other province may have
    // changed owner to the target as a side effect.
    {
        std::string missingList, extraList;
        int ownedCount = 0;
        for (int pid = 1; pid < count; pid++) {
            void* p = begin ? begin[pid] : nullptr;
            if (!p) continue;
            int objId = *reinterpret_cast<int*>((char*)p + 0x1c);
            if (objId != pid) continue; // vector slot not id-keyed; skip
            int16_t ow = *reinterpret_cast<int16_t*>((char*)p + 0x44c);
            bool wanted = std::find(pids.begin(), pids.end(), pid) != pids.end();
            if (ow == tr.idx) {
                ownedCount++;
                if (!wanted)
                    extraList += (extraList.empty() ? "" : ",") + std::to_string(pid);
            } else if (wanted) {
                missingList += (missingList.empty() ? "" : ",") + std::to_string(pid);
            }
        }
        logline("%s: post-scan target idx=%d owned-total=%d missing=[%s] extra-owned=[%s]",
                label_, (int)tr.idx, ownedCount, missingList.c_str(), extraList.c_str());
    }
    res.ok = true;
    res.msg = std::string(core_ ? "Took cores on " : "Took ") + std::to_string(n) +
              " provinces in " + std::string(args[0].c_str());
    logline("%s: country tr.idx %d, %d provinces in %s (core=%d, region=%d, id-mismatches=%d, count=%d)",
            label_, (int)tr.idx, n, args[0].c_str(), core_ ? 1 : 0, region_ ? 1 : 0, mismatches, count);
    return res;
}

} // namespace consolecmd
