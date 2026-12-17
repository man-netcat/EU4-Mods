#pragma once
#include "engine_api.h"
#include "modroot.h"
#include "types.h"
#include <map>
#include <string>

namespace dynname {
// Raw localisation access. Templates are read verbatim from the
// shipped loc files (engine PdxLocalizeAndReplace returns "" for
// values containing $VAR$ refs); missing keys fall back to the
// engine's own localisation.
struct ILocDb {
    virtual ~ILocDb() = default;
    virtual CString rawLocalize(const std::string& key) = 0;
    virtual CString localized(const std::string& key) = 0;
    virtual CString resolveNested(CString text) = 0;
};
class LocDb : public ILocDb {
public:
    LocDb(const EngineApi& engine, ModRootProvider& root) : engine_(engine), root_(root) {}
    CString rawLocalize(const std::string& key) override;
    CString localized(const std::string& key) override;
    CString resolveNested(CString text) override;
private:
    void ensureLoaded();
    const EngineApi& engine_;
    ModRootProvider& root_;
    bool tried_ = false;
    std::map<std::string, std::string> rawMap_;
};
} // namespace dynname
