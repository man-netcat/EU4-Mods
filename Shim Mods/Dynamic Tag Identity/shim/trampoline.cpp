#include "hooks.h"
#include "log.h"
#include <climits>
#include <cstring>
#include <sys/mman.h>

namespace dynname {
namespace {
constexpr size_t PAGE = 4096;
constexpr size_t SLOT = 64; // jump to the hook + displaced prologue + jump back
constexpr size_t JUMP = 5;  // e9 rel32

bool rel32(uintptr_t from, uintptr_t to, int32_t& out) {
    const int64_t d = (int64_t)to - (int64_t)(from + JUMP);
    out = (int32_t)d;
    return d >= INT32_MIN && d <= INT32_MAX;
}
void putJump(unsigned char* at, int32_t rel) {
    at[0] = 0xE9;
    memcpy(at + 1, &rel, sizeof rel);
}
bool matches(uintptr_t address, const Bytes& expected) {
    return memcmp(reinterpret_cast<const void*>(address), expected.data(), expected.size()) == 0;
}
} // namespace

// The game's code sits below 2 GB, so a page there is in reach of a rel32 jump.
unsigned char* CodeWriter::nextTrampoline() {
    if (!page_) {
        void* m = mmap(nullptr, PAGE, PROT_READ | PROT_WRITE | PROT_EXEC,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_32BIT, -1, 0);
        if (m == MAP_FAILED) return nullptr;
        page_ = static_cast<unsigned char*>(m);
    }
    return used_ + SLOT <= PAGE ? page_ + used_ : nullptr;
}

bool CodeWriter::write(uintptr_t address, const Bytes& bytes) {
    const uintptr_t first = address & ~uintptr_t(PAGE - 1);
    const size_t length = address + bytes.size() - first;
    if (mprotect(reinterpret_cast<void*>(first), length, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) return false;
    auto* p = reinterpret_cast<unsigned char*>(address);
    memcpy(p, bytes.data(), bytes.size());
    __builtin___clear_cache(reinterpret_cast<char*>(p), reinterpret_cast<char*>(p + bytes.size()));
    mprotect(reinterpret_cast<void*>(first), length, PROT_READ | PROT_EXEC);
    return true;
}

bool CodeWriter::install(const HookSpec& h) {
    const size_t stolen = h.prologue.size();
    if (stolen < JUMP || 32 + stolen + JUMP > SLOT || !matches(h.target, h.prologue)) {
        logline("hook %s: prologue MISMATCH, skipped", h.name);
        return false;
    }
    unsigned char* t = nextTrampoline();
    int32_t in = 0, back = 0;
    unsigned char* displaced = t + 16;
    if (!t || !rel32(h.target, (uintptr_t)t, in) ||
        !rel32((uintptr_t)displaced + stolen, h.target + stolen, back)) {
        logline("hook %s: no trampoline page", h.name);
        return false;
    }
    // t: movabs rax, hook; jmp rax. t+16: the original function's entry.
    memset(t, 0xCC, SLOT);
    t[0] = 0x48; t[1] = 0xB8; memcpy(t + 2, &h.hook, 8);
    t[10] = 0xFF; t[11] = 0xE0;
    memcpy(displaced, h.prologue.data(), stolen);
    putJump(displaced + stolen, back);
    __builtin___clear_cache(reinterpret_cast<char*>(t), reinterpret_cast<char*>(t + SLOT));

    Bytes entry(stolen, 0x90);
    putJump(entry.data(), in);
    *h.original = displaced;
    if (!write(h.target, entry)) {
        *h.original = nullptr;
        logline("hook %s: mprotect failed", h.name);
        return false;
    }
    used_ += SLOT;
    logline("hooked %s", h.name);
    return true;
}

bool CodeWriter::apply(const std::vector<BytePatch>& patches) {
    for (const BytePatch& p : patches) {
        if (!matches(p.address, p.expected)) {
            logline("patch %s: bytes MISMATCH at 0x%lx, skipped", p.name, (unsigned long)p.address);
            return false;
        }
    }
    for (size_t i = 0; i < patches.size(); ++i) {
        if (write(patches[i].address, patches[i].replacement)) continue;
        logline("patch %s: mprotect failed", patches[i].name);
        while (i--) write(patches[i].address, patches[i].expected);
        return false;
    }
    for (const BytePatch& p : patches) logline("patched %s", p.name);
    return true;
}

} // namespace dynname
