#include "shim_country.h"

namespace shimcommon {

void* countryByIndexAt(void* db, size_t countriesOff, size_t countOff, int idx, int* countOut) {
    if (!db) return nullptr;
    void** countries = *reinterpret_cast<void***>((char*)db + countriesOff);
    int count = *reinterpret_cast<int32_t*>((char*)db + countOff);
    if (countOut) *countOut = count;
    if (!countries || idx < 0 || idx >= count) return nullptr;
    return countries[idx];
}

} // namespace shimcommon
