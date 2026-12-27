// The name pipeline over the shipped data files, with a fake country and fake
// entries in place of the engine's.
#include "check.h"
#include "names.h"
#include <cstring>
#include <map>
#include <thread>
#include <vector>

using namespace dynname;

namespace {
struct FakeCountry {
    alignas(16) char data[OFF_COUNTRY_RANK + 16] = {};
    FakeCountry(const char* tag, int rank) {
        TagObj t; std::memcpy(t.chars, tag, sizeof t.chars); t.index = 0;
        std::memcpy(data + OFF_COUNTRY_TAGWORD, &t, sizeof t);
        new (data + OFF_COUNTRY_OVERRIDEKEY) CString();
        this->rank() = rank;
    }
    CString& overrideKey() { return *reinterpret_cast<CString*>(data + OFF_COUNTRY_OVERRIDEKEY); }
    int& rank() { return *reinterpret_cast<int*>(data + OFF_COUNTRY_RANK); }
};
FakeCountry* g_country;
CString g_govName;
CString g_tableName, g_tableAdjective;

// entry name -> localisation key; remembers the rank the entry was read at.
struct FakeEntries : IEntryEvaluator {
    std::map<std::string, CString> picks;
    std::map<std::string, int> rankSeen;
    const void* find(const std::string& name) override {
        auto it = picks.find(name);
        return it == picks.end() ? nullptr : &*it;
    }
    CString eval(const void* entry, void*) override {
        auto& pick = *static_cast<const std::pair<const std::string, CString>*>(entry);
        rankSeen[pick.first] = g_country->rank();
        return pick.second;
    }
};
struct FakeLoc : ILocDb {
    std::map<std::string, CString> texts;
    LocDb nested;
    FakeLoc(const LocApi& loc, ModRootProvider& root) : nested(loc, root) {}
    CString rawLocalize(const std::string& k) override {
        auto it = texts.find(k);
        return it == texts.end() ? nested.rawLocalize(k) : it->second;
    }
    CString localized(const std::string& k) override { return rawLocalize(k); }
    CString resolveNested(CString t) override { return nested.resolveNested(t); }
};

struct Fixture {
    VfsApi vfs; ModRootProvider root{vfs}; LocApi locApi; FakeLoc loc{locApi, root};
    ShimConfig config{root}; RankFloors floors{root}; CountryApi countries; RankApi rankApi;
    RankData ranks{rankApi, countries, config, root, loc}; Transliterate translit{root};
    MapFit mapfit{root}; FakeEntries entries;
    explicit Fixture(FakeCountry& country) {
        g_country = &country;
        vfs.vfsGetLoc2 = [](const CString&) { return CString("../flag_manifest.txt"); };
        locApi.pdxLocalize = [](const char* k, const void*, int) { return CString(k); };
        countries.countryByIndex = [](int, int*) -> void* { return g_country->data; };
        countries.shouldUseCustom = [](const void*) { return false; };
        countries.isRevolutionary = [](const void*) { return false; };
        countries.tableName = [](const TagObj&) { return g_tableName; };
        countries.tableAdjective = [](const TagObj&) { return g_tableAdjective; };
        rankApi.getGovernmentName = [](const void*) -> const CString* { return &g_govName; };
        g_govName = "nogovernmentname";
        loc.texts = {{"FRA", "France"}, {"FRA_ADJ", "French"}, {"COUNTY", "County"}};
    }
    CString name(NameForm form) {
        NameResolver names(countries, loc, entries, config, floors, ranks, translit, mapfit);
        TagObj t = tagOf(g_country->data);
        const CString* s = names.resolve(&t, form);
        return s ? *s : CString("(vanilla)");
    }
};
} // namespace

