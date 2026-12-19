// Native unit tests for the Console Commands shim. Hand-rolled
// harness (zero deps). Run via ../test.sh from the shim dir
// (fake VFS root ".." resolves to the mod dir).
#include "context.h"
#include "command_table.h"
#include "common.h"
#include "console_config.h"
#include "handlers.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <vector>

static int g_pass = 0, g_fail = 0;
#define CHECK(cond) do { if (cond) { ++g_pass; } else { ++g_fail; \
    std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); } } while (0)

using namespace consolecmd;

// Storage for the set-once runtime pointer (the composition root
// TU that normally defines it is not linked into this test).
namespace consolecmd { ConsoleContext* g_ctx = nullptr; }

static CString fakeVfsLoc(const CString& file) {
    (void)file;
    return CString("../console_commands.txt"); // dir part ".." = mod root (VFS strips tools/)
}

static void testConfig() {
    VfsApi vfs; vfs.vfsGetLoc2 = &fakeVfsLoc;
    ConsoleConfig cfg(vfs);
    CHECK(cfg.loaded() == false);
    // name()/desc() must NOT load (called from preload init before
    // the engine VFS is ready): defaults until first execution-time load.
    const char* nm = cfg.name("change_rank", "fallback_name");
    CHECK(std::string(nm) == "fallback_name");
    CHECK(cfg.loaded() == false);
    // govAliasFor triggers the lazy load (execution-time path).
    std::string alias;
    cfg.govAliasFor("native_council", alias);
    CHECK(cfg.loaded());
    CHECK(std::string(cfg.name("no_such_command_xyz", "fallback_name")) == "fallback_name");
    const char* ds = cfg.desc("change_rank", "fallback_desc");
    CHECK(ds != nullptr && std::string(ds).find("rank") != std::string::npos);
    CHECK(cfg.govAliasFor("native_council", alias));
    CHECK(alias == "native");
    CHECK(!cfg.govAliasFor("no_such_alias_xyz", alias));
}

static void testStringHelpers() {
    CHECK(toLowerStr("AbC_XyZ") == "abc_xyz");
    CHECK(toLowerStr("") == "");
    CHECK(allDigits("12345"));
    CHECK(!allDigits("12a45"));
    CHECK(!allDigits(""));
    CHECK(!allDigits("-1"));
}

static void testRegistryDispatch() {
    ConsoleContext ctx;
    g_ctx = &ctx;
    auto r = ctx.registry.dispatch(0, std::vector<CString>{});
    CHECK(!r.ok);
    CHECK(r.msg == "Unknown command");
    auto r2 = cmdTrampoline<3>(std::vector<CString>{"x"});
    CHECK(!r2.ok);
    g_ctx = nullptr;
}

// ---- own_* handlers: fake gamestate + fake province engine ----
// The handler walks real engine-shaped memory (GameState province
// pointer vector + provBase array at PROVINCE_STRIDE); we allocate
// that layout and record every Conquer/SetController/AddAsCore call
// the handler makes, then assert EXACT set equality with the area /
// region province list (all of it, and only it).

static std::vector<char> g_gs;
static std::vector<char> g_provs;
static std::vector<int16_t> g_ownerArr;      // per-index owner idx (fake engine)
static std::vector<int16_t> g_ctrlArr;       // per-index controller idx
static std::vector<int> g_takeLog, g_ctrlLog, g_coreLog;
static int g_targetIdx = 7;
static int g_refreshCountry = -1;
static int g_refreshCalls = 0;

