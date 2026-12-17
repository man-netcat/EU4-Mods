#pragma once
#include "engine_api.h"
#include <string>

namespace dynname {
// Lazily discovered mod root (VFS is not ready at constructor time).
// First root() call queries the engine and caches the result; every
// data loader keys off this single discovery, as loadCoaDefsOnce did.
class ModRootProvider {
public:
    explicit ModRootProvider(const VfsApi& vfs) : vfs_(vfs) {}
    const std::string& root() {
        if (!tried_) {
            tried_ = true;
            // Mod root via VFS (tools/flag_manifest.txt location, dir part).
            CString loc = vfs_.vfsGetLoc2(CString("tools/flag_manifest.txt"));
            std::string r = loc;
            auto slash = r.rfind('/');
            if (slash != std::string::npos && r.find(".txt") != std::string::npos) r = r.substr(0, slash);
            root_ = r;
        }
        return root_;
    }
private:
    const VfsApi& vfs_;
    bool tried_ = false;
    std::string root_;
};
} // namespace dynname
