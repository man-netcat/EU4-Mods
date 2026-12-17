#include "engine_api.h"
#include "shim_country.h"

namespace consolecmd {
void* EngineApi::countryByIndex(int idx, int* countOut) const {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    return shimcommon::countryByIndexAt(db, OFF_DB_COUNTRIES, OFF_DB_COUNTRYCOUNT, idx, countOut);
}


EngineApi::TagResolve EngineApi::resolveTagCountry(const std::vector<CString>& args, int pos) const {
    uint64_t word = getTagHelper(args, pos);
    int16_t idx = (int16_t)((word >> 32) & 0xffff);
    return {word, idx, countryByIndex(idx)};
}
} // namespace consolecmd
