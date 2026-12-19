#include "engine_api.h"
#include "shim_country.h"

namespace consolecmd {

void* gameStateImpl() {
    return *reinterpret_cast<void**>(ADDR_GameStateInst);
}

void* countryByIndexImpl(int idx, int* countOut) {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    return shimcommon::countryByIndexAt(db, OFF_DB_COUNTRIES, OFF_DB_COUNTRYCOUNT, idx, countOut);
}

CountryApi::TagResolve CountryApi::resolveTagCountry(const std::vector<CString>& args, int pos) const {
    uint64_t word = getTagHelper(args, pos);
    int16_t idx = (int16_t)((word >> 32) & 0xffff);
    return {word, idx, countryByIndex(idx, nullptr)};
}

} // namespace consolecmd
