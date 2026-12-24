#pragma once
#include "engine_api.h"
#include <fstream>
#include <mutex>
#include <string>

namespace dynname {
// Lazily discovered mod root (VFS is not ready at constructor time).
// root() queries the engine until the manifest is readable; every
// data loader keys off this single discovery, as loadCoaDefsOnce did.
class ModRootProvider {
public:
    explicit ModRootProvider(const VfsApi& vfs) : vfs_(vfs) {}
    std::string root() {
        std::lock_guard<std::mutex> lock(mu_);
        if (!root_.empty()) return root_;
        std::string candidate = vfs_.vfsGetLoc2(CString("tools/flag_manifest.txt"));
        auto slash = candidate.rfind('/');
        if (slash != std::string::npos && candidate.find(".txt") != std::string::npos)
            candidate.resize(slash);
        if (!candidate.empty() && std::ifstream(candidate + "/tools/flag_manifest.txt"))
            root_ = candidate;
        return root_;
    }
    // Where the game takes a file from (a mod, the user folder or the game), or "".
    std::string find(const std::string& file) const {
        const std::string dir = vfs_.vfsGetLoc2(CString(file));
        return dir.empty() ? dir : dir + "/" + file;
    }
    // The user folder: the only place that the game writes to and also reads from.
    std::string writeDir() const {
        const char* dir = vfs_.vfsGetWriteDir();
        return dir ? dir : "";
    }
private:
    const VfsApi& vfs_;
    std::mutex mu_;
    std::string root_;
};
} // namespace dynname
