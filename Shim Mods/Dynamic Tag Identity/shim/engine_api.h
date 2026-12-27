#pragma once
#include "types.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace dynname {

// ---- engine addresses (EU4 v1.37.5.0 Linux, verified by nm/objdump) ----
inline constexpr uintptr_t ADDR_GetName          = 0xf549c0; // CCountryTag::GetName(bool,bool,bool) const
inline constexpr uintptr_t ADDR_GetDisplayedNameAndRank = 0x1091f7e; // CCountry::GetDisplayedNameAndRank(bool) const -> CString via sret; composes "$RANK$ of $COUNTRY$" (tooltip contexts)
inline constexpr uintptr_t ADDR_DiploView_OnDailyUpdate = 0x1a8c142; // CCountryDiplomacyView::OnDailyUpdate()
inline constexpr uintptr_t ADDR_InstantTextBox_ChangeString = 0x208b442; // CInstantTextBox::ChangeString(CString const&, bool)
// CCountryDiplomacyView layout (verified in OnDailyUpdate disassembly):
// window object ptr at +0x108 (GetObjectByName is vcall slot +0xc0),
// displayed country index (int16) at +0x20c.
inline constexpr size_t OFF_DIPLOVIEW_WINDOW = 0x108;
inline constexpr size_t OFF_DIPLOVIEW_COUNTRYIDX = 0x20c;
inline constexpr size_t VTABLE_GETOBJECTBYNAME_OFF = 0xc0;
inline constexpr uintptr_t ADDR_GetAdjective     = 0xf54ab6; // CCountryTag::GetAdjective() const
inline constexpr uintptr_t ADDR_DbGetName        = 0xf52b00; // CCountryDataBase::GetName(CCountryTag) const: the name table
inline constexpr uintptr_t ADDR_DbGetAdjective   = 0xf53988; // CCountryDataBase::GetAdjective(CCountryTag) const
inline constexpr uintptr_t ADDR_DbSetCountryName  = 0xf53a32; // CCountryDataBase::SetCountryName: stores every name in that table
inline constexpr uintptr_t ADDR_GetColonialNationName = 0x11381d4; // NDynamicCountries::GetColonialNationName: a new colony's name and adjective
inline constexpr uintptr_t ADDR_GetLocKey        = 0x112a298; // CCustomizableLocalisation::GetLocalisationKey(CEventScope&) const
inline constexpr uintptr_t ADDR_ScopeCtor        = 0xd96534; // CEventScope::CEventScope(CCountryTag,int,int)
inline constexpr uintptr_t ADDR_ScopeDtor        = 0xd95756; // CEventScope::~CEventScope()
inline constexpr uintptr_t ADDR_ScopeSetTag      = 0x1388cf4; // CEventScope::SetCountryTag(CCountryTag)
inline constexpr uintptr_t ADDR_PdxLocalize      = 0x1feeaaf; // PdxLocalizeAndReplace(char const*, CPdxLocalizeKeyValuePair const*, int)
inline constexpr uintptr_t ADDR_ShouldUseCustom  = 0xfa5508; // CCountry::ShouldUseCustomName() const
inline constexpr uintptr_t ADDR_IsRevolutionary  = 0xfdfbc6; // CCountry::IsRevolutionary() const
inline constexpr uintptr_t ADDR_CountryDBInst    = 0x2fc52f8; // CCountryDataBase::_pInstance (void**)
inline constexpr uintptr_t ADDR_GameStateInst    = 0x2fca490; // CCurrentGameState::_pInstance (void**)
inline constexpr size_t OFF_GS_PROVINCES_BEGIN   = 0x1c60; // CProvince** begin
inline constexpr size_t OFF_GS_PROVINCES_END     = 0x1c68; // CProvince** end
inline constexpr size_t OFF_GS_PROVBASE          = 0x1c78; // CProvince array base (stride below)
inline constexpr size_t PROVINCE_STRIDE          = 0x2d20;
inline constexpr size_t OFF_PROVINCE_OWNER       = 0x448;  // CCountryTag word (chars + index)
inline constexpr uintptr_t ADDR_CustLocDBInst    = 0x2fc5770; // CCustomizableLocalisationDatabase::_pInstance (void**)
inline constexpr uintptr_t ADDR_GetFlag          = 0x1c45524; // CFlagTexturemap::GetFlag(int) const
inline constexpr uintptr_t ADDR_TagIndexToTexIdx = 0x1c4555c; // CFlagTexturemap::TagIndexToTextureIndex(int) const
inline constexpr uintptr_t ADDR_GetMatrixDim     = 0x1c4556a; // CFlagTexturemap::GetMatrixDimensions(int) const
inline constexpr uintptr_t ADDR_GetTexture       = 0x1c4558e; // CFlagTexturemap::GetTexture(int) const
inline constexpr uintptr_t ADDR_HasFlag          = 0x1c4b93a; // CFlagTexturemap::HasFlag(int) const
inline constexpr uintptr_t ADDR_ShouldRenderCustomFlag = 0x104df8a; // CCountry::ShouldRenderCustomFlag(bool, bool) const
// Colonial nations: EU4 draws the overlord's flag with one half painted.
inline constexpr uintptr_t ADDR_ShouldRenderColonialFlag = 0x104dfe2; // CCountry::ShouldRenderNonCustomizedColonialNationFlag() const
inline constexpr uintptr_t ADDR_HasFlagBeenCustomized = 0x1112042; // CCountryColors::HasFlagBeenCustomized() const
inline constexpr size_t OFF_COUNTRY_IS_COLONY = 0xba7;     // bool, read by ShouldRenderNonCustomizedColonialNationFlag
inline constexpr size_t OFF_COUNTRY_TAG_KIND = 0x22;       // byte in the tag word
inline constexpr unsigned char TAG_KIND_COLONY = 1;
inline constexpr size_t OFF_COUNTRY_COLONIAL_PARENT = 0xba0; // tag word; stays when the colony breaks away
inline constexpr size_t OFF_COUNTRY_COLORS = 0x24e0;       // CCountryColors
inline constexpr size_t OFF_COLORS_MAP_RED = 0x1c;         // GetMapColor()'s red, green and blue (float)
inline constexpr uintptr_t ADDR_MapFlagBegin = 0x1e63ece;  // UpdateFlagUserData (3D flags on the map)
inline constexpr uintptr_t ADDR_MapFlagColonialRet = 0x1e63f65;
inline constexpr uintptr_t ADDR_MapFlagDimensionsRet = 0x1e64114;
inline constexpr uintptr_t ADDR_MapFlagUvRet = 0x1e6412b;
inline constexpr uintptr_t ADDR_BitmapFlagColonialJump = 0x1c1efaa; // CEU3BitmapFont::RenderFlag, "not a colony's flag"
inline constexpr uintptr_t ADDR_TextFlagWidth = 0x1c1f47a; // CEU3BitmapFont::GetFlagWidth: how far text moves on after a flag
inline constexpr uintptr_t ADDR_BitmapFlagCustomRet = 0x1c1eb51;
inline constexpr uintptr_t ADDR_BitmapParentFlagCustomRet = 0x1c1eb9f;
inline constexpr uintptr_t ADDR_CountryButtonFlagCustomRet = 0x1c35455;
inline constexpr uintptr_t ADDR_BitmapFlagAtlasBegin = 0x1c1ebf9;
inline constexpr uintptr_t ADDR_BitmapFlagAtlasEnd = 0x1c1ec4c;
inline constexpr uintptr_t ADDR_ShieldFlagAtlasBegin = 0x1ee161e;
inline constexpr uintptr_t ADDR_ShieldFlagAtlasEnd = 0x1ee16cb;
inline constexpr uintptr_t ADDR_GetGovernmentName = 0xffdf6c; // CCountry::GetGovernmentName() const
inline constexpr uintptr_t ADDR_PossibleRivalEntryCtor = 0x1a6ce70; // CPossibleRivalEntry ctor (rival selection list)
inline constexpr uintptr_t ADDR_LabelNationNameCallRet = 0x1a8c27e; // GetName return in CCountryDiplomacyView::OnDailyUpdate (diplomacy header)
inline constexpr uintptr_t ADDR_PossibleRivalEntryCtorEnd = 0x1a6db7e; // CPossibleRivalEntry::Disable start
inline constexpr uintptr_t ADDR_BadboyList = 0x1064bfe; // CCountry::GetCountryBadboyList (who minds the aggressive expansion)
inline constexpr uintptr_t ADDR_BadboyListEnd = 0x10660f8;
inline constexpr uintptr_t ADDR_BadboyAlliesSeparator = 0x10653db; // "  " between the allies that would leave
inline constexpr uintptr_t ADDR_BadboyCoalitionSeparator = 0x1065998; // the same between coalition candidates
inline constexpr uintptr_t ADDR_DeclareWarAllyEntryCtor = 0x1a7206a; // CDeclareWarDialogueAllyEntry ctor (declare-war ally/enemy entries)
inline constexpr uintptr_t ADDR_DeclareWarAllyEntryNameCallRet = 0x1a7226f; // GetName return in that ctor (feeds the entry name textbox via ChangeString)
inline constexpr uintptr_t ADDR_VFSGetLoc2       = 0x2551926; // VFSGetFileLocation2
inline constexpr uintptr_t ADDR_VFSGetWriteDir   = 0x254efce; // VFSGetWriteDir(), the user folder
// Code that reads a country's name to edit, store or compare it, not to show
// it. It gets the game's own text: a title in it would come back as part of
// the name ("Duchy of Duchy of Warsaw"). begin/end are function starts.
struct CodeRange { uintptr_t begin, end; };
inline constexpr CodeRange NAME_STORING_CODE[] = {
    {0xf6cb7e, 0xf6cc4a},   // CCountryNameChange::Execute
    {0x1114d44, 0x1114e56}, // CCustomCountrySaveData ctor
    {0x1137be7, 0x1137c74}, // NDynamicCountries::ValidateCountryName: is the typed name taken
    {0x113ac38, 0x113ae3a}, // NDynamicCountries::CreateColonialNation: names in use
    {0x13e4e86, 0x13e77ec}, // CGameState::ChangeTags: names in use
    {0x19d8730, 0x19da120}, // CUpdateClientStateDialog: customise a subject
    {0x1db20a4, 0x1db21b8}, // CNationDesignerSaveView::Show: file name
    {0x1dbb362, 0x1dbceae}, // CNationDesignerView::UpdateFromCountry: the name box
};
inline bool storesName(uintptr_t caller) {
    for (const CodeRange& r : NAME_STORING_CODE)
        if (caller >= r.begin && caller < r.end) return true;
    return false;
}
inline constexpr uintptr_t ADDR_MapNameModeBegin = 0x1c29bd0; // SetMapNameMode range begin (map-name ctx)
inline constexpr uintptr_t ADDR_MapNameModeEnd   = 0x1c2c3b4; // SetMapNameMode range end (exclusive)
inline constexpr uintptr_t ADDR_MapNameToUpperCall = 0x1b5dcd4; // CString::ToUpper call in AddNameArea
inline constexpr uintptr_t ADDR_FlagWidthImm     = 0x1c333d7; // CEU3Graphics ctor flagWidth imm8
inline constexpr uintptr_t ADDR_TexWidthImm      = 0x1c333e2; // CEU3Graphics ctor texWidth imm8
inline constexpr uintptr_t ADDR_FlagRowDivisor   = 0x1c49405; // CreateTexturesFromDisc idiv register
inline constexpr uintptr_t ADDR_AddTexture       = 0x22a8504; // texture handler AddTexture
inline constexpr uintptr_t ADDR_GetTextureByIdx  = 0x22a8a2e; // texture handler GetTexture(idx)
inline constexpr uintptr_t ADDR_GetRulingDynasty = 0xff9434; // CCountry::GetRulingDynasty() const
inline constexpr uintptr_t ADDR_NullDynasty      = 0x2fc8100; // CNullDynasty::_pNullDynasty (CDynasty**)
inline constexpr uintptr_t ADDR_MonarchIsRegent  = 0x1686f6e; // CMonarch::IsRegent(bool) const
inline constexpr uintptr_t ADDR_MonarchGetDynasty = 0x168cebe; // CMonarch::GetDynasty() const

