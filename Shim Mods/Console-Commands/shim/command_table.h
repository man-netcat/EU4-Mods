#pragma once
#include "common.h"
#include "console_config.h"
#include "engine_api.h"
#include "handlers.h"
#include <cstdint>
#include <memory>
#include <vector>

namespace consolecmd {
struct ConsoleContext;
extern ConsoleContext* g_ctx;

// Static console command table registration: overwrites unused
// 160-byte entries (name@+0, desc@+0x28, func@+0x30, nargs@+0x38,
// arg1@+0x40, arg2@+0x48). Names/descriptions from config are
// applied lazily on first command execution (VFS not ready at
// constructor time); installs write built-in defaults immediately.
//
// Handler objects register through registerHandler(), which points
// the entry at a per-index trampoline (cmdTrampoline<N> below);
// the trampoline forwards through the set-once runtime context to
// the handler object registered for that index.
class CommandRegistry {
public:
    CommandRegistry() = default;
    ~CommandRegistry();
    CommandRegistry(const CommandRegistry&) = delete;
    CommandRegistry& operator=(const CommandRegistry&) = delete;
    void ensureApplied(ConsoleConfig& config);
    void registerCommand(uintptr_t entry, const char* expectName, const char* newName,
                         const char* newDesc, void* func, uint64_t nargs,
                         const char* arg1, const char* arg2, const char* id);
    void registerHandler(uintptr_t entry, const char* expectName, const char* newName,
                         const char* newDesc, std::unique_ptr<ICommand> handler,
                         uint64_t nargs, const char* arg1, const char* arg2, const char* id);
    CmdResult dispatch(int idx, const std::vector<CString>& args);
private:
    struct RegRec {
        uintptr_t entry;
        const char* id;
        const char* dfltName;
        const char* dfltDesc;
    };
    static void* trampolineFor(int idx);
    std::vector<RegRec> regs_;
    std::vector<std::unique_ptr<ICommand>> handlers_;
    bool applied_ = false;
};

// Forwards through the set-once runtime context (defined in
// command_table.cpp where ConsoleContext is complete).
CmdResult dispatchViaRuntime(int idx, const std::vector<CString>& args);

// Per-index trampolines installed as engine command fn ptrs. The
// only g_ctx consumers in the shim besides the composition root;
// also the exception firewall for handler execution.
template<int N>
CmdResult cmdTrampoline(const std::vector<CString>& args) {
    try {
        return dispatchViaRuntime(N, args);
    } catch (...) {
        return {false, "Internal error"};
    }
}
} // namespace consolecmd