void testNames() {
    // Without map geometry a duchy is labelled, a kingdom shows its full name.
    FakeCountry country("FRA", 1);
    Fixture f(country);
    f.entries.picks = {{"country_name_construction", "country_name_construction_prefix_rank_of_name"},
                       {"country_rank_name", "rank_duchy"}};
    CHECK_EQ_STR(f.name(NameForm::Full), "Duchy of France");
    CHECK_EQ_STR(f.name(NameForm::Map), "France");
    CHECK_EQ_STR(f.name(NameForm::Short), "France");
    country.rank() = 2;
    f.entries.picks["country_rank_name"] = "rank_kingdom";
    CHECK_EQ_STR(f.name(NameForm::Map), "Kingdom of France");
    CHECK_EQ_STR(f.name(NameForm::Adjective), "French");
    country.rank() = 1;

    // EU5's own map label: "<construction>_map".
    f.entries.picks["country_name_construction"] =
        "country_name_construction_prefix_rank_of_name_but_map_is_just_prefix_rank";
    f.entries.picks["country_flavor_prefix"] = "test_prefix";
    f.loc.texts["test_prefix"] = "United";
    CHECK_EQ_STR(f.name(NameForm::Full), "United Kingdom of France");
    CHECK_EQ_STR(f.name(NameForm::Map), "United Kingdom");
    CHECK_EQ_STR(f.name(NameForm::Short), "France");
    // A label that only EU5 could fill falls back to the base name.
    f.entries.picks["country_name_construction"] = "test_construction";
    f.loc.texts["test_construction"] = "$RANK$ of $NAME$";
    f.loc.texts["test_construction_map"] = "$liege$";
    CHECK_EQ_STR(f.name(NameForm::Map), "France");
    // So does a construction without one.
    f.loc.texts.erase("test_construction_map");
    CHECK_EQ_STR(f.name(NameForm::Map), "France");

    // Title word: flavour title, then EU4's, then EU5's rank word.
    g_govName = "Archduchy";
    CHECK_EQ_STR(f.name(NameForm::Full), "Archduchy of France");
    f.entries.picks["country_flavor"] = "rank_kingdom";
    CHECK_EQ_STR(f.name(NameForm::Full), "Kingdom of France");
    f.entries.picks.erase("country_flavor");

    // An EU4 County is EU5's county tier while its texts are picked, and the
    // country keeps its rank.
    g_govName = "County";
    CHECK_EQ_STR(f.name(NameForm::Full), "County of France");
    CHECK(f.entries.rankSeen["country_name_construction"] == 0);
    CHECK(country.rank() == 1);

    // A <base>_SHORT text overrides the short form only (PAL: "Palatinate",
    // not its base element "Rhine"); the construction keeps the base name.
    f.loc.texts["FRA_SHORT"] = "Shortland";
    CHECK_EQ_STR(f.name(NameForm::Short), "Shortland");
    CHECK_EQ_STR(f.name(NameForm::Full), "County of France");
    f.loc.texts.erase("FRA_SHORT");
    CHECK_EQ_STR(f.name(NameForm::Short), "France");

    CString subject("Mong Nai\nTributary State of Lan Na");
    NameResolver::dropSubjectLine(subject);
    CHECK_EQ_STR(subject, "Mong Nai");
    NameResolver::dropSubjectLine(subject);
    CHECK_EQ_STR(subject, "Mong Nai");

    // Names set by a script or the player win, with or without a name entry.
    for (const char* entry : {"", "FRA"}) {
        if (*entry) f.entries.picks[entry] = "FRA";
        CHECK_EQ_STR(f.name(NameForm::Full), "County of France");
        country.overrideKey() = "AUSTRIAN_EMPIRE";
        CHECK_EQ_STR(f.name(NameForm::Full), "(vanilla)");
        f.loc.texts["EYALET"] = "Eyalet";
        f.loc.texts["EY9"] = "Eyalet-i Tunus";
        country.overrideKey() = "EY9";
        CHECK(f.name(NameForm::Full) != "(vanilla)");
        country.overrideKey().clear();
        f.countries.shouldUseCustom = [](const void*) { return true; };
        CHECK_EQ_STR(f.name(NameForm::Full), "(vanilla)");
        f.countries.shouldUseCustom = [](const void*) { return false; };
        // A revolution keeps its constructed title.
        f.countries.isRevolutionary = [](const void*) { return true; };
        CHECK_EQ_STR(f.name(NameForm::Full), "County of France");
        f.countries.isRevolutionary = [](const void*) { return false; };
    }

    // Nothing dynamic: the engine's name stays.
    f.entries.picks.clear();
    CHECK_EQ_STR(f.name(NameForm::Full), "(vanilla)");
}

