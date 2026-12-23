// Annexation Distance shim: makes subject annexation take longer the
// farther (in province/sea-tile hops) the subject's capital is from the
// overlord's capital.
//
// EU4's annexation progress is engine-internal with no script hooks for
// duration, so this is an LD_PRELOAD shim (like Dynamic Tag Identity /
// Console Commands). It hooks CAnnexRelation::ProgressOneStep (monthly
// annexation tick) and scales the progress delta it applied by
//   speed = 1 / (1 + hops / ANNEX_DIST_HOPS)
// where hops is the BFS distance between the two capitals over the
// province adjacency graph (land neighbours from provinces.bmp pixel
// adjacency — sea provinces are tiles too — plus straits from
// map/adjacencies.csv). Default ANNEX_DIST_HOPS=20: neighbouring
// capitals ≈ vanilla speed, 20 hops = half speed (2x time), cross-map
// ≈ 6x time. Diplo-power cost per month is unchanged (the engine spends
// it inside the original step), so distant annexations also cost more
// overall. The UI estimated-completion text is not rescaled in v1.
//
// The adjacency graph is built lazily on the first annex tick (game
// thread, engine fully up), mirroring Dynamic Tag Identity's proven
// provinces.bmp parsing (shim/geometry.cpp). If map files are missing,
// annexation stays vanilla.
#include "engine_api.h"
#include "shim_country.h"
#include "shim_log.h"

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <limits.h>
#include <queue>
#include <string>
#include <sys/mman.h>
#include <unistd.h>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace {

using ProgressFn = void (*)(void* self);
ProgressFn g_origProgress = nullptr;
double g_scaleHops = 20.0;
int g_logBudget = 20;

bool g_graphTried = false;
int g_maxProv = 0;
std::vector<std::vector<int>> g_adj;
std::unordered_map<long long, int> g_distCache;

bool rel32Fits(uintptr_t from, uintptr_t to) {
    int64_t d = (int64_t)to - (int64_t)(from + 5);
    return d >= INT32_MIN && d <= INT32_MAX;
}

unsigned char* allocTrampolinePage(uintptr_t target) {
    static const uintptr_t hints[] = {0x08000000, 0x10000000, 0x20000000,
                                      0x30000000, 0x01000000};
    for (uintptr_t h : hints) {
        void* m = mmap((void*)h, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) continue;
        if (rel32Fits(target, (uintptr_t)m)) return (unsigned char*)m;
        munmap(m, 4096);
    }
    return nullptr;
}

bool installHook(uintptr_t target, void* hookFunc, int stolenLen,
                 void** trampolineOut) {
    unsigned char* page = allocTrampolinePage(target);
    if (!page) {
        shimlog::line("no trampoline page near %p", (void*)target);
        return false;
    }
    unsigned char* p = page;
    *p++ = 0x48; *p++ = 0xB8; memcpy(p, &hookFunc, 8); p += 8;
    *p++ = 0xFF; *p++ = 0xE0;
    while ((uintptr_t)p % 16) *p++ = 0xCC;
    unsigned char* origStub = p;
    memcpy(p, (void*)target, stolenLen); p += stolenLen;
    *p++ = 0xE9;
    int32_t back = (int32_t)((int64_t)(target + stolenLen) -
                             (int64_t)((uintptr_t)p + 4));
    memcpy(p, &back, 4); p += 4;
    __builtin___clear_cache((char*)page, (char*)p);

    uintptr_t pageBase = target & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        shimlog::line("mprotect failed for %p", (void*)target);
        return false;
    }
    unsigned char* dst = (unsigned char*)target;
    int32_t rel = (int32_t)((int64_t)(uintptr_t)page - (int64_t)(target + 5));
    dst[0] = 0xE9; memcpy(dst + 1, &rel, 4);
    for (int i = 5; i < stolenLen; ++i) dst[i] = 0x90;
    __builtin___clear_cache((char*)target, (char*)target + stolenLen);
    mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
    *trampolineOut = origStub;
    return true;
}

std::string exeDirPath() {
    char buf[4096] = {0};
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (n <= 0) return "";
    std::string p(buf, (size_t)n);
    auto s = p.rfind('/');
    return s == std::string::npos ? "" : p.substr(0, s);
}

