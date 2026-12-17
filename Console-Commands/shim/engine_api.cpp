#include "engine_api.h"

namespace consolecmd {
void* EngineApi::countryByIndex(int idx, int* countOut) const {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    if (!db) return nullptr;
    void** countries = *reinterpret_cast<void***>((char*)db + OFF_DB_COUNTRIES);
    int count = *reinterpret_cast<int32_t*>((char*)db + OFF_DB_COUNTRYCOUNT);
    if (countOut) *countOut = count;
    if (!countries || idx < 0 || idx >= count) return nullptr;
    return countries[idx];
}


EngineApi::TagResolve EngineApi::resolveTagCountry(const std::vector<CString>& args, int pos) const {
    uint64_t word = getTagHelper(args, pos);
    int16_t idx = (int16_t)((word >> 32) & 0xffff);
    return {word, idx, countryByIndex(idx)};
}
} // namespace consolecmd
