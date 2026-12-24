// Native unit tests for the dynname shim's pure logic. Hand-rolled
// harness (zero deps): CHECK macros count pass/fail, main() returns
// nonzero on any failure. Run via ../test.sh from the shim dir
// (fake VFS root ".." resolves to the mod dir).
#include "check.h"
#include "blocks.h"
#include "config.h"
#include "engine_api.h"
#include "colony_flags.h"
#include "flags.h"
#include "locdb.h"
#include "rankdata.h"
#include "shim_country.h"
#include "transliterate.h"
#include "font_vic18.h"
extern "C" int dynflag_arr30Ok(void* texmap, int idx);
extern "C" void* dynflag_getTexture(void* texmap, int tagIdx, uintptr_t caller);
extern "C" uint64_t dynflag_getFlagPacked(void* texmap, int tagIdx, uintptr_t caller);
extern "C" int dynflag_arr0Ok(void* texmap, int idx);
extern "C" int dynflag_tagIndexGuard(void* texmap, int idx);

#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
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
        std::string asked;
        const void* find(const std::string& name) override { asked = name; return this; }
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

    // A colony takes the shared entry; without a text that holds EU4's flag stays.
    revolutionary = false;
    std::memcpy(country.data() + OFF_COUNTRY_TAGWORD, "C08", 4);
    entries.key = "colony_SPA_mexico";
    FlagResolver colonyResolver(runtime, countries, textures, entries, cfg, ranks, root);
    colonyResolver.setWideAtlasReady(true);
    CHECK(colonyResolver.hasColonialFlag(country.data()));
    CHECK(colonyResolver.getTexture(texmap, 2) == &texture);
    CHECK_EQ_STR(loadedPath, "gfx/flags/colony_SPA_mexico.tga");
    CHECK_EQ_STR(entries.asked, "flag_colonial");
    for (const char* none : {"", "colony_no_such_file"}) {
        entries.key = none;
        FlagResolver plain(runtime, countries, textures, entries, cfg, ranks, root);
        CHECK(!plain.hasColonialFlag(country.data()));
    }
    std::memcpy(country.data() + OFF_COUNTRY_TAGWORD, "CAS", 4);
    entries.key = "colony_SPA_mexico";
    FlagResolver other(runtime, countries, textures, entries, cfg, ranks, root);
    CHECK(!other.hasColonialFlag(country.data()));

    // The map's 3D flags never get a texture of their own.
    DynRuntime* before = dynflag_runtimePtr;
    std::memcpy(country.data() + OFF_COUNTRY_TAGWORD, "C08", 4);
    runtime.flags = &colonyResolver;
    dynflag_runtimePtr = &runtime;
    CHECK(dynflag_getTexture(texmap, 2, 0) == &texture);
    CHECK(dynflag_getTexture(texmap, 2, ADDR_MapFlagDimensionsRet) == nullptr && !runtime.stub.tex);
    CHECK(dynflag_getFlagPacked(texmap, 2, 0) != 0);
    CHECK(dynflag_getFlagPacked(texmap, 2, ADDR_MapFlagUvRet) == 0 && !runtime.stub.packed);
    dynflag_runtimePtr = before;
}

static std::string bytesOf(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(f), {}};
}

static void testFieldForColor() {
    CHECK_EQ_STR(fieldForColor(.2f, .3f, .9f), "blue");
    CHECK_EQ_STR(fieldForColor(.7f, .1f, .1f), "red");
    CHECK_EQ_STR(fieldForColor(.7f, .1f, .2f), "red"); // hue just below 360
    CHECK_EQ_STR(fieldForColor(.1f, .6f, .1f), "green");
    CHECK_EQ_STR(fieldForColor(.8f, .7f, .2f), "yellow");
    CHECK_EQ_STR(fieldForColor(.5f, .5f, .5f), "blue");
}

// Reads the pixel of a flag that composeColonyFlag wrote, x and y from the top left.
static int redAt(const std::string& tga, int x, int y) {
    return (unsigned char)tga[18 + ((127 - y) * 192 + x) * 3 + 2];
}

