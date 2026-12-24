// Native unit tests for the dynname shim's pure logic. Hand-rolled
// harness (zero deps): CHECK macros count pass/fail, main() returns
// nonzero on any failure. Run via ../test.sh from the shim dir
// (fake VFS root ".." resolves to the mod dir).
#include "check.h"
#include "blocks.h"
#include "config.h"
#include "engine_api.h"
#include "flags.h"
#include "locdb.h"
#include "rankdata.h"
#include "shim_country.h"
#include "transliterate.h"
#include "font_vic18.h"
extern "C" int dynflag_arr30Ok(void* texmap, int idx);
extern "C" int dynflag_arr0Ok(void* texmap, int idx);
extern "C" int dynflag_tagIndexGuard(void* texmap, int idx);

#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <vector>


using namespace dynname;

static CString fakeVfsLoc(const CString& file) {
    (void)file;
    return CString("../flag_manifest.txt"); // dir part ".." = mod root (VFS strips tools/)
}
static CString fakeLocalizeImpl(const char* key, const void*, int) {
    std::string k(key);
    if (k == "KIRALYSAG") return CString("Kir\xc3\xa1lys\xc3\xa1g");
    if (k == "KINGDOM") return CString("Kingdom");
    return CString(key);
}
static int fakeZeroDev(const void*, int) { return 0; }

static void testCountryByIndexAt() {
    std::vector<char> db(0x100, 0);
    void* a = (void*)0x1111; void* b = (void*)0x2222; void* c = (void*)0x3333;
    void* arr[3] = {a, b, c};
    *reinterpret_cast<void***>(db.data() + 0xf8) = arr;
    *reinterpret_cast<int32_t*>(db.data() + 0xe0) = 3;
    int count = -1;
    CHECK(shimcommon::countryByIndexAt(db.data(), 0xf8, 0xe0, 0) == a);
    CHECK(shimcommon::countryByIndexAt(db.data(), 0xf8, 0xe0, 1, &count) == b);
    CHECK(count == 3);
    CHECK(shimcommon::countryByIndexAt(db.data(), 0xf8, 0xe0, 2) == c);
    CHECK(shimcommon::countryByIndexAt(db.data(), 0xf8, 0xe0, 3) == nullptr);
    CHECK(shimcommon::countryByIndexAt(db.data(), 0xf8, 0xe0, -1) == nullptr);
    CHECK(shimcommon::countryByIndexAt(nullptr, 0xf8, 0xe0, 0) == nullptr);
}

static void testConfig() {
    VfsApi vfs; vfs.vfsGetLoc2 = &fakeVfsLoc;
    ModRootProvider root(vfs);
    ShimConfig cfg(root);
    CHECK(cfg.throttleMs() == 200);
    CHECK(cfg.devTierStep() == 100);
    CHECK(cfg.religionCount() == 63);
    CHECK(std::fabs(cfg.mapMinScale() - 0.22) < 1e-9);
    CHECK_EQ_STR(cfg.str("map_min_scale", ""), "0.22");
    CHECK_EQ_STR(cfg.str("no_such_key_xyz", "dflt"), "dflt");
}

static void testTransliterate() {
    VfsApi vfs; vfs.vfsGetLoc2 = &fakeVfsLoc;
    ModRootProvider root(vfs);
    Transliterate tr(root);
    CHECK_EQ_STR(tr.apply("Plain ASCII 123"), "Plain ASCII 123");
    // Names from the engine are in its one-byte encoding already.
    CHECK(tr.apply("M\xfcnster") == "M\xfcnster");
    CHECK(tr.apply("Pur\xe9pecha") == "Pur\xe9pecha");
    CHECK(tr.apply("Orl\xe9") == "Orl\xe9");
    CHECK(tr.apply("M\xc3\xbcnster") == "M\xfcnster");
    // U+0100 (cp 256) maps to "A" in tools/translit.txt.
    CHECK_EQ_STR(tr.apply("\xc4\x80"), "A");
    // U+00E9 (e-acute, <= 255) passes through as one latin-1 byte.
    CHECK_EQ_STR(tr.apply("\xc3\xa9"), std::string(1, (char)0xe9));
    // U+4E2D is not in the table: dropped, never tofu.
    CHECK_EQ_STR(tr.apply("\xe4\xb8\xad"), "");
    CHECK_EQ_STR(tr.apply("a\xc4\x80" "b"), "aAb");
}

