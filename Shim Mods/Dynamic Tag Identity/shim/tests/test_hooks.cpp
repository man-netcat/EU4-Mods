// The code writer on a function of our own, and the hook tables against the
// real game binary.
#include "check.h"
#include "hooks.h"
#include <cstdlib>
#include <cstring>
#include <cxxabi.h>
#include <elf.h>
#include <fstream>
#include <iterator>
#include <map>
#include <sys/mman.h>

using namespace dynname;

namespace {
int (*g_original)(int);
int hookedAddOne(int x) { return 100 * g_original(x); }
} // namespace

void testCodeWriter() {
    // push rbx; pop rbx; mov eax,edi; inc eax; ret  -- across a page boundary
    const Bytes prologue = {0x53, 0x5b, 0x89, 0xf8, 0xff, 0xc0};
    auto* mem = static_cast<unsigned char*>(mmap(nullptr, 3 * 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                                                 MAP_PRIVATE | MAP_ANONYMOUS | MAP_32BIT, -1, 0));
    CHECK(mem != MAP_FAILED);
    unsigned char* code = mem + 2 * 4096 - 3;
    std::memcpy(code, prologue.data(), prologue.size());
    code[prologue.size()] = 0xc3;
    auto addOne = reinterpret_cast<int (*)(int)>(code);
    CHECK(addOne(4) == 5);

    CodeWriter writer;
    HookSpec hook{"addOne", (uintptr_t)code, prologue, reinterpret_cast<void*>(&hookedAddOne),
                  reinterpret_cast<void**>(&g_original)};
    HookSpec wrong = hook;
    wrong.prologue[0] = 0x55;
    CHECK(!writer.install(wrong));
    CHECK(addOne(4) == 5);
    CHECK(writer.install(hook));
    CHECK(addOne(4) == 500);
    CHECK(g_original(4) == 5);

    // Patches of one group happen together or not at all.
    unsigned char* data = mem + 64;
    data[0] = 1; data[1] = 2;
    const uintptr_t at = (uintptr_t)data;
    CHECK(!CodeWriter::apply({{"a", at, {1}, {9}}, {"b", at + 1, {7}, {9}}}));
    CHECK(data[0] == 1 && data[1] == 2);
    CHECK(CodeWriter::apply({{"a", at, {1}, {9}}, {"b", at + 1, {2}, {8}}}));
    CHECK(data[0] == 9 && data[1] == 8);
    munmap(mem, 3 * 4096);
}

namespace {
struct Person {
    const void* const* vtable;
    bool exists, regent;
    const char* dynasty;
};
bool personExists(const void* p) { return static_cast<const Person*>(p)->exists; }
} // namespace

void testRulerDynasty() {
    const void* vtable[VTABLE_MONARCH_EXISTS_OFF / sizeof(void*) + 1] = {};
    vtable[VTABLE_MONARCH_EXISTS_OFF / sizeof(void*)] = reinterpret_cast<const void*>(&personExists);
    RulerApi rulers;
    rulers.isRegent = [](const void* p, bool) { return static_cast<const Person*>(p)->regent; };
    rulers.getDynasty = [](const void* p) -> const void* { return static_cast<const Person*>(p)->dynasty; };

    static const char medici[] = "de' Medici", valois[] = "de Valois";
    Person ruler{vtable, true, false, medici}, heir{vtable, true, false, valois};
    std::vector<char> country(OFF_COUNTRY_HEIR + sizeof(void*));
    const auto seat = [&](size_t offset, const Person* p) { std::memcpy(&country[offset], &p, sizeof p); };
    CHECK(rulers.dynasty(nullptr) == nullptr);
    CHECK(rulers.dynasty(country.data()) == nullptr);
    seat(OFF_COUNTRY_MONARCH, &ruler);
    seat(OFF_COUNTRY_HEIR, &heir);
    CHECK(rulers.dynasty(country.data()) == medici);
    ruler.regent = true;
    CHECK(rulers.dynasty(country.data()) == valois);
    heir.exists = false;
    CHECK(rulers.dynasty(country.data()) == nullptr);
}

namespace {
struct Binary {
    std::string bytes;
    std::multimap<uintptr_t, std::string> symbols;