static int provIdOf(void* p) {
    return *reinterpret_cast<int*>((char*)p + 0x1c);
}
static void* fakeGameState() { return g_gs.data(); }
static uint64_t fakeGetTag(const std::vector<CString>& args, int pos) {
    // Pack like the engine helper: chars in low 32 bits, index at +32.
    uint64_t word = 0;
    if (pos >= 0 && pos < (int)args.size()) {
        const char* s = args[pos].c_str();
        for (int i = 0; i < 4 && s[i]; i++)
            reinterpret_cast<char*>(&word)[i] = s[i];
    }
    word |= (uint64_t)(uint16_t)g_targetIdx << 32;
    return word;
}
static void* fakeCountryByIndex(int idx, int*) {
    static char countryPool[2][64];
    if (idx == g_targetIdx) return countryPool[0];
    return countryPool[1];
}
static void fakeConquer(void* prov, uint64_t tag, const void*, const char*, bool, const void*) {
    int id = provIdOf(prov);
    g_takeLog.push_back(id);
    g_ownerArr[id] = (int16_t)((tag >> 32) & 0xffff);
    *reinterpret_cast<int16_t*>((char*)prov + 0x44c) = g_ownerArr[id];
}
static void fakeSetController(void* prov, uint64_t tag, const void*, bool, const char*) {
    int id = provIdOf(prov);
    g_ctrlLog.push_back(id);
    g_ctrlArr[id] = (int16_t)((tag >> 32) & 0xffff);
}
static void fakeAddAsCore(void* prov, uint64_t, const void*, bool) {
    g_coreLog.push_back(provIdOf(prov));
}
static void fakeRefresh(void* country, const char*) {
    g_refreshCalls++;
    g_refreshCountry = (country == fakeCountryByIndex(g_targetIdx, nullptr)) ? g_targetIdx : -2;
}
static void resetOwnFakes(int provinceCount) {
    g_gs.assign(0x1da0 + 64, 0);
    g_provs.assign((size_t)(provinceCount + 2) * 0x2d20, 0);
    g_ownerArr.assign(provinceCount + 2, 3);
    g_ctrlArr.assign(provinceCount + 2, 4);
    g_takeLog.clear(); g_ctrlLog.clear(); g_coreLog.clear();
    g_refreshCalls = 0; g_refreshCountry = -1;
    // Province pointer vector: begin/end/count at GS+0x1c60/0x1c68.
    static void* ptrs[6000];
    for (int i = 0; i < provinceCount + 2; i++) ptrs[i] = g_provs.data() + (size_t)i * 0x2d20;
    *reinterpret_cast<void***>(g_gs.data() + 0x1c60) = ptrs;
    *reinterpret_cast<void***>(g_gs.data() + 0x1c68) = ptrs + provinceCount;
    *reinterpret_cast<char**>(g_gs.data() + 0x1c78) = g_provs.data();
    for (int i = 0; i < provinceCount + 2; i++) {
        char* p = g_provs.data() + (size_t)i * 0x2d20;
        *reinterpret_cast<int*>(p + 0x1c) = i;          // province id field
        *reinterpret_cast<int16_t*>(p + 0x44c) = 3;      // initial owner idx
    }
}
static void setupOwnCtx(ConsoleContext& ctx) {
    ctx.engine.province.gameState = &fakeGameState;
    ctx.engine.province.conquer = &fakeConquer;
    ctx.engine.province.setController = &fakeSetController;
    ctx.engine.province.addAsCore = &fakeAddAsCore;
    ctx.engine.province.refreshKnowledge = &fakeRefresh;
    ctx.engine.country.getTagHelper = &fakeGetTag;
    ctx.engine.country.countryByIndex = &fakeCountryByIndex;
}
static bool sameSet(std::vector<int> a, std::vector<int> b) {
    std::sort(a.begin(), a.end()); std::sort(b.begin(), b.end());
    a.erase(std::unique(a.begin(), a.end()), a.end());
    b.erase(std::unique(b.begin(), b.end()), b.end());
    return a == b;
}
static void writeFixture(const std::string& root) {
    std::filesystem::create_directories(root + "/map");
    // area file: land area (incl. sea-ish ids >0), empty-ish area, sea name
    std::ofstream(root + "/map/area.txt") <<
        "# fixture\n"
        "brittany_area = {\n\t99 118 151\n}\n"
        "provence_area = {\n\t201 202\n}\n"
        "empty_area = {\n}\n"
        "sea_area = {\n\t1300 1301\n}\n";
    std::ofstream(root + "/map/region.txt") <<
        "france_region = {\n\tareas = {\n\t\tbrittany_area\n\t\tprovence_area\n\t}\n}\n"
        "sea_region = {\n\tareas = {\n\t\tsea_area\n\t}\n}\n"
        "empty_region = {\n\tareas = {\n\t\tempty_area\n\t}\n}\n";
}
static CString fakeVfsRoot(const CString& file) {
    return CString(std::string("/tmp/opencode/console_test_fixture/") +
                   file.c_str());
}

