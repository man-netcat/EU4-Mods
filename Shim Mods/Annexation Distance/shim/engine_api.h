#pragma once
#include <cstddef>
#include <cstdint>

// EU4 v1.37.5.0 Linux (non-PIE) addresses/offsets for Annexation Distance.
// Verified against the shipped binary via nm/objdump (Dec 2026).
namespace annexdist {

// CAnnexRelation::ProgressOneStep() — monthly annexation tick; progress
// int (thousandths) lives at +0x40 on the relation object.
inline constexpr uintptr_t ADDR_ProgressOneStep = 0x16aa1c0ULL;

// CCountryDataBase::_pInstance slot; instance layout (shared with other
// collection shims): countries array at +0xf8, count at +0xe0.
inline constexpr uintptr_t ADDR_CountryDataBasePtr = 0x2fc52f8ULL;
inline constexpr size_t COUNTRIES_OFF = 0xf8;
inline constexpr size_t COUNT_OFF = 0xe0;

// CCountry layout
inline constexpr size_t COUNTRY_CAPITAL_OFF = 0x14a8;  // int32 province id

// CAnnexRelation layout (from ProgressOneStep disassembly)
inline constexpr size_t REL_OVERLORD_IDX_OFF = 0x10;   // int16 country index
inline constexpr size_t REL_SUBJECT_IDX_OFF = 0x18;    // int16 country index
inline constexpr size_t REL_PROGRESS_OFF = 0x40;       // int32, thousandths

}  // namespace annexdist