    explicit Binary(const std::string& path) {
        std::ifstream in(path, std::ios::binary);
        bytes.assign(std::istreambuf_iterator<char>(in), {});
        if (bytes.empty()) return;
        const auto* sections = at<Elf64_Shdr>(header().e_shoff);
        for (int i = 0; i < header().e_shnum; ++i) {
            if (sections[i].sh_type != SHT_SYMTAB) continue;
            const char* names = &bytes[sections[sections[i].sh_link].sh_offset];
            const auto* sym = at<Elf64_Sym>(sections[i].sh_offset);
            for (size_t n = sections[i].sh_size / sizeof *sym; n--; ++sym)
                if (sym->st_value) symbols.emplace(sym->st_value, names + sym->st_name);
        }
    }
    template <typename T> const T* at(size_t offset) const { return reinterpret_cast<const T*>(&bytes[offset]); }
    const Elf64_Ehdr& header() const { return *at<Elf64_Ehdr>(0); }
    const unsigned char* code(uintptr_t address) const {
        const auto* segment = at<Elf64_Phdr>(header().e_phoff);
        for (int i = 0; i < header().e_phnum; ++i, ++segment)
            if (segment->p_type == PT_LOAD && address >= segment->p_vaddr &&
                address < segment->p_vaddr + segment->p_filesz)
                return at<unsigned char>(address - segment->p_vaddr + segment->p_offset);
        return nullptr;
    }
    bool has(uintptr_t address, const Bytes& expected) const {
        const unsigned char* p = code(address);
        return p && std::memcmp(p, expected.data(), expected.size()) == 0;
    }
    bool named(uintptr_t address, const std::string& name) const {
        auto range = symbols.equal_range(address);
        for (auto it = range.first; it != range.second; ++it) {
            char* plain = abi::__cxa_demangle(it->second.c_str(), nullptr, nullptr, nullptr);
            const std::string symbol = plain ? plain : it->second;
            std::free(plain);
            if (symbol == name || symbol.compare(0, name.size() + 1, name + "(") == 0) return true;
        }
        return false;
    }
    // The function with this mangled name begins with these bytes.
    bool begins(const std::string& mangled, const Bytes& expected) const {
        for (const auto& [address, name] : symbols)
            if (name == mangled) return has(address, expected);
        return false;
    }
    // The call that returns to this address goes to that function.
    bool returnsFrom(uintptr_t address, uintptr_t function) const {
        const unsigned char* p = code(address - 5);
        int32_t rel = 0;
        if (!p || *p != 0xe8) return false;
        std::memcpy(&rel, p + 1, sizeof rel);
        return address + rel == function;
    }
};
} // namespace

