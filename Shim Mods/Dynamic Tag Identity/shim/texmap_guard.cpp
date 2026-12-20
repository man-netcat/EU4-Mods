#include "engine_api.h"
#include "log.h"

using namespace dynname;
#include <atomic>
#include <cstdint>
#include <sys/mman.h>
#include <unistd.h>

// Texmap array guards for the stubs' tail-jumps into the engine
// originals. The originals dereference texmap+0x30 (tag->texture
// array, also +0x18 textures / +0x0 has-flag bytes) unconditionally;
// on early frames after load those arrays are not built yet, and a
// custom-flag tag reaches TagIndexToTextureIndex with a null +0x30
// (its GetFlag/GetMatrixDimensions calls short-circuit in our stubs)
// -> SIGSEGV at TagIndexToTextureIndex+0x6. The same stack crashed
// intermittently in December with the array present but its page
// gone (freed/rebuilt mid-frame), so the guards also mincore-probe
// the exact element address before letting the stub tail. Return 0
// (not ok) so the stub serves a safe default for that frame.
static bool pageMapped(const void* addr) {
    // mincore requires a page-aligned address (EINVAL otherwise);
    // align down to the containing page before probing.
    static const size_t ps = [] { long v = sysconf(_SC_PAGESIZE); return v > 0 ? (size_t)v : (size_t)4096; }();
    const void* page = (const void*)((uintptr_t)addr & ~(ps - 1));
    unsigned char vec = 0;
    return ::mincore(const_cast<void*>(page), 1, &vec) == 0;
}
extern "C" int dynflag_arr30Ok(void* texmap, int idx) {
    try {
        if (!texmap || idx < 0 || idx >= 65536) return 0;
        auto* map = static_cast<char*>(texmap);
        auto* slots = *reinterpret_cast<int**>(map + OFF_TEXMAP_TAGTEXARRAY);
        int divisor = *reinterpret_cast<int*>(map + OFF_TEXMAP_TAGINDEX_DIVISOR);
        if (!slots || divisor <= 0 || !pageMapped(slots + idx) || slots[idx] < 0) return 0;

        auto begin = *reinterpret_cast<uintptr_t*>(map + OFF_TEXMAP_TEXTURES_BEGIN);
        auto end = *reinterpret_cast<uintptr_t*>(map + OFF_TEXMAP_TEXTURES_END);
        auto page = static_cast<size_t>(slots[idx] / divisor);
        if (!begin || end < begin || page >= (end - begin) / sizeof(void*)) return 0;
        auto* entry = reinterpret_cast<void* const*>(begin + page * sizeof(void*));
        return pageMapped(entry) && *entry && pageMapped(*entry);
    } catch (...) { return 0; }
}
extern "C" int dynflag_arr0Ok(void* texmap, int idx) {
    try {
    if (!texmap || idx < 0 || idx >= 65536) return 0;
    void* arr = *reinterpret_cast<void**>((char*)texmap + OFF_TEXMAP_HASFLAGARRAY);
    if (!arr) return 0;
    return pageMapped((char*)arr + idx) ? 1 : 0;
    } catch (...) { return 0; }
}
extern "C" int dynflag_tagIndexGuard(void* texmap, int idx) {
    try {
    if (!texmap) return 1;
    void* arr = *reinterpret_cast<void**>((char*)texmap + OFF_TEXMAP_TAGTEXARRAY);
    int div = *reinterpret_cast<int*>((char*)texmap + OFF_TEXMAP_TAGINDEX_DIVISOR);
    bool mapped = arr && pageMapped((char*)arr + (size_t)(idx < 0 ? 0 : idx) * 4);
    if (!arr || idx < 0 || idx >= 65536 || div == 0 || !mapped) {
        static std::atomic<int> s_logged{0};
        if (s_logged.fetch_add(1) < 100) {
            logline("tagindex-guard block: texmap=%p arr30=%p idx=%d div=%d mapped=%d f34=%d f38=%d",
                    texmap, arr, idx, div, (int)mapped,
                    *reinterpret_cast<int*>((char*)texmap + OFF_TEXMAP_FIELD34),
                    *reinterpret_cast<int*>((char*)texmap + OFF_TEXMAP_FIELD38));
        }
        return 1;
    }
    return 0;
    } catch (...) { return 1; }
}
