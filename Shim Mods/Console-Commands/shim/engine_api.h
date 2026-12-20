#pragma once
#include "common.h"
#include <cstddef>
#include <cstdint>
#include <vector>

namespace consolecmd {
constexpr uintptr_t ADDR_CountryDBInst     = 0x2fc52f8;
constexpr uintptr_t ADDR_GetTagHelper      = 0x19f09f8;
constexpr uintptr_t ADDR_CultureAccess     = 0xf4c518;
constexpr uintptr_t ADDR_GetCulture        = 0xf4d2de;
constexpr uintptr_t ADDR_SetPrimaryCulture = 0xfa82b2;
constexpr uintptr_t ADDR_ProvSetCulture    = 0x16115fc;
constexpr uintptr_t ADDR_GameStateInst     = 0x2fca490;
constexpr uintptr_t ADDR_TechDBAccess      = 0xdb2dbc;
constexpr uintptr_t ADDR_GetTechTable      = 0x1773a9c;
constexpr uintptr_t ADDR_TechSetLevel      = 0x1777a94;
constexpr uintptr_t ADDR_GovDBAccess       = 0x140a3ca;
constexpr uintptr_t ADDR_GovGetGovernment  = 0x140aa64;
constexpr uintptr_t ADDR_NullGovernment    = 0x140a380;
constexpr uintptr_t ADDR_SetGovernment     = 0x100f2a6;
constexpr uintptr_t ADDR_GrantIndependence = 0x10a4d76;
constexpr uintptr_t ADDR_SetGovernmentRank = 0xffd958;
constexpr size_t OFF_COUNTRY_RANK          = 0x2838;
constexpr size_t OFF_COUNTRY_OVERLORD      = 0x18d8;
constexpr uintptr_t ADDR_SetEmperorHRE     = 0x139709e;
constexpr uintptr_t ADDR_SetEmperorCelest  = 0x13a1c38;
constexpr uintptr_t ADDR_ReligionGetPapacy = 0x16aea62;
constexpr uintptr_t ADDR_PapacyCanPlay     = 0x16b093e;
constexpr uintptr_t ADDR_PapacyAccessInst  = 0x1685fde;
constexpr uintptr_t ADDR_PapacySetPope     = 0x1966584;
constexpr size_t OFF_GS_CELESTIAL_EMPIRE   = 0x1b20;
constexpr size_t OFF_GS_HRE_EMPIRE         = 0x15d8;
constexpr size_t OFF_COUNTRY_RELIGION      = 0xf10;
constexpr size_t OFF_DB_COUNTRIES          = 0xf8;
constexpr size_t OFF_DB_COUNTRYCOUNT       = 0xe0;
constexpr uintptr_t ADDR_VFSGetLoc2        = 0x2551926;
constexpr uintptr_t ADDR_NullCultureInst   = 0x2fc4f70;
constexpr uintptr_t ADDR_BearHasLandedEntry = 0x2f9dd78;
constexpr uintptr_t ADDR_BearArgString     = 0x2722d24;
constexpr size_t OFF_COUNTRY_TECHSTATUS    = 0x2448;
constexpr size_t OFF_GS_PROVINCES_BEGIN    = 0x1c60;
constexpr size_t OFF_GS_PROVINCES_END      = 0x1c68;
constexpr size_t OFF_GS_PROVBASE           = 0x1c78;
constexpr size_t PROVINCE_STRIDE           = 0x2d20;
constexpr size_t OFF_GS_DATE               = 0x1da0;
constexpr uintptr_t ADDR_CountryRefreshKnowledge = 0x1578e94; // CCountry::RefreshKnowledge(char const*)
constexpr uintptr_t ADDR_ProvSetController = 0x1646d92; // CProvince::SetController(CCountryTag, CEU3Date const&, bool, char const*)
constexpr uintptr_t ADDR_ProvConquer       = 0x1651fce;
constexpr uintptr_t ADDR_ProvAddAsCore     = 0x1657e66;
constexpr uintptr_t ADDR_CmdEntryTimerStop = 0x2f9eb38;
constexpr uintptr_t ADDR_CmdEntryCt        = 0x2f9ec78;
constexpr uintptr_t ADDR_CmdEntryPopupPauseAll = 0x2f9edb8;
constexpr uintptr_t ADDR_CmdEntryGuibounds = 0x2f9ee58;
constexpr uintptr_t ADDR_CmdEntryLeak            = 0x2f9e138;
constexpr uintptr_t ADDR_CmdEntryLeakGpu         = 0x2f9e1d8;
constexpr uintptr_t ADDR_CmdEntryWriteTest       = 0x2fa2238;
constexpr uintptr_t ADDR_CmdEntryTimerReset      = 0x2f9ea98;
constexpr uintptr_t ADDR_CmdEntryHelpHelp        = 0x2fa0078;
constexpr uintptr_t ADDR_CmdEntryTimerDump       = 0x2f9ebd8;
constexpr uintptr_t ADDR_CmdEntryTimerStart      = 0x2f9e8b8;
constexpr uintptr_t ADDR_CmdEntryTimerShow       = 0x2f9e958;
constexpr uintptr_t ADDR_CmdEntryTimerRestart    = 0x2f9e9f8;
constexpr uintptr_t ADDR_CmdEntryIdeaDump        = 0x2fa0578;

constexpr uintptr_t ADDR_ScriptedEffectDB        = 0x2fd5c00;
constexpr uintptr_t ADDR_NullScriptedEffect     = 0x2fd5bf8;
constexpr uintptr_t ADDR_GetScriptedEffect      = 0x16f18cc;
constexpr uintptr_t ADDR_ScriptedEffectCtor     = 0x197a4a8;
constexpr uintptr_t ADDR_ScriptedEffectDtor     = 0x197c2e4;
constexpr uintptr_t ADDR_BuildScriptedEffect    = 0x197a6c0;
constexpr uintptr_t ADDR_ValidateEffect         = 0x12a0f62;
constexpr uintptr_t ADDR_ExecuteEffect          = 0x12a0aaa;
constexpr uintptr_t ADDR_EventScopeCtor        = 0xd96534;
constexpr uintptr_t ADDR_EventScopeDtor        = 0xd95756;
constexpr uintptr_t ADDR_IsRevolutionary        = 0xfdfbc6;
constexpr uintptr_t ADDR_IsRandomForbidden      = 0x1ff9298;
constexpr uintptr_t ADDR_SetRandomForbidden     = 0x1ff9290;
constexpr size_t OFF_COUNTRY_TAGWORD            = 0x1c;
constexpr size_t SCRIPTED_EFFECT_SIZE           = 0x80;
constexpr size_t EVENT_SCOPE_SIZE               = 0xd0;

using Fn_GetTagHelper = uint64_t (*)(const std::vector<CString>&, int);
using Fn_CultureAccess = void* (*)();
using Fn_GetCulture = const void* (*)(const void* db, const CString& name);
using Fn_SetPrimaryCulture = void (*)(void* country, const void* culture, bool, bool);
using Fn_ProvSetCulture = void (*)(void* province, const void* culture, bool, bool);
using Fn_GameState = void* (*)();
using Fn_CountryRefreshKnowledge = void (*)(void* country, const char* reason);
using Fn_ProvSetController = void (*)(void* province, uint64_t tag, const void* date, bool, const char* reason);
using Fn_ProvConquer = void (*)(void* province, uint64_t tag, const void* date, const char* reason, bool, const void* params);
using Fn_ProvAddAsCore = void (*)(void* province, uint64_t tag, const void* date, bool);
using Fn_VFSGetLoc2 = CString (*)(const CString&);
using Fn_TechDBAccess = void* (*)();
using Fn_GetTechTable = const void* (*)(const void* db, const CString& name);
using Fn_TechSetLevel = void (*)(void* status, const void* table, int level, bool apply);
using Fn_GovDBAccess = void* (*)();
using Fn_GovGetGovernment = const void* (*)(const void* db, const CString& name);
using Fn_GetNullGovernment = const void* (*)();
using Fn_SetGovernment = void (*)(void* country, const void* gov, bool, bool);
using Fn_GrantIndependence = void (*)(void* country, bool, bool);
using Fn_SetEmperor = void (*)(void* empire, uint64_t tag, int reformStatus, bool, bool);
using Fn_ReligionGetPapacy = const void* (*)(const void* religion);
using Fn_PapacyCanPlay = bool (*)(const void* papacy);
using Fn_PapacyAccessInst = void* (*)(const void* papacy);
using Fn_PapacySetPope = void (*)(void* instData, uint64_t tag, bool);
using Fn_SetGovernmentRank = void (*)(void* country, int rank, bool, bool);
using Fn_CountryByIndex = void* (*)(int, int*);
using Fn_IsRevolutionary = bool (*)(const void* country);
enum class RevolutionResult { Applied, AlreadyRevolutionary, EffectUnavailable, Unchanged };
using Fn_EnactRevolution = RevolutionResult (*)(void* country);

void* countryByIndexImpl(int idx, int* countOut);
void* gameStateImpl();
bool verifyRevolutionApi();
RevolutionResult enactRevolutionImpl(void* country);

// Anti-corruption layer over the engine ABI, split into domain
// facades. Every hardcoded address lives here, behind typed
// members. Handler modules depend on the one facade they need,
// never on raw addresses.
struct CountryApi {
    Fn_GetTagHelper getTagHelper = reinterpret_cast<Fn_GetTagHelper>(ADDR_GetTagHelper);
    Fn_CountryByIndex countryByIndex = &countryByIndexImpl;
    struct TagResolve { uint64_t word; int16_t idx; void* country; };
    TagResolve resolveTagCountry(const std::vector<CString>& args, int pos) const;
};
struct CultureApi {
    Fn_CultureAccess cultureAccess = reinterpret_cast<Fn_CultureAccess>(ADDR_CultureAccess);
    Fn_GetCulture getCulture = reinterpret_cast<Fn_GetCulture>(ADDR_GetCulture);
    Fn_SetPrimaryCulture setPrimaryCulture = reinterpret_cast<Fn_SetPrimaryCulture>(ADDR_SetPrimaryCulture);
    Fn_ProvSetCulture provSetCulture = reinterpret_cast<Fn_ProvSetCulture>(ADDR_ProvSetCulture);
};
struct TechApi {
    Fn_TechDBAccess techDBAccess = reinterpret_cast<Fn_TechDBAccess>(ADDR_TechDBAccess);
    Fn_GetTechTable getTechTable = reinterpret_cast<Fn_GetTechTable>(ADDR_GetTechTable);
    Fn_TechSetLevel techSetLevel = reinterpret_cast<Fn_TechSetLevel>(ADDR_TechSetLevel);
};
struct GovApi {
    Fn_GovDBAccess govDBAccess = reinterpret_cast<Fn_GovDBAccess>(ADDR_GovDBAccess);
    Fn_GovGetGovernment govGetGovernment = reinterpret_cast<Fn_GovGetGovernment>(ADDR_GovGetGovernment);
    Fn_GetNullGovernment getNullGovernment = reinterpret_cast<Fn_GetNullGovernment>(ADDR_NullGovernment);
    Fn_SetGovernment setGovernment = reinterpret_cast<Fn_SetGovernment>(ADDR_SetGovernment);
    Fn_GrantIndependence grantIndependence = reinterpret_cast<Fn_GrantIndependence>(ADDR_GrantIndependence);
    Fn_SetGovernmentRank setGovernmentRank = reinterpret_cast<Fn_SetGovernmentRank>(ADDR_SetGovernmentRank);
    Fn_EnactRevolution enactRevolution = &enactRevolutionImpl;
};
struct ImperialApi {
    Fn_SetEmperor setEmperorHRE = reinterpret_cast<Fn_SetEmperor>(ADDR_SetEmperorHRE);
    Fn_SetEmperor setEmperorCelest = reinterpret_cast<Fn_SetEmperor>(ADDR_SetEmperorCelest);
    Fn_ReligionGetPapacy religionGetPapacy = reinterpret_cast<Fn_ReligionGetPapacy>(ADDR_ReligionGetPapacy);
    Fn_PapacyCanPlay papacyCanPlay = reinterpret_cast<Fn_PapacyCanPlay>(ADDR_PapacyCanPlay);
    Fn_PapacyAccessInst papacyAccessInst = reinterpret_cast<Fn_PapacyAccessInst>(ADDR_PapacyAccessInst);
    Fn_PapacySetPope papacySetPope = reinterpret_cast<Fn_PapacySetPope>(ADDR_PapacySetPope);
};
struct ProvinceApi {
    Fn_GameState gameState = &gameStateImpl;
    Fn_CountryRefreshKnowledge refreshKnowledge = reinterpret_cast<Fn_CountryRefreshKnowledge>(ADDR_CountryRefreshKnowledge);
    Fn_ProvSetController setController = reinterpret_cast<Fn_ProvSetController>(ADDR_ProvSetController);
    Fn_ProvConquer conquer = reinterpret_cast<Fn_ProvConquer>(ADDR_ProvConquer);
    Fn_ProvAddAsCore addAsCore = reinterpret_cast<Fn_ProvAddAsCore>(ADDR_ProvAddAsCore);
};
struct VfsApi {
    Fn_VFSGetLoc2 vfsGetLoc2 = reinterpret_cast<Fn_VFSGetLoc2>(ADDR_VFSGetLoc2);
};

struct EngineApi {
    CountryApi country;
    CultureApi culture;
    TechApi tech;
    GovApi government;
    ImperialApi imperial;
    ProvinceApi province;
    VfsApi vfs;
};
} // namespace consolecmd