// Build province adjacency from map/provinces.bmp (+ adjacencies.csv
// straits). Mirrors Dynamic Tag Identity's geometry loader.
void ensureGraph() {
    if (g_graphTried) return;
    g_graphTried = true;
    try {
        std::string mapDir;
        for (const std::string& cand : {exeDirPath() + "/map/", std::string("map/")}) {
            std::ifstream probe(cand + "definition.csv");
            if (probe) { mapDir = cand; break; }
        }
        if (mapDir.empty()) {
            shimlog::line("definition.csv not found, distance disabled");
            return;
        }
        const int HSIZE = 1 << 15;
        std::vector<uint32_t> hkeys(HSIZE, UINT32_MAX);
        std::vector<int> hvals(HSIZE, 0);
        auto hinsert = [&](uint32_t key, int val) {
            uint32_t h = (key * 2654435761u) >> (32 - 15);
            while (hkeys[h] != UINT32_MAX && hkeys[h] != key) h = (h + 1) & (HSIZE - 1);
            hkeys[h] = key; hvals[h] = val;
        };
        auto hlookup = [&](uint32_t key) -> int {
            uint32_t h = (key * 2654435761u) >> (32 - 15);
            while (hkeys[h] != UINT32_MAX) {
                if (hkeys[h] == key) return hvals[h];
                h = (h + 1) & (HSIZE - 1);
            }
            return 0;
        };
        int maxId = 0;
        {
            std::ifstream in(mapDir + "definition.csv");
            std::string line;
            while (std::getline(in, line)) {
                std::vector<std::string> f;
                size_t pos = 0;
                while (true) {
                    size_t t = line.find(';', pos);
                    f.push_back(line.substr(pos, t == std::string::npos ? std::string::npos : t - pos));
                    if (t == std::string::npos) break;
                    pos = t + 1;
                }
                if (f.size() < 4 || f[0].empty() || !isdigit((unsigned char)f[0][0])) continue;
                int id = atoi(f[0].c_str());
                uint32_t key = ((uint32_t)atoi(f[1].c_str()) << 16) |
                               ((uint32_t)atoi(f[2].c_str()) << 8) |
                               (uint32_t)atoi(f[3].c_str());
                hinsert(key, id);
                if (id > maxId) maxId = id;
            }
        }
        std::ifstream bin(mapDir + "provinces.bmp", std::ios::binary);
        if (!bin || maxId <= 0) {
            shimlog::line("provinces.bmp missing, distance disabled");
            return;
        }
        std::vector<char> data((std::istreambuf_iterator<char>(bin)),
                               std::istreambuf_iterator<char>());
        auto u32 = [&](size_t o) { return (uint32_t)(unsigned char)data[o] |
            ((uint32_t)(unsigned char)data[o + 1] << 8) |
            ((uint32_t)(unsigned char)data[o + 2] << 16) |
            ((uint32_t)(unsigned char)data[o + 3] << 24); };
        auto i32 = [&](size_t o) { return (int32_t)u32(o); };
        auto u16 = [&](size_t o) { return (uint16_t)((unsigned char)data[o] | ((unsigned char)data[o + 1] << 8)); };
        if (data.size() < 54) return;
        uint32_t dataOff = u32(10);
        int W = i32(18), Hraw = i32(22);
        if (u16(28) != 24 || u32(30) != 0 || W <= 0 || Hraw == 0) {
            shimlog::line("unsupported bmp (bpp=%u comp=%u), distance disabled", u16(28), u32(30));
            return;
        }
        int H = Hraw < 0 ? -Hraw : Hraw;
        size_t stride = ((size_t)W * 3 + 3) / 4 * 4;
        std::unordered_set<uint64_t> edges;
        edges.reserve(1 << 15);
        std::vector<int> prevRow(W, -1), curRow(W, -1);
        for (int row = 0; row < H; ++row) {
            const unsigned char* rp = (const unsigned char*)data.data() + dataOff + (size_t)row * stride;
            if (rp + (size_t)W * 3 > (const unsigned char*)data.data() + data.size()) break;
            for (int x = 0; x < W; ++x) {
                uint32_t key = ((uint32_t)rp[x * 3 + 2] << 16) | ((uint32_t)rp[x * 3 + 1] << 8) | rp[x * 3];
                int id = hlookup(key);
                curRow[x] = id;
                if (id > 0 && id <= maxId) {
                    if (x > 0 && curRow[x - 1] > 0 && curRow[x - 1] != id)
                        edges.insert(((uint64_t)std::min(curRow[x - 1], id) << 32) | (uint32_t)std::max(curRow[x - 1], id));
                    if (prevRow[x] > 0 && prevRow[x] != id)
                        edges.insert(((uint64_t)std::min(prevRow[x], id) << 32) | (uint32_t)std::max(prevRow[x], id));
                }
            }
            prevRow.swap(curRow);
        }
        // Sea straits from adjacencies.csv (first two fields are province ids).
        {
            std::ifstream in(mapDir + "adjacencies.csv");
            std::string line;
            while (std::getline(in, line)) {
                if (line.empty() || !isdigit((unsigned char)line[0])) continue;
                char* e1 = nullptr; char* e2 = nullptr;
                long a = strtol(line.c_str(), &e1, 10);
                if (!e1 || *e1 != ';') continue;
                long b = strtol(e1 + 1, &e2, 10);
                if (a <= 0 || b <= 0 || a > maxId || b > maxId || a == b) continue;
                edges.insert(((uint64_t)std::min((int)a, (int)b) << 32) | (uint32_t)std::max((int)a, (int)b));
            }
        }
        g_maxProv = maxId;
        g_adj.assign(maxId + 1, {});
        for (uint64_t e : edges) {
            int a = (int)(e >> 32), b = (int)(e & 0xffffffffu);
            if (a > 0 && a <= maxId && b > 0 && b <= maxId) {
                g_adj[a].push_back(b);
                g_adj[b].push_back(a);
            }
        }
        shimlog::line("adjacency graph: maxId=%d edges=%zu", maxId, edges.size());
    } catch (...) {
        shimlog::line("graph build threw, distance disabled");
        g_adj.clear();
    }
}

