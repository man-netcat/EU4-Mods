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

static void testTurnRevolutionary() {
    ConsoleContext ctx;
    ctx.engine.vfs.vfsGetLoc2 = &fakeVfsLoc;
    ctx.engine.province.gameState = []() -> void* { return nullptr; };
    TurnRevolutionaryHandler handler(ctx);
    CHECK(!handler.execute({"FRA", "ENG"}).ok);
    CHECK(handler.execute({}).msg == "Game state not ready");

    static int player;
    static int france;
    ctx.engine.province.gameState = []() -> void* { return &player; };
    ctx.engine.country.getTagHelper = [](const std::vector<CString>& args, int pos) -> uint64_t {
        CHECK(pos == 0);
        if (args.empty()) return 0;
        return (args[0] == "FRA" ? uint64_t{1} : uint64_t{2}) << 32;
    };
    ctx.engine.country.countryByIndex = [](int idx, int*) -> void* {
        if (idx == 0) return &player;
        if (idx == 1) return &france;
        return nullptr;
    };
    ctx.engine.government.enactRevolution = [](void* country) {
        return country == &player ? RevolutionResult::AlreadyRevolutionary : RevolutionResult::Applied;
    };
    CHECK(handler.execute({}).msg == "Country is already revolutionary");
    CHECK(handler.execute({"FRA"}).msg == "Country turned revolutionary");
    CHECK(handler.execute({"ZZZ"}).msg == "Unknown country");

    ctx.engine.government.enactRevolution = [](void*) { return RevolutionResult::EffectUnavailable; };
    CHECK(!handler.execute({"FRA"}).ok);
    ctx.engine.government.enactRevolution = [](void*) { return RevolutionResult::Unchanged; };
    CHECK(!handler.execute({"FRA"}).ok);
}

int main() {
    testConfig();
    testStringHelpers();
    testRegistryDispatch();
    testTurnRevolutionary();
    std::printf("console-commands native tests: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
