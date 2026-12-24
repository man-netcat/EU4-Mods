#include "colony_flags.h"
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <iterator>
#include <vector>

namespace dynname {
namespace {
constexpr int MAX_SIDE = 4096;
constexpr int EDGE = 2;               // pixels, on a flag of 192x128
constexpr uint8_t EDGE_WHITE = 235;   // EU5's heraldic white

struct Picture { // rows from the top, blue green red
    int w = 0, h = 0;
    std::vector<uint8_t> bgr;
    uint8_t* at(int x, int y) { return &bgr[(size_t(y) * w + x) * 3]; }
    const uint8_t* at(int x, int y) const { return &bgr[(size_t(y) * w + x) * 3]; }
};

bool readTga(const std::string& path, Picture& out) {
    std::ifstream f(path, std::ios::binary);
    const std::vector<uint8_t> d((std::istreambuf_iterator<char>(f)), {});
    if (d.size() < 18) return false;
    const int type = d[2], bytes = d[16] / 8;
    out.w = d[12] | d[13] << 8;
    out.h = d[14] | d[15] << 8;
    if (d[1] || (type != 2 && type != 10) || (bytes != 3 && bytes != 4) || !out.w || !out.h ||
        out.w > MAX_SIDE || out.h > MAX_SIDE)
        return false;
    const bool fromTop = d[17] & 0x20;
    const size_t count = size_t(out.w) * out.h;
    out.bgr.resize(count * 3);
    size_t in = 18 + d[0], left = 0; // left: pixels in the present packet
    bool repeat = false;
    for (size_t i = 0; i < count; ++i) {
        if (type == 10 && !left) {
            if (in >= d.size()) return false;
            repeat = d[in] & 0x80;
            left = (d[in++] & 0x7f) + 1;
        }
        if (in + bytes > d.size()) return false;
        const int row = int(i / out.w);
        std::copy_n(&d[in], 3, out.at(int(i % out.w), fromTop ? row : out.h - 1 - row));
        if (type == 10) --left;
        if (type == 2 || !repeat || !left) in += bytes;
    }
    return true;
}

bool writeTga(const std::string& path, const Picture& p) { // like build_flag_tgas.py
    const uint8_t head[18] = {0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, uint8_t(p.w), uint8_t(p.w >> 8),
                              uint8_t(p.h), uint8_t(p.h >> 8), 24, 0};
    std::ofstream f(path, std::ios::binary);
    f.write(reinterpret_cast<const char*>(head), sizeof head);
    for (int y = p.h - 1; y >= 0; --y) f.write(reinterpret_cast<const char*>(p.at(0, y)), size_t(p.w) * 3);
    f.close();
    return bool(f);
}
} // namespace

bool isColonyTag(const std::string& tag) {
    const auto digit = [](char c) { return c >= '0' && c <= '9'; };
    return tag.size() == 3 && tag[0] == 'C' && digit(tag[1]) && digit(tag[2]);
}

const char* fieldForColor(float r, float g, float b) {
    const float high = std::max({r, g, b}), range = high - std::min({r, g, b});
    if (range < 0.05f) return "blue"; // grey has no hue
    float hue = high == r ? (g - b) / range : high == g ? 2 + (b - r) / range : 4 + (r - g) / range;
    hue = hue < 0 ? hue * 60 + 360 : hue * 60;
    return hue < 25 || hue >= 320 ? "red" : hue < 70 ? "yellow" : hue < 165 ? "green" : "blue";
}

bool composeColonyFlag(const std::string& background, const std::string& corner, const std::string& out) {
    Picture flag, small;
    if (!readTga(background, flag) || !readTga(corner, small)) return false;
    const int w = flag.w / 2, h = flag.h / 2;
    for (int y = 0; y < std::min(h + EDGE, flag.h); ++y)
        for (int x = 0; x < std::min(w + EDGE, flag.w); ++x) std::fill_n(flag.at(x, y), 3, EDGE_WHITE);
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x) {
            // the mean of the pixels that this one covers
            const int x0 = x * small.w / w, x1 = std::max(x0 + 1, ((x + 1) * small.w + w - 1) / w);
            const int y0 = y * small.h / h, y1 = std::max(y0 + 1, ((y + 1) * small.h + h - 1) / h);
            const int n = (x1 - x0) * (y1 - y0);
            for (int c = 0; c < 3; ++c) {
                int sum = 0;
                for (int sy = y0; sy < y1; ++sy)
                    for (int sx = x0; sx < x1; ++sx) sum += small.at(sx, sy)[c];
                flag.at(x, y)[c] = uint8_t((sum + n / 2) / n);
            }
        }
    return writeTga(out, flag);
}
} // namespace dynname