static void testComposeColonyFlag(const std::string& folder) {
    const auto write = [&](const char* name, std::string head, const std::string& data) {
        const std::string path = folder + "/" + name;
        std::ofstream(path, std::ios::binary) << head << data;
        return path;
    };
    const auto head = [](int type, int w, int h, int bits, int flags) {
        std::string s(18, '\0');
        s[2] = char(type); s[12] = char(w); s[14] = char(h); s[16] = char(bits); s[17] = char(flags);
        return s;
    };
    const auto repeat = [](const std::string& s, int n) { std::string out; while (n--) out += s; return out; };
    const std::string dark("\x0a\x0a\x0a", 3), red("\0\0\xc8", 3), black("\0\0\0", 3), alpha("\xff", 1);
    const std::string back = write("back.tga", head(2, 192, 128, 24, 0), repeat(dark, 192 * 128));
    const std::string out = folder + "/out.tga";
    // 2x2, upper row red: from the bottom, from the top with alpha, and packed.
    const std::string corners[] = {
        write("plain.tga", head(2, 2, 2, 24, 0), black + black + red + red),
        write("top.tga", head(2, 2, 2, 32, 0x20), red + alpha + red + alpha + black + alpha + black + alpha),
        write("packed.tga", head(10, 2, 2, 24, 0), std::string("\x81") + black + std::string("\x01") + red + red)};
    for (const std::string& corner : corners) {
        CHECK(composeColonyFlag(back, corner, out));
        const std::string flag = bytesOf(out);
        CHECK(flag.size() == 18 + 192 * 128 * 3);
        CHECK(redAt(flag, 0, 0) == 200 && redAt(flag, 95, 31) == 200);
        CHECK(redAt(flag, 0, 32) == 0 && redAt(flag, 95, 63) == 0);
        CHECK(redAt(flag, 96, 0) == 235 && redAt(flag, 97, 65) == 235 && redAt(flag, 0, 64) == 235);
        CHECK(redAt(flag, 98, 0) == 10 && redAt(flag, 0, 66) == 10 && redAt(flag, 191, 127) == 10);
    }
    CHECK(!composeColonyFlag(back, folder + "/none.tga", out));
    CHECK(!composeColonyFlag(back, write("short.tga", head(2, 2, 2, 24, 0), red), out));
    CHECK(!composeColonyFlag(back, write("mapped.tga", head(1, 2, 2, 8, 0), red), out));
    CHECK(!composeColonyFlag(back, corners[0], folder + "/no/folder.tga"));
}