int hopsBetween(int a, int b) {
    if (a == b) return 0;
    if (a <= 0 || b <= 0 || a > g_maxProv || b > g_maxProv) return -1;
    long long key = ((long long)std::min(a, b) << 32) | (uint32_t)std::max(a, b);
    auto cit = g_distCache.find(key);
    if (cit != g_distCache.end()) return cit->second;
    std::vector<int> dist(g_maxProv + 1, -1);
    std::queue<int> q;
    dist[a] = 0;
    q.push(a);
    int result = -1;
    while (!q.empty()) {
        int cur = q.front(); q.pop();
        if (cur == b) { result = dist[cur]; break; }
        for (int nb : g_adj[cur]) {
            if (dist[nb] < 0) { dist[nb] = dist[cur] + 1; q.push(nb); }
        }
    }
    g_distCache[key] = result;
    return result;
}

void* countryAt(int idx) {
    void* db = *(void**)annexdist::ADDR_CountryDataBasePtr;
    if (!db || idx < 0) return nullptr;
    return shimcommon::countryByIndexAt(db, annexdist::COUNTRIES_OFF,
                                        annexdist::COUNT_OFF, idx, nullptr);
}

int capitalProvince(int idx) {
    void* c = countryAt(idx);
    if (!c) return -1;
    return *(int32_t*)((char*)c + annexdist::COUNTRY_CAPITAL_OFF);
}

void hookProgressOneStep(void* self) {
    auto* rel = (char*)self;
    int before = *(int*)(rel + annexdist::REL_PROGRESS_OFF);
    g_origProgress(self);
    int after = *(int*)(rel + annexdist::REL_PROGRESS_OFF);
    int delta = after - before;
    if (delta <= 0) return;
    ensureGraph();
    if (g_adj.empty()) return;
    int16_t oi = *(int16_t*)(rel + annexdist::REL_OVERLORD_IDX_OFF);
    int16_t si = *(int16_t*)(rel + annexdist::REL_SUBJECT_IDX_OFF);
    if (oi == si) return;
    int ca = capitalProvince(oi), cb = capitalProvince(si);
    if (ca < 0 || cb < 0 || ca == cb) return;
    int hops = hopsBetween(ca, cb);
    if (hops <= 0) return;
    double f = 1.0 / (1.0 + (double)hops / g_scaleHops);
    if (f >= 0.999) return;
    int scaledDelta = (int)(delta * f);
    // The engine adds whole dip points (thousandths, step multiples of 1000)
    // and then clamps the overshoot to the required total; that clamp is what
    // completes the annexation. Scaling a clamped delta back down makes the
    // remainder shrink geometrically and stall at required-1 (99.9% forever:
    // floor(1 * f) == 0), so never scale a sub-point delta — it can only be
    // the completing step. The zero guard covers very small factors likewise.
    if (delta < 1000 || scaledDelta == 0) scaledDelta = delta;
    *(int*)(rel + annexdist::REL_PROGRESS_OFF) = before + scaledDelta;
    if (g_logBudget-- > 0)
        shimlog::line("annex %d->%d capitals %d/%d hops %d factor %.3f delta %d",
                      (int)oi, (int)si, ca, cb, hops, f, delta);
}

__attribute__((constructor)) void init() {
    shimlog::init("annex-distance", "annex_distance.log");
    shimlog::line("init start");
    if (const char* e = getenv("ANNEX_DIST_HOPS")) {
        double v = atof(e);
        if (v > 0) g_scaleHops = v;
    }
    void* tramp = nullptr;
    // stolenLen 10: push rbp/r15/r14/rbx + sub rsp,0x18 (aligned boundary)
    if (installHook(annexdist::ADDR_ProgressOneStep, (void*)&hookProgressOneStep,
                    10, &tramp)) {
        g_origProgress = (ProgressFn)tramp;
        shimlog::line("hooked CAnnexRelation::ProgressOneStep (scale %.0f hops)",
                      g_scaleHops);
    } else {
        shimlog::line("hook install failed; annexation stays vanilla");
    }
}

}  // namespace
