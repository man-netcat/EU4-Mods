#pragma once
#include "modroot.h"
#include "types.h"
#include <map>
#include <mutex>
#include <string>

namespace dynname {
// Wide-codepoint transliteration table (tools/translit.txt). EU4
// bitmap fonts hold latin-1 only; unmapped wide chars are dropped.
class Transliterate {
public:
    explicit Transliterate(ModRootProvider& root) : root_(root) {}
    std::string apply(const std::string& in);
private:
    void ensureLoaded();
    ModRootProvider& root_;
    bool tried_ = false;
    std::mutex mu_;
    bool missingLogged_ = false;
    std::map<int, std::string> table_;
};
} // namespace dynname