static std::vector<std::string> splitLines(const std::string& s) {
    std::vector<std::string> out;
    size_t pos = 0;
    while (true) {
        size_t br = s.find('\n', pos);
        if (br == std::string::npos) { out.push_back(s.substr(pos)); break; }
        out.push_back(s.substr(pos, br - pos));
        pos = br + 1;
    }
    return out;
}

static void testWrapVic18() {
    // Short name unchanged.
    CHECK_EQ_STR(wrapToWidthVic18("Opole", 124), "Opole");
    // Long name: word-boundary wrap, every line fits 200px, words intact.
    {
        std::string in = "Grand Republic of United Central America";
        std::string w = wrapToWidthVic18(in, 124);
        auto lines = splitLines(w);
        CHECK(lines.size() == 3);
        for (auto& ln : lines) CHECK(vic18Width(ln) <= 124);
        std::string joined;
        for (size_t i = 0; i < lines.size(); ++i) { if (i) joined += " "; joined += lines[i]; }
        CHECK_EQ_STR(joined, in);
    }
    // Single long word: hard break at glyph boundary, nothing lost.
    {
        std::string in(45, 'A');
        std::string w = wrapToWidthVic18(in, 124);
        auto lines = splitLines(w);
        CHECK(lines.size() >= 2);
        for (auto& ln : lines) CHECK(vic18Width(ln) <= 124);
        std::string joined;
        for (auto& ln : lines) joined += ln;
        CHECK_EQ_STR(joined, in);
    }
    // Worst mod name (VOC, 50 chars) at 124px budget: four lines, all fit, words intact.
    {
        std::string in = "Trade Company of Vereenigde Oostindische Compagnie";
        std::string w = wrapToWidthVic18(in, 124);
        auto lines = splitLines(w);
        CHECK(lines.size() == 4);
        for (auto& ln : lines) CHECK(vic18Width(ln) <= 124);
        std::string joined;
        for (size_t i = 0; i < lines.size(); ++i) { if (i) joined += " "; joined += lines[i]; }
        CHECK_EQ_STR(joined, in);
    }
}

static void testTexmapGuards() {
    std::vector<char> tex(0x60, 0);
    int arr[4] = {0, 1, 2, 3};
    void* page = arr;
    *reinterpret_cast<void**>(tex.data() + 0x30) = arr;
    *reinterpret_cast<int*>(tex.data() + 0x58) = 4;
    *reinterpret_cast<void***>(tex.data() + OFF_TEXMAP_TEXTURES_BEGIN) = &page;
    *reinterpret_cast<void***>(tex.data() + OFF_TEXMAP_TEXTURES_END) = &page + 1;
    CHECK(dynflag_arr30Ok(tex.data(), 0) == 1);
    CHECK(dynflag_arr30Ok(tex.data(), 3) == 1);
    CHECK(dynflag_arr30Ok(tex.data(), -1) == 0);
    CHECK(dynflag_arr30Ok(tex.data(), 70000) == 0);
    CHECK(dynflag_arr30Ok(nullptr, 0) == 0);
    CHECK(dynflag_tagIndexGuard(tex.data(), 2) == 0);
    *reinterpret_cast<int*>(tex.data() + 0x58) = 0;
    CHECK(dynflag_tagIndexGuard(tex.data(), 2) == 1); // div by zero would fault
    CHECK(dynflag_arr30Ok(tex.data(), 2) == 0);
    *reinterpret_cast<int*>(tex.data() + 0x58) = 4;
    arr[3] = 4;
    CHECK(dynflag_arr30Ok(tex.data(), 3) == 0); // page outside the atlas array
    CHECK(dynflag_tagIndexGuard(tex.data(), -3) == 1);
    *reinterpret_cast<void**>(tex.data() + 0x30) = nullptr;
    CHECK(dynflag_arr30Ok(tex.data(), 0) == 0);
    CHECK(dynflag_tagIndexGuard(tex.data(), 0) == 1);
}

