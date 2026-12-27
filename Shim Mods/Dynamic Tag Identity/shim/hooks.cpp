#include "hooks.h"
#include "guard.h"
#include "log.h"
#include <cstdlib>
#include <cstring>
#include <new>

extern "C" {
void dynstub_GetFlag();
void dynstub_TagIndexToTextureIndex();
void dynstub_GetMatrixDimensions();
void dynstub_GetTexture();
void dynstub_HasFlag();
}

namespace dynname {
namespace {
NameResolver* g_names = nullptr;
Fn_GetName orig_GetName = nullptr;
Fn_GetAdjective orig_GetAdjective = nullptr;
Fn_GetDisplayedNameAndRank orig_GetDisplayedNameAndRank = nullptr;
Fn_GetColonialNationName orig_GetColonialNationName = nullptr;
Fn_DbSetCountryName orig_SetCountryName = nullptr;
Fn_OnDailyUpdate orig_OnDailyUpdate = nullptr;
Fn_GetRulingDynasty orig_GetRulingDynasty = nullptr;
Fn_ShouldRenderCustomFlag orig_ShouldRenderCustomFlag = nullptr;

bool hook_ShouldRenderCustomFlag(void* country, bool allowCustom, bool skipRevolution) {
    const bool native = orig_ShouldRenderCustomFlag(country, allowCustom, skipRevolution);
    if (!native) return false;
    const auto caller = reinterpret_cast<uintptr_t>(__builtin_return_address(0));
    try {
        if ((caller == ADDR_CountryButtonFlagCustomRet || caller == ADDR_BitmapFlagCustomRet ||
             caller == ADDR_BitmapParentFlagCustomRet) &&
            dynflag_runtimePtr->flags->hasRevolutionaryOverride(country))
            return false;
    } catch (...) {
        // Keep the native flag when rule evaluation or asset lookup fails.
    }
    return true;
}

// All of the engine's function again, so its original is never called: a colony
// that kept its flag shows its overlord's, half painted, unless it has one of ours.
Fn_CountryBool orig_ShouldRenderColonialFlag = nullptr;
bool hook_ShouldRenderColonialFlag(const void* country) {
    const auto caller = reinterpret_cast<uintptr_t>(__builtin_return_address(0));
    const char* c = static_cast<const char*>(country);
    if (!c[OFF_COUNTRY_IS_COLONY] || static_cast<unsigned char>(c[OFF_COUNTRY_TAG_KIND]) != TAG_KIND_COLONY ||
        reinterpret_cast<Fn_CountryBool>(ADDR_HasFlagBeenCustomized)(c + OFF_COUNTRY_COLORS))
        return false;
    if (caller == ADDR_MapFlagColonialRet) return true; // colonies have no cell in the atlas
    try {
        return !dynflag_runtimePtr->flags->hasColonialFlag(const_cast<void*>(country));
    } catch (...) {
        return true;
    }
}

// The caller tells where the name will be shown.
NameForm formFor(uintptr_t caller) {
    if (HookGuard::namingColony) return NameForm::Short;
    if (caller == ADDR_LabelNationNameCallRet) return NameForm::Header;
    if (caller == ADDR_DeclareWarAllyEntryNameCallRet) return NameForm::Short;
    if (caller >= ADDR_PossibleRivalEntryCtor && caller < ADDR_PossibleRivalEntryCtorEnd) return NameForm::Short;
    if (caller >= ADDR_BadboyList && caller < ADDR_BadboyListEnd) return NameForm::Short;
    if (caller >= ADDR_MapNameModeBegin && caller < ADDR_MapNameModeEnd) return NameForm::Map;
    return NameForm::Full;
}

const CString* hook_GetName(const TagObj* self, bool a, bool b, bool c) {
    const auto caller = reinterpret_cast<uintptr_t>(__builtin_return_address(0));
    try {
        const CString* dyn = storesName(caller) ? nullptr : g_names->resolve(self, formFor(caller));
        if (dyn) return dyn;
    } catch (...) {
        // Exception firewall: never throw through engine frames.
    }
    return orig_GetName(self, a, b, c);
}
const CString* hook_GetAdjective(const TagObj* self) {
    const auto caller = reinterpret_cast<uintptr_t>(__builtin_return_address(0));
    try {
        const CString* dyn = storesName(caller) ? nullptr : g_names->resolve(self, NameForm::Adjective);
        if (dyn) return dyn;
    } catch (...) {
        // Exception firewall: never throw through engine frames.
    }
    return orig_GetAdjective(self);
}

// Creating, renaming, the nation designer and loading a save all store the
// name here. Only the short name goes in; the title is made when it is shown.
void hook_SetCountryName(void* db, uint64_t tag, const CString& name, bool renamed) {
    CString shortName;
    try {
        if (isMadeUp(tag)) shortName = g_names->shortName(name);
    } catch (...) {
        shortName.clear();
    }
    orig_SetCountryName(db, tag, shortName.empty() ? name : shortName, renamed);
}

void hook_GetColonialNationName(uint64_t colony, uint64_t overlord, const void* province, CString& name,
                                CString& adjective) {
    HookGuard::Scope guard(HookGuard::namingColony);
    orig_GetColonialNationName(colony, overlord, province, name, adjective);
}

// CCountry::GetDisplayedNameAndRank composes "$RANK$ of $COUNTRY$" from
// GetGovernmentName + CCountryTag::GetName; with our full constructed
// name from GetName the tooltip reads "County of County of X". Its only
// callers are tooltip builders (CInGameIdler::GetInterfaceToolTip,
// CCountryDiplomacyView::GetToolTip), so return the full UI name here
// and skip the engine composition (which would also lose flavour-title
// words that differ from the EU4 govname word).
void hook_GetDisplayedNameAndRank(CString* out, void* self, bool b) {
    try {
        CString full;
        if (g_names->resolveFullForCountry(self, full)) {
            // sret object is uninitialised storage: construct, don't assign.
            new (out) CString(full);
            return;
        }
    } catch (...) {
        // Exception firewall: fall through to the engine original.
    }
    orig_GetDisplayedNameAndRank(out, self, b);
    NameResolver::dropSubjectLine(*out);
}

// After the engine updates the diplomacy view, replace the
// window_title text ("Diplomacy") with the full country name; the
// redundant label_nation beside the flag is parked offscreen in the
// mod gui, so the name lives only in the title banner.
void hook_OnDailyUpdate(void* self) {
    orig_OnDailyUpdate(self);
    try {
        g_names->applyDiplomacyTitle(self, orig_GetDisplayedNameAndRank);
    } catch (...) {
        // Exception firewall: vanilla title kept.
    }
}

// EU4 says that a republic has no dynasty, although its ruler has one ("Cosimo
// de' Medici"). EU5 asks the ruler, so our own entries do too; events, royal
// marriages and everything else in the game keep EU4's answer.
const void* hook_GetRulingDynasty(const void* country) {
    const void* native = orig_GetRulingDynasty(country);
    if (!HookGuard::inHook || native != *reinterpret_cast<const void* const*>(ADDR_NullDynasty)) return native;
    const void* own = RulerApi{}.dynasty(country);
    return own ? own : native;
}

template <typename F> void* code(F* f) { return reinterpret_cast<void*>(f); }

} // namespace

std::vector<HookSpec> nameHooks() {
    return {
        {"CCountryTag::GetName", ADDR_GetName, {0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x54, 0x53},
         code(hook_GetName), reinterpret_cast<void**>(&orig_GetName)},
        {"CCountryTag::GetAdjective", ADDR_GetAdjective, {0x41, 0x57, 0x41, 0x56, 0x53},
         code(hook_GetAdjective), reinterpret_cast<void**>(&orig_GetAdjective)},
        {"CCountry::GetDisplayedNameAndRank", ADDR_GetDisplayedNameAndRank, {0x41, 0x57, 0x41, 0x56, 0x53},
         code(hook_GetDisplayedNameAndRank), reinterpret_cast<void**>(&orig_GetDisplayedNameAndRank)},
        {"CCountryDiplomacyView::OnDailyUpdate", ADDR_DiploView_OnDailyUpdate,
         {0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55},
         code(hook_OnDailyUpdate), reinterpret_cast<void**>(&orig_OnDailyUpdate)},
        {"CCountry::GetRulingDynasty", ADDR_GetRulingDynasty, {0x41, 0x56, 0x53, 0x50, 0x48, 0x89, 0xfb},
         code(hook_GetRulingDynasty), reinterpret_cast<void**>(&orig_GetRulingDynasty)},
        {"CCountryDataBase::SetCountryName", ADDR_DbSetCountryName, {0x55, 0x41, 0x57, 0x41, 0x56},
         code(hook_SetCountryName), reinterpret_cast<void**>(&orig_SetCountryName)},
        {"NDynamicCountries::GetColonialNationName", ADDR_GetColonialNationName,
         {0x55, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55},
         code(hook_GetColonialNationName), reinterpret_cast<void**>(&orig_GetColonialNationName)},
    };
}

std::vector<HookSpec> flagHooks(FlagStubState& stub) {
    return {
        {"CFlagTexturemap::GetFlag", ADDR_GetFlag, {0x89, 0xf0, 0x48, 0x8b, 0x4f, 0x18},
         code(dynstub_GetFlag), &stub.origGetFlag},
        {"CFlagTexturemap::TagIndexToTextureIndex", ADDR_TagIndexToTexIdx, {0x89, 0xf0, 0x48, 0x8b, 0x4f, 0x30},
         code(dynstub_TagIndexToTextureIndex), &stub.origTagIndexToTextureIndex},
        {"CFlagTexturemap::GetMatrixDimensions", ADDR_GetMatrixDim, {0x89, 0xf0, 0x48, 0x8b, 0x4f, 0x18},
         code(dynstub_GetMatrixDimensions), &stub.origGetMatrixDimensions},
        {"CFlagTexturemap::GetTexture", ADDR_GetTexture, {0x89, 0xf0, 0x48, 0x8b, 0x4f, 0x18},
         code(dynstub_GetTexture), &stub.origGetTexture},
        {"CFlagTexturemap::HasFlag", ADDR_HasFlag, {0x89, 0xf0, 0x48, 0x8b, 0x0f},
         code(dynstub_HasFlag), &stub.origHasFlag},
    };
}

HookSpec interfaceFlagHook() {
    return {"CCountry::ShouldRenderCustomFlag", ADDR_ShouldRenderCustomFlag, {0x55, 0x53, 0x50, 0x8a, 0x47, 0x22},
            code(hook_ShouldRenderCustomFlag), reinterpret_cast<void**>(&orig_ShouldRenderCustomFlag)};
}

// The displaced code reads relative to its place: the original must not be called.
HookSpec colonialFlagHook() {
    return {"CCountry::ShouldRenderNonCustomizedColonialNationFlag", ADDR_ShouldRenderColonialFlag,
            {0x50, 0x48, 0x8b, 0x05, 0x0e, 0x73, 0xf7, 0x01}, code(hook_ShouldRenderColonialFlag),
            reinterpret_cast<void**>(&orig_ShouldRenderColonialFlag)};
}

void installAll(const char* exe, DynRuntime& runtime, NameResolver& names, FlagResolver& flags) {
    g_names = &names;
    static CodeWriter writer; // the trampolines live as long as the game
    logline("loaded into %s", exe);
    const auto hooks = nameHooks();
    const bool name = writer.install(hooks[0]), adjective = writer.install(hooks[1]);
    if (!name && !adjective) return; // another game version
    for (size_t i = 2; i < hooks.size(); ++i) writer.install(hooks[i]);
    for (const HookSpec& h : flagHooks(runtime.stub)) writer.install(h);

    // The map's 3D flags bind the atlas separately from the UV lookup. Only
    // the interface callers use the full texture/UV/dimensions path.
    if (runtime.stub.origGetFlag && runtime.stub.origGetMatrixDimensions && runtime.stub.origGetTexture)
        writer.install(interfaceFlagHook());
    // Without the patch a colony's own flag would be blank in texts.
    if (runtime.stub.origGetFlag && runtime.stub.origGetMatrixDimensions && runtime.stub.origGetTexture &&
        CodeWriter::apply({colonialTextFlagPatch()}))
        writer.install(colonialFlagHook());

    const auto off = [](const char* var, const char* value) {
        const char* v = getenv(var);
        return v && strcmp(v, value) == 0;
    };
    CodeWriter::apply(badboyListPatches());
    CodeWriter::apply({textFlagGapPatch()});
    if (!off("DYN_MAP_UPPER", "1")) CodeWriter::apply({mapNameCasePatch()});
    // DYNFLAGS_WIDE=0 keeps square cells (only for a build without the wide files).
    if (!off("DYNFLAGS_WIDE", "0")) flags.setWideAtlasReady(CodeWriter::apply(wideFlagAtlasPatches()));
}

} // namespace dynname