// Colonies are made up while playing: only the game's own table names them.
void testColonyNames() {
    FakeCountry country("C01", 1);
    Fixture f(country);
    f.entries.picks = {{"country_name_construction", "country_name_construction_prefix_rank_of_name"},
                       {"country_rank_name", "country_rank_colony"}};
    g_tableName = "New Spain";
    g_tableAdjective = "New Spanish";
    CHECK_EQ_STR(f.name(NameForm::Full), "Colony of New Spain");
    CHECK_EQ_STR(f.name(NameForm::Map), "New Spain");
    CHECK_EQ_STR(f.name(NameForm::Short), "New Spain");
    CHECK_EQ_STR(f.name(NameForm::Adjective), "New Spanish");
    g_tableName = "The Caribbean";
    CHECK_EQ_STR(f.name(NameForm::Full), "Colony of the Caribbean");
    CHECK_EQ_STR(f.name(NameForm::Map), "The Caribbean");
    g_tableName = "Thirteen Colonies";
    CHECK_EQ_STR(f.name(NameForm::Full), "Thirteen Colonies");
    // After independence it is a country like any other.
    f.entries.picks["country_rank_name"] = "rank_kingdom";
    CHECK_EQ_STR(f.name(NameForm::Full), "Kingdom of Thirteen Colonies");
    // Its place may have a name for that. It never has the title of a colony, even
    // while EU4 still gives it that government.
    f.entries.picks["former_colony"] = "";
    CHECK_EQ_STR(f.name(NameForm::Full), "Kingdom of Thirteen Colonies");
    f.entries.picks["former_colony"] = "MEX";
    f.loc.texts["MEX"] = "Mexico";
    f.loc.texts["MEX_ADJ"] = "Mexican";
    f.loc.texts["COLONY"] = "Colony";
    g_govName = "Colony";
    CHECK_EQ_STR(f.name(NameForm::Full), "Kingdom of Mexico");
    CHECK_EQ_STR(f.name(NameForm::Short), "Mexico");
    CHECK_EQ_STR(f.name(NameForm::Adjective), "Mexican");
    g_govName = "";
    f.entries.picks.erase("former_colony");
    // Client states and custom nations: the typed name is the short name.
    g_tableName = "Westphalia";
    g_tableAdjective = "Westphalian";
    CHECK_EQ_STR(f.name(NameForm::Full), "Kingdom of Westphalia");
    CHECK_EQ_STR(f.name(NameForm::Short), "Westphalia");
    // A tag never shows as a name.
    for (const char* none : {"", "C01"}) {
        g_tableName = none;
        CHECK_EQ_STR(f.name(NameForm::Full), "(vanilla)");
    }
}

// Countries made up while playing are stored under their short name.
void testShortNames() {
    FakeCountry country("K00", 1);
    Fixture f(country);
    const std::pair<const char*, const char*> cases[] = {
        {"Westphalia", "Westphalia"}, {"Duchy of Warsaw", "Warsaw"}, {"grand duchy of Warsaw", "Warsaw"},
        {"Duchy of Duchy of Warsaw", "Warsaw"}, {"The Kingdom of Westphalia", "Westphalia"},
        {"Confederation of the Rhine", "The Rhine"}, {"Revolutionary Republic of New Spain", "New Spain"},
        {"Isle of Man", "Isle of Man"}, {"Duchy of", "Duchy of"}, {"Duchy of the", "Duchy of the"},
        {"Grand of Warsaw", "Grand of Warsaw"}, {"Batavian Republic", "Batavian Republic"},
        {"Thirteen Colonies", "Thirteen Colonies"}, {"The Caribbean", "The Caribbean"}, {"", ""}};
    for (const auto& [typed, stored] : cases) CHECK_EQ_STR(f.ranks.shortName(typed), stored);
    CHECK(!isMadeUp(0x01000000ull << 32 | 0x415246));
    CHECK(isMadeUp(0x01020000ull << 32 | 0x30304b));
}

void testLiveRank() {
    FakeCountry country("FRA", 2);
    {
        LiveRank rank(country.data);
        rank.set(0);
        CHECK(country.rank() == 0);
        CHECK(rank.actual() == 2);
    }
    CHECK(country.rank() == 2);
    // Names and flags on two threads never take the other's rank for the real one.
    int wrong[2] = {0, 0};
    std::vector<std::thread> threads;
    for (int id = 0; id < 2; ++id)
        threads.emplace_back([&, id] {
            for (int i = 0; i < 20000; ++i) {
                LiveRank rank(country.data);
                if (rank.actual() != 2) ++wrong[id];
                rank.set(id);
            }
        });
    for (auto& t : threads) t.join();
    CHECK(wrong[0] == 0 && wrong[1] == 0);
    CHECK(country.rank() == 2);
}
