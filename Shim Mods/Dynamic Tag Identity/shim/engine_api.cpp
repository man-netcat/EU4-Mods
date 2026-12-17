#include "engine_api.h"
#include "log.h"

namespace dynname {
void* EngineApi::countryByIndex(int idx, int* countOut) const {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    if (!db) return nullptr;
    void** countries = *reinterpret_cast<void***>((char*)db + OFF_DB_COUNTRIES);
    int count = *reinterpret_cast<int32_t*>((char*)db + OFF_DB_COUNTRYCOUNT);
    if (countOut) *countOut = count;
    if (!countries || idx < 0 || idx >= count) return nullptr;
    return countries[idx];
}


// Total development from the engine's cached per-religion dev array
// (CCountry+0x20c0 -> int[religion] CFixedPoint, scaled x1000: verified
// in-game OLD arr[1]=7000 for dev 7). Used only for the >100 dev tier
// step on offset tags (EU4 has no county->duchy step for them; dev is
// the reachable EU5-tier equivalent).
int EngineApi::countryDevelopment(const void* country, int religionCount) const {
    if (!country) return 0;
    const int* arr = *reinterpret_cast<const int* const*>((const char*)country + 0x20c0);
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

std::string EngineApi::discoverModRoot() const {
    CString loc = vfsGetLoc2(CString("tools/flag_manifest.txt"));
    std::string root = loc;
    auto slash = root.rfind('/');
    if (slash != std::string::npos && root.find(".txt") != std::string::npos) root = root.substr(0, slash);
    return root;
}
} // namespace dynname
