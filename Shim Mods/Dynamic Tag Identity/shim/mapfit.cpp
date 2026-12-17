#include "mapfit.h"
#include "log.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <unordered_set>
#include <unistd.h>

namespace dynname {
namespace {
// MapFit implementation (see mapfit.h).
// The map label choice (full title vs plain base name) is based on how
// large the rendered text would be against the country's actual map
// footprint, mirroring the engine's own sizing in
// CGenerateNamesWork::AddNameArea (text scaled to the blob's principal
// axis, height limited by its average thickness). Geometry comes from
// the game's map/provinces.bmp + definition.csv (per-province pixel
// bbox/count and border adjacency); the owned blob is the largest
// connected component of the tag's provinces, re-derived from live
// province owners (cached 2 s). Text width uses glyph advances and
// kerning from the shipped gfx/fonts/Mapfont.fnt at native size.


} // namespace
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

void MapFit::ensureFontLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (fontTried_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/gfx/fonts/Mapfont.fnt");
    if (!in) {
        if (!fontMissingLogged_) { fontMissingLogged_ = true; logline("map-font: no Mapfont.fnt (root=%s), rank fallback", root.c_str()); }
        return;
    }
    fontTried_ = true;
    glyphAdv_.fill(-1);
    auto kv = [](const std::string& tok, const char* key) -> int {
        std::string pat = std::string(key) + "=";
        auto p = tok.find(pat);
        return p == std::string::npos ? INT_MIN : atoi(tok.c_str() + p + pat.size());
    };
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        std::string kind; ss >> kind;
        if (kind == "char") {
            int id = INT_MIN, adv = INT_MIN;
            for (std::string t; ss >> t;) { if (id == INT_MIN) id = kv(t, "id"); if (adv == INT_MIN) adv = kv(t, "xadvance"); }
            if (id >= 0 && id < 256 && adv != INT_MIN) glyphAdv_[id] = adv;
        } else if (kind == "kerning") {
            int a = INT_MIN, b = INT_MIN, amt = 0;
            for (std::string t; ss >> t;) { int v; if ((v = kv(t, "first")) != INT_MIN) a = v; else if ((v = kv(t, "second")) != INT_MIN) b = v; else if ((v = kv(t, "amount")) != INT_MIN) amt = v; }
            if (a >= 0 && a < 256 && b >= 0 && b < 256) glyphKern_[((uint32_t)a << 8) | b] = amt;
        } else if (kind == "common") {
            for (std::string t; ss >> t;) { int v = kv(t, "lineHeight"); if (v != INT_MIN) lineHeight_ = v; }
        }
    }
    int n = 0;
    for (int a : glyphAdv_) if (a >= 0) ++n;
    fontOk_ = n > 0 && lineHeight_ > 0;
    logline("map-font: %d glyphs, lineHeight=%d", n, lineHeight_);
}

long MapFit::textWidthNative(const CString& s) {
    long w = 0;
    int prev = -1;
    for (char ch : s) {
        int c = (unsigned char)ch;
        int a = glyphAdv_[c];
        if (a < 0) a = glyphAdv_['?'] >= 0 ? glyphAdv_['?'] : 12;
        w += a;
        if (prev >= 0) {
            auto it = glyphKern_.find(((uint32_t)prev << 8) | c);
            if (it != glyphKern_.end()) w += it->second;
        }
        prev = c;
    }
    return w;
}


// Largest connected component (by pixels) of the tag's owned provinces:
// bbox size + pixel count. False when geometry/owners unavailable.
bool MapFit::blobStatForTag(int tagIdx, int& bwOut, int& bhOut, long& pxOut) {
    ensureGeometryLoaded();
    if (!geomOk_) return false;
    uint64_t now = nowMs();
    {
        std::lock_guard<std::mutex> lock(mu_);
        auto cit = blobCache_.find(tagIdx);
        if (cit != blobCache_.end() && cit->second.valid && now - cit->second.lastMs < 2000) {
            bwOut = cit->second.bw; bhOut = cit->second.bh; pxOut = cit->second.pixels;
            return true;
        }
    }
    void* gs = *reinterpret_cast<void**>(ADDR_GameStateInst);
    if (!gs) return false;
    void** begin = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_BEGIN);
    void** end = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_END);
    char* provBase = *reinterpret_cast<char**>((char*)gs + OFF_GS_PROVBASE);
    if (!begin || !end || !provBase) return false;
    long count = (long)(end - begin);
    if (count <= 0 || count > 200000) return false;
    std::unordered_set<int> owned;
    for (long pid = 0; pid < count && pid < (long)provGeom_.size(); ++pid) {
        const char* prov = provBase + (size_t)pid * PROVINCE_STRIDE;
        uint64_t word = *reinterpret_cast<const uint64_t*>(prov + OFF_PROVINCE_OWNER);
        int idx = (int16_t)((word >> 32) & 0xffff);
        if (idx == tagIdx && provGeom_[pid].count > 0) owned.insert((int)pid);
    }
    if (owned.empty()) return false;
    std::unordered_set<int> seen;
    long bestPx = -1; int bw = 0, bh = 0;
    std::vector<int> stack;
    for (int s : owned) {
        if (seen.count(s)) continue;
        std::vector<int> comp;
        stack.clear(); stack.push_back(s); seen.insert(s);
        while (!stack.empty()) {
            int u = stack.back(); stack.pop_back();
            comp.push_back(u);
            if (u >= (int)provAdj_.size()) continue;
            for (int v : provAdj_[u])
                if (owned.count(v) && !seen.count(v)) { seen.insert(v); stack.push_back(v); }
        }
        long px = 0; int mnx = INT_MAX, mny = INT_MAX, mxx = -1, mxy = -1;
        for (int c : comp) {
            const ProvGeom& g = provGeom_[c];
            px += g.count;
            mnx = std::min(mnx, g.minx); mxx = std::max(mxx, g.maxx);
            mny = std::min(mny, g.miny); mxy = std::max(mxy, g.maxy);
        }
        if (px > bestPx) { bestPx = px; bw = mxx - mnx + 1; bh = mxy - mny + 1; }
    }
    if (bestPx <= 0) return false;
    BlobStat st; st.bw = bw; st.bh = bh; st.pixels = bestPx; st.lastMs = now; st.valid = true;
    { std::lock_guard<std::mutex> lock(mu_); blobCache_[tagIdx] = st; }
    bwOut = bw; bhOut = bh; pxOut = bestPx;
    return true;
}


bool MapFit::fitScale(int tagIdx, const CString& fullName, double& scaleOut,
                      int& bwOut, int& bhOut, long& pxOut, long& twOut) {
    ensureGeometryLoaded();
    ensureFontLoaded();
    if (!geomOk_ || !fontOk_) return false;
    int bw = 0, bh = 0; long px = 0;
    if (!blobStatForTag(tagIdx, bw, bh, px)) return false;
    double axis = std::sqrt((double)bw * bw + (double)bh * bh);
    double minor = axis > 0 ? (double)px / axis : 0;
    long tw = textWidthNative(fullName);
    scaleOut = tw > 0 ? std::min(axis / (double)tw, minor / (double)lineHeight_) : 0;
    bwOut = bw; bhOut = bh; pxOut = px; twOut = tw;
    return true;
}

} // namespace dynname
