#include "context.h"
#include "command_table.h"
#include <cstring>
#include <sys/mman.h>

namespace consolecmd {

CommandRegistry::~CommandRegistry() = default;

void* CommandRegistry::trampolineFor(int idx) {
    switch (idx) {
        case 0: return (void*)&cmdTrampoline<0>;
        case 1: return (void*)&cmdTrampoline<1>;
        case 2: return (void*)&cmdTrampoline<2>;
        case 3: return (void*)&cmdTrampoline<3>;
        case 4: return (void*)&cmdTrampoline<4>;
        case 5: return (void*)&cmdTrampoline<5>;
        case 6: return (void*)&cmdTrampoline<6>;
        case 7: return (void*)&cmdTrampoline<7>;
        case 8: return (void*)&cmdTrampoline<8>;
        case 9: return (void*)&cmdTrampoline<9>;
        case 10: return (void*)&cmdTrampoline<10>;
        case 11: return (void*)&cmdTrampoline<11>;
        case 12: return (void*)&cmdTrampoline<12>;
        case 13: return (void*)&cmdTrampoline<13>;
        default: return nullptr;
    }
}

void CommandRegistry::registerHandler(uintptr_t entry, const char* expectName, const char* newName,
                                      const char* newDesc, std::unique_ptr<ICommand> handler,
                                      uint64_t nargs, const char* arg1, const char* arg2, const char* id) {
    int idx = (int)handlers_.size();
    void* fn = trampolineFor(idx);
    handlers_.push_back(std::move(handler));
    registerCommand(entry, expectName, newName, newDesc, fn, nargs, arg1, arg2, id);
}

CmdResult dispatchViaRuntime(int idx, const std::vector<CString>& args) {
    return g_ctx->registry.dispatch(idx, args);
}

CmdResult CommandRegistry::dispatch(int idx, const std::vector<CString>& args) {
    if (idx < 0 || idx >= (int)handlers_.size() || !handlers_[idx])
        return {false, "Unknown command"};
    return handlers_[idx]->execute(args);
}
void CommandRegistry::ensureApplied(ConsoleConfig& config) {
    if (applied_) return;
    config.ensureLoaded();
    if (!config.loaded()) return;
    applied_ = true;
    for (auto& r : regs_) {
        const char* nm = config.name(r.id, r.dfltName);
        const char* ds = config.desc(r.id, r.dfltDesc);
        uintptr_t pageBase = r.entry & ~uintptr_t(4095);
        if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE) != 0) continue;
        *reinterpret_cast<const char**>(r.entry + 0x00) = nm;
        *reinterpret_cast<const char**>(r.entry + 0x28) = ds;
        mprotect((void*)pageBase, 4096, PROT_READ);
        logline("console-config: applied %s (%s)", nm, ds);
    }
}


void CommandRegistry::registerCommand(uintptr_t entry, const char* expectName, const char* newName,
                        const char* newDesc, void* func, uint64_t nargs,
                        const char* arg1, const char* arg2, const char* id) {
    const char* cur = *reinterpret_cast<const char* const*>(entry);
    if (!cur || strcmp(cur, expectName) != 0) {
        logline("cmd install: entry %s check failed (%p), skipped", expectName, (const void*)cur);
        return;
    }
    uintptr_t pageBase = entry & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE) != 0) {
        logline("cmd install: mprotect failed for %s", expectName);
        return;
    }
    *reinterpret_cast<const char**>(entry + 0x00) = newName;
    *reinterpret_cast<const char**>(entry + 0x28) = newDesc;
    *reinterpret_cast<void**>(entry + 0x30) = func;
    *reinterpret_cast<uint64_t*>(entry + 0x38) = nargs;
    *reinterpret_cast<const char**>(entry + 0x40) = arg1;
    *reinterpret_cast<const char**>(entry + 0x48) = arg2;
    mprotect((void*)pageBase, 4096, PROT_READ);
    regs_.push_back({entry, id, newName, newDesc});
    logline("cmd install: %s installed over %s", newName, expectName);
}


} // namespace consolecmd