// CCountry layout offsets (verified in CCountryTag::GetName disassembly)
inline constexpr size_t OFF_COUNTRY_OVERRIDEKEY  = 0x2638; // CString m_sNameOverrideKey
inline constexpr size_t OFF_COUNTRY_TAGWORD      = 0x1c;    // CCountryTag word (chars + index)
inline constexpr size_t OFF_COUNTRY_MONARCH      = 0x1270;  // CMonarch* ruler (verified in GetRulingDynasty)
inline constexpr size_t OFF_COUNTRY_HEIR         = 0x1288;  // CMonarch* heir (verified in GetRulingDynasty)
inline constexpr size_t VTABLE_MONARCH_EXISTS_OFF = 0x60;   // CMonarch: false for the placeholder of an empty seat
inline constexpr size_t OFF_COUNTRY_DEVARRAY     = 0x20c0;  // per-religion dev array ptr (x1000 fixed point)
inline constexpr size_t OFF_TEXMAP_IN_GRAPHICS   = 0x32608; // CFlagTexturemap embedded in CEU3Graphics
inline constexpr size_t OFF_GRAPHICS_TEXHANDLER  = 0x458;   // texture handler ptr in CEU3Graphics
inline constexpr size_t OFF_TEXMAP_HASFLAGARRAY  = 0x00;    // bool per-tag array (HasFlag)
inline constexpr size_t OFF_TEXMAP_TEXTURES_BEGIN = 0x18;  // TextureData* array begin
inline constexpr size_t OFF_TEXMAP_TEXTURES_END   = 0x20;  // TextureData* array end
inline constexpr size_t OFF_TEXMAP_TAGTEXARRAY   = 0x30;    // int per-tag texture-slot array
inline constexpr size_t OFF_TEXMAP_TAGINDEX_DIVISOR = 0x58; // divisor applied to tag->texture values
inline constexpr size_t OFF_TEXMAP_FIELD34       = 0x34;    // texmap field (guard debug log)
inline constexpr size_t OFF_TEXMAP_FIELD38       = 0x38;    // texmap field (guard debug log)
inline constexpr size_t OFF_COUNTRY_RANK         = 0x2838; // government rank field
// CCountryDataBase layout
inline constexpr size_t OFF_DB_COUNTRIES         = 0xf8;   // CCountry** array
inline constexpr size_t OFF_DB_COUNTRYCOUNT      = 0xe0;   // int (compared against sign-extended tag index)