static void testFlagsOnDemand() {
    static int uploads;
    static int texture;
    static bool revolutionary;
    static std::string loadedPath;
    static std::vector<char> country(OFF_COUNTRY_RANK + sizeof(int));
    std::memcpy(country.data() + OFF_COUNTRY_TAGWORD, "BOH", 4);
    VfsApi vfs;
    vfs.vfsGetLoc2 = &fakeVfsLoc;
    ModRootProvider root(vfs);
    ShimConfig cfg(root);
    LocApi loc;
    LocDb locDb(loc, root);
    CountryApi countries;
    countries.countryByIndex = [](int, int*) -> void* { return country.data(); };
    countries.isRevolutionary = [](const void*) { return revolutionary; };
    countries.countryDevelopment = &fakeZeroDev;
    RankApi rankApi;
    RankData ranks(rankApi, countries, cfg, root, locDb);
    TextureApi textures;
    textures.addTexture = [](void*, const CString& path, bool, bool, bool, bool, bool, bool, bool, unsigned) {
        ++uploads;
        loadedPath = path;
        return 0;
    };
    textures.getTextureByIndex = [](void*, int) -> void* { return &texture; };
    struct Entries : IEntryEvaluator {
        CString key;
        const void* find(const std::string&) override { return this; }
        CString eval(const void*, void*) override { return key; }
    } entries;

    // The first two tags have atlas cells. A presence check for the variant
    // should leave the texture handler idle.
    std::vector<char> graphics(OFF_TEXMAP_IN_GRAPHICS + OFF_TEXMAP_TAGINDEX_DIVISOR + sizeof(int));
    char* texmap = graphics.data() + OFF_TEXMAP_IN_GRAPHICS;
    unsigned char hasFlags[] = {1, 1, 0, 0};
    int slots[] = {0, 1};
    void* page = &texture;
    *reinterpret_cast<void**>(graphics.data() + OFF_GRAPHICS_TEXHANDLER) = &texture;
    *reinterpret_cast<unsigned char**>(texmap + OFF_TEXMAP_HASFLAGARRAY) = hasFlags;
    *reinterpret_cast<int**>(texmap + OFF_TEXMAP_TAGTEXARRAY) = slots;
    *reinterpret_cast<int*>(texmap + OFF_TEXMAP_TAGINDEX_DIVISOR) = 2;
    *reinterpret_cast<void***>(texmap + OFF_TEXMAP_TEXTURES_BEGIN) = &page;
    *reinterpret_cast<void***>(texmap + OFF_TEXMAP_TEXTURES_END) = &page + 1;
    DynRuntime runtime;
    runtime.stub.origHasFlag = reinterpret_cast<void*>(+[](const void* map, int idx) {
        auto* flags = *reinterpret_cast<unsigned char* const*>(static_cast<const char*>(map) + OFF_TEXMAP_HASFLAGARRAY);
        return flags[idx] == 1;
    });
    FlagResolver resolver(runtime, countries, textures, entries, cfg, ranks, root);
    resolver.setWideAtlasReady(true);
    CHECK(resolver.getTexture(texmap, 0) == nullptr); // use the base atlas texture
    entries.key = "BOH_luxembourg";
    CHECK(resolver.hasFlag(texmap, 1));
    CHECK(uploads == 0);
    CHECK(resolver.getTexture(texmap, 1) == &texture);
    CHECK_EQ_STR(loadedPath, "gfx/flags/BOH_luxembourg.tga");
    CHECK(resolver.getTexture(texmap, 1) == &texture);
    CHECK(uploads == 1);
    CHECK(resolver.hasFlag(texmap, 2)); // standalone variant without a base cell
    CHECK(uploads == 1);

    // The square-atlas opt-out retains the standalone base texture route.
    resolver.setWideAtlasReady(false);
    entries.key.clear();
    CHECK(resolver.getTexture(texmap, 3) == &texture);
    CHECK_EQ_STR(loadedPath, "gfx/flags/BOH.tga");
    CHECK(uploads == 2);

    resolver.setWideAtlasReady(true);
    revolutionary = true;
    CHECK(!resolver.hasRevolutionaryOverride(country.data()));
    entries.key = "FRA_revolutionary_republic";
    FlagResolver revolutionResolver(runtime, countries, textures, entries, cfg, ranks, root);
    revolutionResolver.setWideAtlasReady(true);
    CHECK(revolutionResolver.hasRevolutionaryOverride(country.data()));
    CHECK(revolutionResolver.getTexture(texmap, 0) == nullptr);
    CHECK(uploads == 2);
    CHECK(revolutionResolver.getTexture(texmap, 0, true) == &texture);
    CHECK_EQ_STR(loadedPath, "gfx/flags/FRA_revolutionary_republic.tga");
    CHECK(uploads == 3);
    CHECK(revolutionResolver.getTexture(texmap, 0) == nullptr);
}

