#pragma once
#include <cstddef>
#include <cstdint>

// Shared country-DB walk (identical logic in both shims):
// dbInstance points at CCountryDataBase (already dereferenced from
// the _pInstance slot by the caller); countriesOff/countOff are the
// CCountryDataBase layout offsets (0xf8 / 0xe0 on EU4 1.37.5.0).
namespace shimcommon {
void* countryByIndexAt(void* dbInstance, size_t countriesOff, size_t countOff,
                       int idx, int* countOut = nullptr);
} // namespace shimcommon
