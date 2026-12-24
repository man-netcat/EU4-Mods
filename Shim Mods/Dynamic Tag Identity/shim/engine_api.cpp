#include "engine_api.h"
#include "shim_country.h"

namespace dynname {

void* countryByIndexImpl(int idx, int* countOut) {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    return shimcommon::countryByIndexAt(db, OFF_DB_COUNTRIES, OFF_DB_COUNTRYCOUNT, idx, countOut);
}

static CString fromTable(uintptr_t getter, const TagObj& tag) {
    const void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    return db ? *reinterpret_cast<Fn_DbGetText>(getter)(db, tagWord(&tag)) : CString();
}
CString tableNameImpl(const TagObj& tag) { return fromTable(ADDR_DbGetName, tag); }
CString tableAdjectiveImpl(const TagObj& tag) { return fromTable(ADDR_DbGetAdjective, tag); }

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

int colonialParentImpl(const void* country) {
    const char* c = static_cast<const char*>(country);
    if (!c || !c[OFF_COUNTRY_IS_COLONY]) return -1; // the last byte of the parent's tag word
    return *reinterpret_cast<const int16_t*>(c + OFF_COUNTRY_COLONIAL_PARENT + 4);
}

// CCountry::GetRulingDynasty without its question for the government.
const void* RulerApi::dynasty(const void* country) const {
    const auto seat = [country](size_t offset) -> const void* {
        const void* m = country ? *reinterpret_cast<const void* const*>((const char*)country + offset) : nullptr;
        if (!m) return nullptr;
        using Fn_Exists = bool (*)(const void*);
        const char* vtable = *reinterpret_cast<const char* const*>(m);
        return (*reinterpret_cast<const Fn_Exists*>(vtable + VTABLE_MONARCH_EXISTS_OFF))(m) ? m : nullptr;
    };
    const void* who = seat(OFF_COUNTRY_MONARCH);
    if (!who || isRegent(who, false)) who = seat(OFF_COUNTRY_HEIR);
    return who ? getDynasty(who) : nullptr;
}

} // namespace dynname
