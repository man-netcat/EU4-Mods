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
