#include "flags.h"
#include "log.h"

namespace dynname {

void* FlagResolver::getOrCreateCustomTexture(const std::string& fileKey, void* texmap, const std::string& stem) {
    (void)stem;
    if (!texmap || fileKey.empty()) return nullptr;
    std::lock_guard<std::mutex> lock(coaMu_);
    auto it = gpuCache_.find(fileKey);
    if (it != gpuCache_.end()) return it->second;
    void* graphics = (char*)texmap - OFF_TEXMAP_IN_GRAPHICS;
    void* handler = *reinterpret_cast<void**>((char*)graphics + OFF_GRAPHICS_TEXHANDLER);
    if (!handler) {
        logline("coa-compose: no texture handler for %s (retry later)", fileKey.c_str());
        return nullptr;
    }
    const std::string rel = "gfx/flags/" + fileKey + ".tga";
    int idx = textures_.addTexture(handler, CString(rel), true, true, false, false, false, true, false, 0);
    void* tex = nullptr;
    if (idx >= 0) {
        tex = textures_.getTextureByIndex(handler, idx);
    }
    logline("coa-compose: AddTexture %s -> idx %d tex %p", fileKey.c_str(), idx, tex);
    if (!tex) {
        logline("coa-compose: texture creation failed for %s", fileKey.c_str());
        return nullptr;
    }
    gpuCache_[fileKey] = tex;
    return tex;
}

// Called from hook_NeedsUpdate (before the original runs). Pre-rendered
// flag files were written at load (before the engine enumerated mods),
// so the engine packs them itself; dynamic flags are served by loading
// the pre-rendered per-def file through the texture handler.

} // namespace dynname