void testGameBinary() {
    const char* game = std::getenv("EU4_GAME");
    const Binary eu4(std::string(game ? game : "") + "/eu4");
    if (eu4.bytes.empty()) {
        std::printf("game binary checks: SKIPPED (no $EU4_GAME/eu4)\n");
        return;
    }
    FlagStubState stub;
    auto hooks = nameHooks();
    for (auto& h : flagHooks(stub)) hooks.push_back(h);
    hooks.push_back(interfaceFlagHook());
    hooks.push_back(colonialFlagHook());
    for (const HookSpec& h : hooks) {
        if (!eu4.has(h.target, h.prologue)) std::fprintf(stderr, "prologue: %s\n", h.name);
        CHECK(eu4.has(h.target, h.prologue));
        CHECK(eu4.named(h.target, h.name));
    }
    auto patches = wideFlagAtlasPatches();
    patches.push_back(mapNameCasePatch());
    patches.push_back(colonialTextFlagPatch());
    patches.push_back(textFlagGapPatch());
    for (const BytePatch& p : badboyListPatches()) {
        patches.push_back(p);
        // Both are the address of a text.
        const auto text = [](const Bytes& b) { return uintptr_t(b[0] | b[1] << 8 | b[2] << 16 | b[3] << 24); };
        CHECK(eu4.has(text(p.expected), {' ', ' ', 0}));
        CHECK(eu4.has(text(p.replacement), {'\n', 0}));
    }
    for (const BytePatch& p : patches) CHECK(eu4.has(p.address, p.expected));
    CHECK(eu4.symbols.count(ADDR_BadboyListEnd) > 0);

    const std::pair<uintptr_t, const char*> called[] = {
        {ADDR_InstantTextBox_ChangeString, "CInstantTextBox::ChangeString"},
        {ADDR_GetLocKey, "CCustomizableLocalisation::GetLocalisationKey"},
        {ADDR_ScopeCtor, "CEventScope::CEventScope"},
        {ADDR_ScopeDtor, "CEventScope::~CEventScope"},
        {ADDR_ScopeSetTag, "CEventScope::SetCountryTag"},
        {ADDR_PdxLocalize, "PdxLocalizeAndReplace"},
        {ADDR_ShouldUseCustom, "CCountry::ShouldUseCustomName"},
        {ADDR_IsRevolutionary, "CCountry::IsRevolutionary"},
        {ADDR_HasFlagBeenCustomized, "CCountryColors::HasFlagBeenCustomized"},
        {ADDR_GetGovernmentName, "CCountry::GetGovernmentName"},
        {ADDR_NullDynasty, "CNullDynasty::_pNullDynasty"},
        {ADDR_MonarchIsRegent, "CMonarch::IsRegent"},
        {ADDR_MonarchGetDynasty, "CMonarch::GetDynasty"},
        {ADDR_VFSGetLoc2, "VFSGetFileLocation"},
        {ADDR_VFSGetWriteDir, "VFSGetWriteDir"},
        {ADDR_AddTexture, "CTextureHandler::AddTexture"},
        {ADDR_GetTextureByIdx, "CTextureHandler::GetTexture"},
        {ADDR_CountryDBInst, "CCountryDataBase::_pInstance"},
        {ADDR_GameStateInst, "CCurrentGameState::_pInstance"},
        {ADDR_CustLocDBInst, "CCustomizableLocalisationDatabase::_pInstance"},
        {ADDR_MapNameModeBegin, "CEU3GraphicalMap::SetMapNameMode"},
        {ADDR_MapNameModeEnd, "CEU3GraphicalMap::PostRender"},
        {ADDR_PossibleRivalEntryCtor, "CPossibleRivalEntry::CPossibleRivalEntry"},
        {ADDR_DeclareWarAllyEntryCtor, "CDeclareWarDialogueAllyEntry::CDeclareWarDialogueAllyEntry"},
        {ADDR_TextFlagWidth, "CEU3BitmapFont::GetFlagWidth"},
        {ADDR_BadboyList, "CCountry::GetCountryBadboyList"},
        {ADDR_DbGetName, "CCountryDataBase::GetName"},
        {ADDR_DbGetAdjective, "CCountryDataBase::GetAdjective"},
        {ADDR_PossibleRivalEntryCtorEnd, "CPossibleRivalEntry::Disable"}};
    for (const auto& [address, name] : called) {
        if (!eu4.named(address, name)) std::fprintf(stderr, "symbol: %s\n", name);
        CHECK(eu4.named(address, name));
    }
    // Each range is whole functions that ask for a country's name.
    const char* storing[] = {"CCountryNameChange::Execute", "CCustomCountrySaveData::CCustomCountrySaveData",
        "NDynamicCountries::ValidateCountryName", "NDynamicCountries::CreateColonialNation", "CGameState::ChangeTags",
        "CUpdateClientStateDialog::CUpdateClientStateDialog", "CNationDesignerSaveView::Show",
        "CNationDesignerView::UpdateFromCountry"};
    size_t n = 0;
    for (const CodeRange& r : NAME_STORING_CODE) {
        CHECK(n < std::size(storing) && eu4.named(r.begin, storing[n]));
        ++n;
        CHECK(eu4.symbols.count(r.end) > 0);
        bool asks = false;
        for (uintptr_t ret = r.begin + 5; ret < r.end && !asks; ++ret) asks = eu4.returnsFrom(ret, ADDR_GetName);
        CHECK(asks);
        CHECK(storesName(r.begin + 5) && !storesName(r.end));
    }
    CHECK(n == std::size(storing));
    CHECK(!storesName(ADDR_LabelNationNameCallRet) && !storesName(ADDR_MapNameModeBegin));
    CHECK(eu4.returnsFrom(ADDR_LabelNationNameCallRet, ADDR_GetName));
    CHECK(eu4.returnsFrom(ADDR_DeclareWarAllyEntryNameCallRet, ADDR_GetName));
    for (uintptr_t ret : {ADDR_BitmapFlagCustomRet, ADDR_BitmapParentFlagCustomRet, ADDR_CountryButtonFlagCustomRet})
        CHECK(eu4.returnsFrom(ret, ADDR_ShouldRenderCustomFlag));
    CHECK(eu4.returnsFrom(ADDR_MapFlagColonialRet, ADDR_ShouldRenderColonialFlag));
    CHECK(eu4.returnsFrom(ADDR_MapFlagDimensionsRet, ADDR_GetMatrixDim));
    CHECK(eu4.returnsFrom(ADDR_MapFlagUvRet, ADDR_GetFlag));
    // The fields that the flags of colonies are made from.
    constexpr unsigned char MAP_COLOR = 0x10, RED = 0x0c;
    CHECK(OFF_COLORS_MAP_RED == MAP_COLOR + RED);
    CHECK(eu4.begins("_ZNK14CCountryColors11GetMapColorEv", {0x48, 0x8d, 0x47, MAP_COLOR}));
    CHECK(eu4.begins("_ZNK6CColor6GetRedEv", {0xf3, 0x0f, 0x10, 0x47, RED}));
    CHECK(eu4.begins("_ZNK6CColor8GetGreenEv", {0xf3, 0x0f, 0x10, 0x47, RED + 4}));
    CHECK(eu4.begins("_ZNK6CColor7GetBlueEv", {0xf3, 0x0f, 0x10, 0x47, RED + 8}));
    CHECK(eu4.begins("_ZNK8CCountry17GetColonialParentEv",
                     {0x48, 0x8b, 0x87, OFF_COUNTRY_COLONIAL_PARENT & 0xff, OFF_COUNTRY_COLONIAL_PARENT >> 8, 0, 0}));
}