static void testOwnHandlers() {
    writeFixture("/tmp/opencode/console_test_fixture");
    ConsoleContext ctx;
    g_ctx = &ctx;
    ctx.engine.vfs.vfsGetLoc2 = &fakeVfsRoot;
    setupOwnCtx(ctx);
    resetOwnFakes(5000);

    // own_area (no cores): every province in the area, nothing else.
    {
        OwnHandler h(ctx, false, false, "own_area");
        auto r = h.execute({CString("brittany_area")});
        if (!r.ok) std::fprintf(stderr, "own_area failed: %s\n", r.msg.c_str());
        CHECK(r.ok);
        CHECK(sameSet(g_takeLog, {99, 118, 151}));
        CHECK(sameSet(g_ctrlLog, {99, 118, 151}));
        CHECK(g_coreLog.empty());
        CHECK(g_refreshCalls == 1 && g_refreshCountry == g_targetIdx);
        for (int id : {99, 118, 151}) {
            CHECK(g_ownerArr[id] == g_targetIdx);
            CHECK(g_ctrlArr[id] == g_targetIdx);
        }
        CHECK(g_ownerArr[201] == 3 && g_ctrlArr[201] == 4); // untouched
    }
    // own_core_area: same set + cores on exactly the same provinces.
    {
        g_takeLog.clear(); g_ctrlLog.clear(); g_coreLog.clear(); g_refreshCalls = 0;
        OwnHandler h(ctx, true, false, "own_core_area");
        auto r = h.execute({CString("provence_area")});
        CHECK(r.ok);
        CHECK(sameSet(g_takeLog, {201, 202}));
        CHECK(sameSet(g_ctrlLog, {201, 202}));
        CHECK(sameSet(g_coreLog, {201, 202}));
        CHECK(g_refreshCalls == 1);
    }
    // own_region: union of its areas' provinces, nothing else.
    {
        g_takeLog.clear(); g_ctrlLog.clear(); g_coreLog.clear(); g_refreshCalls = 0;
        OwnHandler h(ctx, false, true, "own_region");
        auto r = h.execute({CString("france_region")});
        CHECK(r.ok);
        CHECK(sameSet(g_takeLog, {99, 118, 151, 201, 202}));
        CHECK(g_coreLog.empty());
    }
    // own_core_region with explicit tag argument.
    {
        g_takeLog.clear(); g_ctrlLog.clear(); g_coreLog.clear(); g_refreshCalls = 0;
        OwnHandler h(ctx, true, true, "own_core_region");
        auto r = h.execute({CString("france_region"), CString("ENG")});
        CHECK(r.ok);
        CHECK(sameSet(g_takeLog, {99, 118, 151, 201, 202}));
        CHECK(sameSet(g_coreLog, {99, 118, 151, 201, 202}));
    }
    // Errors: unknown names and empty region take nothing.
    {
        g_takeLog.clear();
        OwnHandler h(ctx, false, false, "own_area");
        auto r = h.execute({CString("no_such_area")});
        CHECK(!r.ok && g_takeLog.empty());
        OwnHandler hr(ctx, false, true, "own_region");
        auto r2 = hr.execute({CString("empty_region")});
        CHECK(!r2.ok && g_takeLog.empty());
        auto r3 = hr.execute({});
        CHECK(!r3.ok);
    }
    g_ctx = nullptr;
}

int main() {
    testConfig();
    testStringHelpers();
    testRegistryDispatch();
    testOwnHandlers();
    std::printf("console-commands native tests: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
