#pragma once
namespace dynname {
// Reentrancy guards shared by name/flag resolution (engine trigger
// evaluation can re-enter name hooks; nested calls must bail out).
struct HookGuard {
    static thread_local bool inHook;
    static thread_local bool inFlagHook;
    struct Scope {
        bool& flag;
        explicit Scope(bool& f) : flag(f) { flag = true; }
        ~Scope() { flag = false; }
        Scope(const Scope&) = delete;
        Scope& operator=(const Scope&) = delete;
    };
};
} // namespace dynname