// Starting a bookmark without a mouse (capture/driver.cpp only)
inline constexpr uintptr_t ADDR_FrontEndVtable   = 0x275cfa8; // vtable for CFrontEnd
inline constexpr uintptr_t ADDR_FrontEndIdle     = 0x1c54670; // CFrontEnd::Idle(bool)
inline constexpr uintptr_t ADDR_InGameVtable     = 0x26619e8; // vtable for CInGameIdler
inline constexpr uintptr_t ADDR_InGameIdle       = 0x147b644; // CInGameIdler::Idle(bool)
inline constexpr uintptr_t ADDR_OpenSinglePlayer = 0x1c5b648; // CFrontEnd::OpenSinglePlayer()
inline constexpr uintptr_t ADDR_DateFromString   = 0x1378d94; // CEU3Date::CEU3Date(CString const&)
inline constexpr uintptr_t ADDR_SetupChangeDate  = 0x1c80fc2; // CGameSetup::ChangeDate(CEU3Date)
inline constexpr uintptr_t ADDR_SetupSelectCountry = 0x1c8bb6c; // CGameSetup::SelectCountry(CCountryTag const&, bool)
inline constexpr uintptr_t ADDR_SetupDoStart     = 0x1c8bcda; // CGameSetup::DoStart(), as for g_AutoStartTag
inline constexpr uintptr_t ADDR_Autosave         = 0x1287008; // EU4SaveGameHelper::Autosave()
inline constexpr size_t OFF_FRONTEND_VIEW        = 0x8e8;  // CFrontEndView::EViewState shown
inline constexpr size_t OFF_FRONTEND_VIEWS       = 0x8d0;  // its views
inline constexpr size_t OFF_VIEWS_SETUP          = 0x18;   // the lobby among them
inline constexpr size_t OFF_SETUP_AS_VIEW        = 0x20;   // CFrontEndView inside CGameSetup
inline constexpr size_t OFF_SETUP_DATE           = 0x2c8;  // CEU3Date shown in the lobby
inline constexpr int FRONTEND_VIEW_LOBBY         = 3;

