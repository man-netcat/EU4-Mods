#pragma once
#include "common.h"
#include "engine_api.h"
#include <map>
#include <string>

namespace consolecmd {
// tools/console_commands.txt metadata (command names/descriptions
// and change_government aliases), loaded lazily at first use: the
// VFS is not safe to touch during startup init.
class ConsoleConfig {
public:
    explicit ConsoleConfig(const EngineApi& engine) : engine_(engine) {}
    void ensureLoaded();
    bool loaded() const { return loaded_; }
    const char* name(const char* id, const char* dflt);
    const char* desc(const char* id, const char* dflt);
    bool govAliasFor(const std::string& fromLower, std::string& out);
private:
    const EngineApi& engine_;
    bool loaded_ = false;
    std::map<std::string, std::string> names_, descs_, govAliases_;
};
} // namespace consolecmd
