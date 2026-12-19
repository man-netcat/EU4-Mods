#pragma once
#include <cstddef>
#include <cstdint>

// EU4 v1.37.5.0 Linux (non-PIE) addresses for the support-independence
// crash guard. Verified against the shipped binary via nm/objdump.
namespace suppindfix {

// CSupportIndependence (vanilla EU4 bug): peace-treaty annexation of a
// country involved in an active support-independence relation crashes
// in OnDisable — ClearRelations/Transfer removes the relation first
// (RemActive frees it), then OnDisable dereferences the freed object
// at this+0x10. Canonical trigger: Athens (ATH), an Ottoman vassal with
// independence supported, being fully annexed by the Ottomans.
inline constexpr uintptr_t ADDR_SI_OnDisable = 0x1698dfeULL;  // stolen 9
inline constexpr uintptr_t ADDR_SI_Link = 0x1698d68ULL;       // stolen 11
inline constexpr uintptr_t ADDR_SI_OnEnable = 0x1698deeULL;   // stolen 9
inline constexpr uintptr_t ADDR_SI_D0 = 0x16ad8ecULL;         // stolen 9 (deleting dtor)

// CCountryDataBase::_pInstance slot; instance layout (shared with other
// collection shims): countries array at +0xf8, count at +0xe0.
inline constexpr uintptr_t ADDR_CountryDataBasePtr = 0x2fc52f8ULL;
inline constexpr size_t COUNTRIES_OFF = 0xf8;
inline constexpr size_t COUNT_OFF = 0xe0;

// CSupportIndependence layout (from Link/OnDisable disassembly):
// int16 overlord country index at +0x10, subject index at +0x18.
inline constexpr size_t SI_OVERLORD_IDX_OFF = 0x10;
inline constexpr size_t SI_SUBJECT_IDX_OFF = 0x18;

}  // namespace suppindfix