// Colonies, client states, custom nations, ...: made up while playing. The
// tag word's byte 6 is its CountryType, 0 for the countries of the files.
inline bool isMadeUp(uint64_t tag) { return ((tag >> 48) & 0xff) != 0; }

// A live CCountry's own tag (CCountryTag at OFF_COUNTRY_TAGWORD).
inline TagObj tagOf(const void* country) {
    TagObj t;
    std::memcpy(&t, static_cast<const char*>(country) + OFF_COUNTRY_TAGWORD, sizeof t);
    return t;
}
inline std::string tagString(const TagObj& t) { return std::string(t.chars, strnlen(t.chars, sizeof t.chars)); }

using Fn_GetName      = const CString* (*)(const TagObj*, bool, bool, bool);
using Fn_GetDisplayedNameAndRank = void (*)(CString*, void*, bool); // sret, CCountry*, bool
using Fn_OnDailyUpdate = void (*)(void*);
using Fn_ChangeString = void (*)(void*, const CString&, bool);
using Fn_GetObjectByName = void* (*)(void*, const char*);
using Fn_GetAdjective = const CString* (*)(const TagObj*);
using Fn_DbGetText    = const CString* (*)(const void* db, uint64_t tag);
using Fn_TagText      = CString (*)(const TagObj&);
using Fn_DbSetCountryName = void (*)(void* db, uint64_t tag, const CString& name, bool renamed);
using Fn_GetColonialNationName = void (*)(uint64_t, uint64_t, const void* province, CString& name, CString& adjective);
using Fn_GetLocKey    = CString (*)(const void* entry, const void* scope);
using Fn_PdxLocalize  = CString (*)(const char* key, const void* pairs, int);
using Fn_ScopeCtor    = void (*)(void* scope, uint64_t tag, int, int);
using Fn_ScopeSetTag  = void (*)(void* scope, uint64_t tag);
using Fn_ScopeDtor    = void (*)(void* scope);
using Fn_CountryBool  = bool (*)(const void* country);
using Fn_GetGovernmentName = const CString* (*)(const void*);
using Fn_VFSGetLoc2   = CString (*)(const CString&);
using Fn_VFSGetWriteDir = const char* (*)();
using Fn_AddTexture   = int (*)(void*, const CString&, bool, bool, bool, bool, bool, bool, bool, unsigned int);
using Fn_GetTextureByIdx = void* (*)(void*, int);
using Fn_HasFlag     = bool (*)(const void* texmap, int tagIdx);
using Fn_ShouldRenderCustomFlag = bool (*)(void* country, bool allowCustom, bool skipRevolution);
using Fn_GetRulingDynasty = const void* (*)(const void* country);
using Fn_MonarchIsRegent = bool (*)(const void* monarch, bool);
using Fn_MonarchGetDynasty = const void* (*)(const void* monarch);
using Fn_CountryByIndex = void* (*)(int, int*);
using Fn_CountryDevelopment = int (*)(const void*, int);

