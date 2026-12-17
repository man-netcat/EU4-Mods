#include "mapfit.h"
#include "log.h"
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <unordered_set>
#include <unistd.h>

namespace dynname {

static std::string exeDirPath() {
    char buf[4096] = {0};
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (n <= 0) return "";
    std::string p(buf, (size_t)n);
    auto s = p.rfind('/');
    return s == std::string::npos ? "" : p.substr(0, s);
}

void MapFit::ensureGeometryLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (geomTried_) return;
    std::string mapDir;
    for (const std::string& cand : {exeDirPath() + "/map/", std::string("map/")}) {
        std::ifstream probe(cand + "definition.csv");
        if (probe) { mapDir = cand; break; }
    }
    if (mapDir.empty()) { if (!geomMissingLogged_) { geomMissingLogged_ = true; logline("map-geom: definition.csv not found, rank fallback"); } return; }
    // colour -> province id (open-addressing hash, packed RGB key)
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
            uint32_t key = ((uint32_t)atoi(f[1].c_str()) << 16) | ((uint32_t)atoi(f[2].c_str()) << 8) |
                           (uint32_t)atoi(f[3].c_str());
            hinsert(key, id);
            if (id > maxId) maxId = id;
        }
    }
    std::ifstream bin(mapDir + "provinces.bmp", std::ios::binary);
    if (!bin || maxId <= 0) { if (!geomMissingLogged_) { geomMissingLogged_ = true; logline("map-geom: provinces.bmp missing, rank fallback"); } return; }
    std::vector<char> data((std::istreambuf_iterator<char>(bin)), std::istreambuf_iterator<char>());
    auto u32 = [&](size_t o) { return (uint32_t)(unsigned char)data[o] | ((uint32_t)(unsigned char)data[o+1] << 8) |
                                     ((uint32_t)(unsigned char)data[o+2] << 16) | ((uint32_t)(unsigned char)data[o+3] << 24); };
    auto i32 = [&](size_t o) { return (int32_t)u32(o); };
    auto u16 = [&](size_t o) { return (uint16_t)((unsigned char)data[o] | ((unsigned char)data[o+1] << 8)); };
    if (data.size() < 54) return;
    uint32_t dataOff = u32(10);
    int W = i32(18), Hraw = i32(22);
    if (u16(28) != 24 || u32(30) != 0 || W <= 0 || Hraw == 0) {
        if (!geomMissingLogged_) { geomMissingLogged_ = true; logline("map-geom: unsupported bmp (bpp=%u comp=%u), rank fallback", u16(28), u32(30)); }
        return;
    }
    int H = Hraw < 0 ? -Hraw : Hraw;
    bool bottomUp = Hraw > 0;
    size_t stride = ((size_t)W * 3 + 3) / 4 * 4;
    provGeom_.assign(maxId + 1, ProvGeom());
    std::unordered_set<uint64_t> edges;
    edges.reserve(1 << 15);
    std::vector<int> prevRow(W, -1), curRow(W, -1);
    for (int row = 0; row < H; ++row) {
        int y = bottomUp ? (H - 1 - row) : row;
        const unsigned char* rp = (const unsigned char*)data.data() + dataOff + (size_t)row * stride;
        if (rp + (size_t)W * 3 > (const unsigned char*)data.data() + data.size()) break;
        for (int x = 0; x < W; ++x) {
            uint32_t key = ((uint32_t)rp[x*3+2] << 16) | ((uint32_t)rp[x*3+1] << 8) | rp[x*3];
            int id = hlookup(key);
            curRow[x] = id;
            if (id > 0 && id <= maxId) {
                ProvGeom& g = provGeom_[id];
                if (x < g.minx) g.minx = x;
                if (x > g.maxx) g.maxx = x;
                if (y < g.miny) g.miny = y;
                if (y > g.maxy) g.maxy = y;
                ++g.count;
                if (x > 0 && curRow[x-1] > 0 && curRow[x-1] != id)
                    edges.insert(((uint64_t)std::min(curRow[x-1], id) << 32) | (uint32_t)std::max(curRow[x-1], id));
                if (prevRow[x] > 0 && prevRow[x] != id)
                    edges.insert(((uint64_t)std::min(prevRow[x], id) << 32) | (uint32_t)std::max(prevRow[x], id));
            }
        }
        prevRow.swap(curRow);
    }
    provAdj_.assign(maxId + 1, {});
    for (uint64_t e : edges) {
        int a = (int)(e >> 32), b = (int)(e & 0xffffffffu);
        if (a > 0 && a <= maxId && b > 0 && b <= maxId) { provAdj_[a].push_back(b); provAdj_[b].push_back(a); }
    }
    long seen = 0;
    for (auto& g : provGeom_) if (g.count > 0) ++seen;
    geomOk_ = seen > 0;
    geomTried_ = true;
    logline("map-geom: provinces.bmp %dx%d, %ld provinces, %zu adjacency edges", W, H, seen, edges.size());
}


} // namespace dynname
