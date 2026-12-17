#pragma once
#include "common.h"
#include "console_config.h"
#include "engine_api.h"
#include <cstdint>
#include <vector>

namespace consolecmd {
// Static console command table registration: overwrites unused
// 160-byte entries (name@+0, desc@+0x28, func@+0x30, nargs@+0x38,
// arg1@+0x40, arg2@+0x48). Names/descriptions from config are
// applied lazily on first command execution (VFS not ready at
// constructor time); installs write built-in defaults immediately.
class CommandRegistry {
public:
    explicit CommandRegistry(const EngineApi& engine) : engine_(engine) {}
    void ensureApplied(ConsoleConfig& config);
    void registerCommand(uintptr_t entry, const char* expectName, const char* newName,
                         const char* newDesc, void* func, uint64_t nargs,
                         const char* arg1, const char* arg2, const char* id);
    void addRecord(uintptr_t entry, const char* id, const char* name, const char* desc) {
        regs_.push_back({entry, id, name, desc});
    }
private:
    struct RegRec {
        uintptr_t entry;
        const char* id;
        const char* dfltName;
        const char* dfltDesc;
    };
    const EngineApi& engine_;
    std::vector<RegRec> regs_;
    bool applied_ = false;
};
} // namespace consolecmd