static void testRankData() {
    VfsApi vfs; vfs.vfsGetLoc2 = &fakeVfsLoc;
    ModRootProvider root(vfs);
    LocApi loc; loc.pdxLocalize = &fakeLocalizeImpl;
    LocDb locDb(loc, root);
    ShimConfig cfg(root);
    RankApi ranks;
    CountryApi countries; countries.countryDevelopment = &fakeZeroDev;
    RankData rd(ranks, countries, cfg, root, locDb);
    // Exotic govname words fall through (tools/exotic_govnames.txt).
    CHECK(rd.isExoticGovName(CString("Kir\xc3\xa1lys\xc3\xa1g")));
    CHECK(!rd.isExoticGovName(CString("Kingdom")));
    CHECK(!rd.isExoticGovName(CString("Banana")));
    // virtualFlagRank: AAC setup rank 0, EU4 start rank 1
    // (tools/setup_ranks.txt / eu4_ranks.txt): virtual = setup +
    // (live - start), dev step inert with the fake zero development.
    // Tags absent from the tables pass the EU4 rank through.
    char fakeCountry = 0;
    CHECK(rd.virtualFlagRank(&fakeCountry, "AAC", 1) == 0);
    CHECK(rd.virtualFlagRank(&fakeCountry, "AAC", 2) == 1);
    CHECK(rd.virtualFlagRank(&fakeCountry, "AAC", 3) == 2);
    CHECK(rd.virtualFlagRank(&fakeCountry, "ZZZ", 2) == 2);
}

// Cases shared with the Python simulator (tests/name_blocks.tsv).
static void testBlocks() {
    std::ifstream in("../tests/name_blocks.tsv");
    std::string line;
    int cases = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> f;
        for (size_t a = 0;;) {
            size_t b = line.find('\t', a);
            f.push_back(line.substr(a, b == std::string::npos ? b : b - a));
            if (b == std::string::npos) break;
            a = b + 1;
        }
        ++cases;
        if (f[0] == "title") {
            TitleBlocks t = composeTitle(f[1], f[2] == "grade", f[3]);
            CHECK_EQ_STR(fillTemplate("$PREFIX$ $RANK$", {{"PREFIX", t.prefix}, {"RANK", t.title}}), f[4]);
        } else if (f[0] == "repeats") {
            CHECK_EQ_STR(repeatsTitle(f[1], f[2]) ? "yes" : "no", f[3]);
        } else {
            CHECK_EQ_STR(fillTemplate(f[1], {{"PREFIX", f[2]}, {"ADJ", f[3]}, {"RANK", f[4]}, {"NAME", f[5]}}), f[6]);
        }
    }
    CHECK(cases > 20);
    CHECK(isGradeKey("rank_kingdom_republic_grade"));
    CHECK(!isGradeKey("rank_kingdom_pirate_republic_prefix"));
}

int main() {
    testBlocks();
    testCountryByIndexAt();
    testConfig();
    testTransliterate();
    testWrapVic18();
    testTexmapGuards();
    testFlagsOnDemand();
    testRankData();
    testNames();
    testColonyNames();
    testShortNames();
    testLiveRank();
    testCodeWriter();
    testRulerDynasty();
    testGameBinary();
    std::printf("dynname native tests: %d passed, %d failed\n", g_pass, g_fail);
    return g_fail ? 1 : 0;
}
