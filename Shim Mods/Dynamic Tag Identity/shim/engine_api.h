#pragma once
#include "types.h"
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace dynname {

// ---- engine addresses (EU4 v1.37.5.0 Linux, verified by nm/objdump) ----
inline constexpr uintptr_t ADDR_GetName          = 0xf549c0; // CCountryTag::GetName(bool,bool,bool) const
inline constexpr uintptr_t ADDR_GetAdjective     = 0xf54ab6; // CCountryTag::GetAdjective() const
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
inline constexpr uintptr_t ADDR_NeedsUpdate      = 0x1c455a8; // CFlagTexturemap::NeedsUpdate(CString const&, CArray<CString> const&)
inline constexpr uintptr_t ADDR_VFSEnumFiles     = 0x2551f4a; // VFSGetEnumeratedFiles(char const*, CArray<CString>&, char const*, char const*, int)
inline constexpr uintptr_t ADDR_GetGovernmentName = 0xffdf6c; // CCountry::GetGovernmentName() const
inline constexpr uintptr_t ADDR_VFSGetLoc2       = 0x2551926; // VFSGetFileLocation2
inline constexpr uintptr_t ADDR_AddTexture       = 0x22a8504; // texture handler AddTexture
inline constexpr uintptr_t ADDR_GetTextureByIdx  = 0x22a8a2e; // texture handler GetTexture(idx)

// CCountry layout offsets (verified in CCountryTag::GetName disassembly)
inline constexpr size_t OFF_COUNTRY_OVERRIDEKEY  = 0x2638; // CString m_sNameOverrideKey
inline constexpr size_t OFF_COUNTRY_RANK         = 0x2838; // government rank field
// CCountryDataBase layout
inline constexpr size_t OFF_DB_COUNTRIES         = 0xf8;   // CCountry** array
inline constexpr size_t OFF_DB_COUNTRYCOUNT      = 0xe0;   // int (compared against sign-extended tag index)

using Fn_GetName      = const CString* (*)(const TagObj*, bool, bool, bool);
using Fn_GetAdjective = const CString* (*)(const TagObj*);
using Fn_GetLocKey    = CString (*)(const void* entry, const void* scope);
using Fn_PdxLocalize  = CString (*)(const char* key, const void* pairs, int);
using Fn_ScopeCtor    = void (*)(void* scope, uint64_t tag, int, int);
using Fn_ScopeSetTag  = void (*)(void* scope, uint64_t tag);
using Fn_ScopeDtor    = void (*)(void* scope);
using Fn_CountryBool  = bool (*)(const void* country);
using Fn_GetGovernmentName = const CString* (*)(const void*);
using Fn_VFSEnum      = void (*)(const char* dir, std::vector<CString>& out, const char* ext, const char* sub, int flags);
using Fn_VFSGetLoc2   = CString (*)(const CString&);
using Fn_AddTexture   = int (*)(void*, const CString&, bool, bool, bool, bool, bool, bool, bool, unsigned int);
using Fn_GetTextureByIdx = void* (*)(void*, int);
using Fn_NeedsUpdate  = bool (*)(void* self, const CString& folder, std::vector<CString>* files);

// Anti-corruption layer over the engine ABI: every hardcoded address
// and engine struct offset lives here, behind typed members. Shim
// modules depend on this interface, never on raw addresses.
struct EngineApi {
    Fn_GetLocKey getLocKey = reinterpret_cast<Fn_GetLocKey>(ADDR_GetLocKey);
    Fn_PdxLocalize pdxLocalize = reinterpret_cast<Fn_PdxLocalize>(ADDR_PdxLocalize);
    Fn_ScopeCtor scopeCtor = reinterpret_cast<Fn_ScopeCtor>(ADDR_ScopeCtor);
    Fn_ScopeDtor scopeDtor = reinterpret_cast<Fn_ScopeDtor>(ADDR_ScopeDtor);
    Fn_ScopeSetTag scopeSetTag = reinterpret_cast<Fn_ScopeSetTag>(ADDR_ScopeSetTag);
    Fn_CountryBool shouldUseCustom = reinterpret_cast<Fn_CountryBool>(ADDR_ShouldUseCustom);
    Fn_CountryBool isRevolutionary = reinterpret_cast<Fn_CountryBool>(ADDR_IsRevolutionary);
    Fn_GetGovernmentName getGovernmentName = reinterpret_cast<Fn_GetGovernmentName>(ADDR_GetGovernmentName);
    Fn_VFSGetLoc2 vfsGetLoc2 = reinterpret_cast<Fn_VFSGetLoc2>(ADDR_VFSGetLoc2);
    Fn_VFSEnum vfsEnum = reinterpret_cast<Fn_VFSEnum>(ADDR_VFSEnumFiles);
    Fn_AddTexture addTexture = reinterpret_cast<Fn_AddTexture>(ADDR_AddTexture);
    Fn_GetTextureByIdx getTextureByIndex = reinterpret_cast<Fn_GetTextureByIdx>(ADDR_GetTextureByIdx);

    void* countryByIndex(int idx, int* countOut = nullptr) const;
    void* gameState() const { return *reinterpret_cast<void* const*>(ADDR_GameStateInst); }
    int countryRank(const void* country) const {
        return *reinterpret_cast<const int*>((const char*)country + OFF_COUNTRY_RANK);
    }
    void setCountryRank(void* country, int r) const {
        *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK) = r;
    }
    // Total development from the cached per-religion dev array.
    int countryDevelopment(const void* country, int religionCount) const;
    // Mod root via VFS (tools/flag_manifest.txt location, dir part).
    std::string discoverModRoot() const;
};

} // namespace dynname
