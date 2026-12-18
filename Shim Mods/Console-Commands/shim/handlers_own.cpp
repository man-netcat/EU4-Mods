#include "context.h"
#include "handlers.h"
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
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

static bool parseAreas(const std::string& path,
                       std::map<std::string, std::vector<int>>& out) {
    std::string raw = readWholeFile(path);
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

static bool parseRegions(const std::string& path,
                         std::map<std::string, std::vector<std::string>>& out) {
    std::string raw = readWholeFile(path);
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

bool OwnHandler::loadData() {
    if (loaded_) return true;
    CString aloc = ctx_.engine.vfs.vfsGetLoc2(CString("map/area.txt"));
    CString rloc = ctx_.engine.vfs.vfsGetLoc2(CString("map/region.txt"));
    if (aloc.empty() || rloc.empty()) return false;
    if (!parseAreas(std::string(aloc.c_str()), areas_)) return false;
    parseRegions(std::string(rloc.c_str()), regions_);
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

    void* gs = *reinterpret_cast<void**>(ADDR_GameStateInst);
    if (!gs) return fail("No game running");
    void** begin = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_BEGIN);
    void** end = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_END);
    int count = begin && end ? (int)(end - begin) : 0;
    char* provBase = *reinterpret_cast<char**>((char*)gs + OFF_GS_PROVBASE);
    if (!provBase || count <= 0) return fail("No game running");
    const void* datePtr = (const char*)gs + OFF_GS_DATE;

    alignas(8) unsigned char params[32] = {};
    *reinterpret_cast<uint32_t*>(params) = 0x010101u;

    int n = 0;
    for (int pid : pids) {
        if (pid <= 0 || pid >= count) continue;
        void* prov = provBase + (size_t)pid * PROVINCE_STRIDE;
        ctx_.engine.province.conquer(prov, tr.word, datePtr, label_, true, params);
        if (core_) ctx_.engine.province.addAsCore(prov, tr.word, datePtr, false);
        n++;
    }
    res.ok = true;
    res.msg = std::string(core_ ? "Took cores on " : "Took ") + std::to_string(n) +
              " provinces in " + std::string(args[0].c_str());
    logline("%s: country tr.idx %d, %d provinces in %s (core=%d, region=%d)",
            label_, (int)tr.idx, n, args[0].c_str(), core_ ? 1 : 0, region_ ? 1 : 0);
    return res;
}

} // namespace consolecmd
