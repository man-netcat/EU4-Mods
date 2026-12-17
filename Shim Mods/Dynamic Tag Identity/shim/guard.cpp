#include "guard.h"
namespace dynname {
thread_local bool HookGuard::inHook = false;
thread_local bool HookGuard::inFlagHook = false;
} // namespace dynname
