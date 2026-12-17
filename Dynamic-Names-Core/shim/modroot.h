#pragma once
#include "engine_api.h"
#include <string>

namespace dynname {
// Lazily discovered mod root (VFS is not ready at constructor time).
// First root() call queries the engine and caches the result; every
// data loader keys off this single discovery, as loadCoaDefsOnce did.
class ModRootProvider {
public:
    explicit ModRootProvider(const EngineApi& engine) : engine_(engine) {}
    const std::string& root() {
        if (!tried_) { tried_ = true; root_ = engine_.discoverModRoot(); }
        return root_;
    }
private:
    const EngineApi& engine_;
    bool tried_ = false;
    std::string root_;
};
} // namespace dynname