// Default implementations (engine_api.cpp); facades hold them as
// replaceable function pointers so unit tests can substitute fakes.
void* countryByIndexImpl(int idx, int* countOut);
int countryDevelopmentImpl(const void* country, int religionCount);
int colonialParentImpl(const void* country);
CString tableNameImpl(const TagObj& tag);
CString tableAdjectiveImpl(const TagObj& tag);

// Anti-corruption layer over the engine ABI, split into domain
// facades. Every hardcoded address and engine struct offset lives
// in this header; shim modules depend on the one facade they need,
// never on raw addresses.
struct CountryApi {
    Fn_CountryBool shouldUseCustom = reinterpret_cast<Fn_CountryBool>(ADDR_ShouldUseCustom);
    Fn_CountryBool isRevolutionary = reinterpret_cast<Fn_CountryBool>(ADDR_IsRevolutionary);
    Fn_CountryByIndex countryByIndex = &countryByIndexImpl;
    Fn_CountryDevelopment countryDevelopment = &countryDevelopmentImpl;
    // A flag that EU4 paints from the player's or a revolution's colours.
    Fn_ShouldRenderCustomFlag drawsCustomFlag = reinterpret_cast<Fn_ShouldRenderCustomFlag>(ADDR_ShouldRenderCustomFlag);
    // Index of the country that founded this colony, or -1.
    int (*colonialParent)(const void* country) = &colonialParentImpl;
    // The game's name table. For a country that it makes up while playing
    // (colony, client state, trade city) this is the only place with its name.
    Fn_TagText tableName = &tableNameImpl;
    Fn_TagText tableAdjective = &tableAdjectiveImpl;
};
struct LocApi {
    Fn_PdxLocalize pdxLocalize = reinterpret_cast<Fn_PdxLocalize>(ADDR_PdxLocalize);
};
struct ScopeApi {
    Fn_GetLocKey getLocKey = reinterpret_cast<Fn_GetLocKey>(ADDR_GetLocKey);
    Fn_ScopeCtor scopeCtor = reinterpret_cast<Fn_ScopeCtor>(ADDR_ScopeCtor);
    Fn_ScopeDtor scopeDtor = reinterpret_cast<Fn_ScopeDtor>(ADDR_ScopeDtor);
    Fn_ScopeSetTag scopeSetTag = reinterpret_cast<Fn_ScopeSetTag>(ADDR_ScopeSetTag);
};
struct VfsApi {
    Fn_VFSGetLoc2 vfsGetLoc2 = reinterpret_cast<Fn_VFSGetLoc2>(ADDR_VFSGetLoc2);
    Fn_VFSGetWriteDir vfsGetWriteDir = reinterpret_cast<Fn_VFSGetWriteDir>(ADDR_VFSGetWriteDir);
};
struct TextureApi {
    Fn_AddTexture addTexture = reinterpret_cast<Fn_AddTexture>(ADDR_AddTexture);
    Fn_GetTextureByIdx getTextureByIndex = reinterpret_cast<Fn_GetTextureByIdx>(ADDR_GetTextureByIdx);
};
struct RankApi {
    Fn_GetGovernmentName getGovernmentName = reinterpret_cast<Fn_GetGovernmentName>(ADDR_GetGovernmentName);
};

struct RulerApi {
    Fn_MonarchIsRegent isRegent = reinterpret_cast<Fn_MonarchIsRegent>(ADDR_MonarchIsRegent);
    Fn_MonarchGetDynasty getDynasty = reinterpret_cast<Fn_MonarchGetDynasty>(ADDR_MonarchGetDynasty);
    // The dynasty of whoever rules, under any government: the heir's under a
    // regent, nullptr when there is nobody.
    const void* dynasty(const void* country) const;
};

struct EngineApi {
    CountryApi country;
    LocApi loc;
    ScopeApi scope;
    VfsApi vfs;
    TextureApi textures;
    RankApi ranks;
};

} // namespace dynname
