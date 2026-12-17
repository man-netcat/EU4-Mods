#include "engine_api.h"
#include "shim_country.h"

namespace dynname {

void* countryByIndexImpl(int idx, int* countOut) {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    return shimcommon::countryByIndexAt(db, OFF_DB_COUNTRIES, OFF_DB_COUNTRYCOUNT, idx, countOut);
}

// Total development from the engine's cached per-religion dev array
// (CCountry dev array -> int[religion] CFixedPoint, scaled x1000: verified
// in-game OLD arr[1]=7000 for dev 7). Used only for the >100 dev tier
// step on offset tags (EU4 has no county->duchy step for them; dev is
// the reachable EU5-tier equivalent).
int countryDevelopmentImpl(const void* country, int religionCount) {
    if (!country) return 0;
    const int* arr = *reinterpret_cast<const int* const*>((const char*)country + OFF_COUNTRY_DEVARRAY);
    if (!arr) return 0;
    long long sum = 0;
    for (int i = 0; i < religionCount; ++i) {
        int v = arr[i];
        if (v < 0) v = 0;
        if (v > 2000000) v = 2000000;
        sum += v;
    }
    return (int)(sum / 1000);
}

} // namespace dynname
