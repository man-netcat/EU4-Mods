#pragma once
#include "engine_api.h"
#include "modroot.h"
#include "types.h"
#include <array>
#include <mutex>
#include <climits>
#include <map>
#include <string>
#include <vector>

namespace dynname {
// Map-label fit: province geometry from the game's
// map/provinces.bmp + definition.csv (per-province pixel bbox/count
// and border adjacency) plus glyph metrics from the shipped
// Mapfont.fnt. The owned blob is the largest connected component
// of a tag's live provinces (cached 2 s). The scale mirrors the engine's
// own sizing in CGenerateNamesWork::AddNameArea: text as wide as the blob's
// long axis, and no higher than its average thickness.
class MapFit {
public:
    explicit MapFit(ModRootProvider& root) : root_(root) {}
    // Fit scale for fullName against the tag's blob; false when
    // geometry/font data is unavailable (caller falls back).
    bool fitScale(int tagIdx, const CString& fullName, double& scaleOut,
                  int& bwOut, int& bhOut, long& pxOut, long& twOut);
private:
    struct ProvGeom { int minx = INT_MAX, miny = INT_MAX, maxx = -1, maxy = -1; long count = 0; };
    struct BlobStat { int bw = 0, bh = 0; long pixels = 0; uint64_t lastMs = 0; bool valid = false; };
    void ensureGeometryLoaded();
    void ensureFontLoaded();
    bool blobStatForTag(int tagIdx, int& bwOut, int& bhOut, long& pxOut);
    long textWidthNative(const CString& s);
    ModRootProvider& root_;
    std::vector<ProvGeom> provGeom_;
    std::vector<std::vector<int>> provAdj_;
    bool geomTried_ = false, geomOk_ = false;
    bool geomMissingLogged_ = false;
    std::array<int, 256> glyphAdv_{};
    std::map<uint32_t, int> glyphKern_;
    int lineHeight_ = 100;
    bool fontTried_ = false, fontOk_ = false;
    bool fontMissingLogged_ = false;
    std::map<int, BlobStat> blobCache_;
    std::mutex mu_;
};
} // namespace dynname
