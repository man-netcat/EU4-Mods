#include "console_config.h"
#include "common.h"
#include <fstream>

namespace consolecmd {
// ---- command metadata config (tools/console_commands.txt) ----
// Command names/descriptions and government aliases are mod data;
// the code below only registers slots (addresses/handlers are
// binary-specific engine ABI). Missing file -> built-in defaults.
void ConsoleConfig::ensureLoaded() {
    if (loaded_) return;
    CString loc = vfs_.vfsGetLoc2(CString("tools/console_commands.txt"));
    if (loc.empty()) return; // VFS not ready yet; retry on next call
    std::string root = loc;
    auto slash = root.rfind('/');
    if (slash != std::string::npos && root.find(".txt") != std::string::npos) root = root.substr(0, slash);
    std::ifstream in(root + "/tools/console_commands.txt");
    if (!in) return;
    loaded_ = true;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> f;
        size_t pos = 0;
        while (true) {
            size_t t = line.find('\t', pos);
            f.push_back(line.substr(pos, t == std::string::npos ? std::string::npos : t - pos));
            if (t == std::string::npos) break;
            pos = t + 1;
        }
        if (f.size() >= 3 && f[0] == "alias") govAliases_[toLowerStr(f[1])] = toLowerStr(f[2]);
        else if (f.size() >= 3) { names_[f[0]] = f[1]; descs_[f[0]] = f[2]; }
    }
    logline("console-config: %zu commands, %zu aliases loaded", names_.size(), govAliases_.size());
}
const char* ConsoleConfig::name(const char* id, const char* dflt) {
    // Deliberately does not load: installers call this from the
    // preload constructor, before the engine VFS is safe to touch.
    // Loading happens at first command execution (ensureApplied /
    // govAliasFor), which reapplies names/descs over these defaults.
    auto it = names_.find(id);
    return it == names_.end() ? dflt : it->second.c_str();
}
const char* ConsoleConfig::desc(const char* id, const char* dflt) {
    auto it = descs_.find(id); // see name(): no load here (init-time safety)
    return it == descs_.end() ? dflt : it->second.c_str();
}

bool ConsoleConfig::govAliasFor(const std::string& fromLower, std::string& out) {
    ensureLoaded();
    auto it = govAliases_.find(fromLower);
    if (it == govAliases_.end()) return false;
    out = it->second;
    return true;
}
} // namespace consolecmd