// A colony without a historical flag: the region's, with the overlord's in the corner.
static void testGenericColonyFlags(const std::string& folder) {
    static std::string user, loadedPath;
    static std::vector<char> colony(OFF_COUNTRY_RANK + sizeof(int)), overlord(OFF_COUNTRY_RANK + sizeof(int));
    static bool revolutionary, custom;
    static int texture;
    user = folder;
    std::memcpy(colony.data() + OFF_COUNTRY_TAGWORD, "C01", 4);
    std::memcpy(overlord.data() + OFF_COUNTRY_TAGWORD, "BRI", 4);
    colony[OFF_COUNTRY_IS_COLONY] = 1;
    *reinterpret_cast<int16_t*>(&colony[OFF_COUNTRY_COLONIAL_PARENT + 4]) = 7;
    float* color = reinterpret_cast<float*>(&colony[OFF_COUNTRY_COLORS + OFF_COLORS_MAP_RED]);
    color[0] = .8f;
    VfsApi vfs;
    vfs.vfsGetLoc2 = [](const CString& file) { return CString(file == "tools/flag_manifest.txt" ? "../flag_manifest.txt" : ""); };
    vfs.vfsGetWriteDir = [] { return user.c_str(); };
    ModRootProvider root(vfs);
    ShimConfig cfg(root);
    LocApi loc;
    LocDb locDb(loc, root);
    CountryApi countries;
    CHECK(countries.colonialParent(colony.data()) == 7);
    CHECK(countries.colonialParent(overlord.data()) == -1);
    countries.countryByIndex = [](int i, int*) -> void* { return i == 7 ? overlord.data() : colony.data(); };
    countries.isRevolutionary = [](const void* c) { return revolutionary && c == overlord.data(); };
    countries.drawsCustomFlag = [](void*, bool, bool) { return custom; };
    countries.countryDevelopment = &fakeZeroDev;
    RankApi rankApi;
    RankData ranks(rankApi, countries, cfg, root, locDb);
    TextureApi textures;
    textures.addTexture = [](void*, const CString& path, bool, bool, bool, bool, bool, bool, bool, unsigned) {
        loadedPath = path;
        return 0;
    };
    textures.getTextureByIndex = [](void*, int) -> void* { return &texture; };
    struct Entries : IEntryEvaluator {
        std::map<std::string, std::string> keys;
        const void* find(const std::string& name) override {
            const auto it = keys.find(name);
            return it == keys.end() ? nullptr : &it->second;
        }
        CString eval(const void* entry, void*) override { return CString(*static_cast<const std::string*>(entry)); }
    } entries;
    std::vector<char> graphics(OFF_TEXMAP_IN_GRAPHICS + OFF_TEXMAP_TAGINDEX_DIVISOR + sizeof(int));
    *reinterpret_cast<void**>(graphics.data() + OFF_GRAPHICS_TEXHANDLER) = &texture;
    DynRuntime runtime;
    const auto shown = [&]() -> std::string {
        FlagResolver flags(runtime, countries, textures, entries, cfg, ranks, root);
        loadedPath.clear();
        if (!flags.hasColonialFlag(colony.data())) return "EU4's";
        CHECK(flags.getTexture(graphics.data() + OFF_TEXMAP_IN_GRAPHICS, 1) == &texture);
        return loadedPath;
    };

    entries.keys["flag_colonial"] = "colony_region_canada";
    const std::string made = "gfx/colony_flags/colony_region_canada_red__BRI.tga";
    CHECK_EQ_STR(shown(), made);
    CHECK(bytesOf(folder + "/" + made).size() == 18 + 192 * 128 * 3);
    color[2] = 1;  // another colour, and the overlord changed its flag
    color[0] = 0;
    entries.keys["flag_BRI"] = "BOH_luxembourg";
    CHECK_EQ_STR(shown(), "gfx/colony_flags/colony_region_canada_blue__BOH_luxembourg.tga");
    entries.keys["flag_BRI"] = "no_such_file";
    CHECK_EQ_STR(shown(), "gfx/colony_flags/colony_region_canada_blue__BRI.tga");

    custom = true; // EU4 paints the overlord's flag: there is no file for the corner
    CHECK_EQ_STR(shown(), "EU4's");
    revolutionary = true;
    CHECK_EQ_STR(shown(), "EU4's");
    entries.keys["flag_revolutionary_BRI"] = "FRA_revolutionary_republic";
    CHECK_EQ_STR(shown(), "gfx/colony_flags/colony_region_canada_blue__FRA_revolutionary_republic.tga");

    entries.keys["flag_colonial"] = "colony_free_canada";
    CHECK_EQ_STR(shown(), "gfx/flags/colony_free_canada_blue.tga");
    entries.keys["flag_colonial"] = "colony_region_nowhere";
    CHECK_EQ_STR(shown(), "EU4's");
    custom = revolutionary = false;
    entries.keys["flag_colonial"] = "colony_region_canada";
    user.clear();
    CHECK_EQ_STR(shown(), "EU4's");
}

static void testColonyFlags() {
    std::string folder = std::filesystem::temp_directory_path() / "colony_flagsXXXXXX";
    CHECK(mkdtemp(folder.data()));
    testFieldForColor();
    testComposeColonyFlag(folder);
    testGenericColonyFlags(folder);
    std::filesystem::remove_all(folder);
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
    testColonyFlags();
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
