#include "entries.h"
#include "guard.h"

namespace dynname {
// Find CCustomizableLocalisation* by entry name, mirroring
// CCK2Text::GetCustomizableLocalisationTarget (linear scan, name CString at +0x10).
const void* EntryDb::find(const std::string& name) {
    void* db = *reinterpret_cast<void**>(ADDR_CustLocDBInst);
    if (!db) return nullptr;
    void** begin = *reinterpret_cast<void***>(db);
    void** end   = *reinterpret_cast<void***>((char*)db + 8);
    if (!begin || !end || end < begin) return nullptr;
    for (void** it = begin; it != end; ++it) {
        void* e = *it;
        if (!e) continue;
        const CString& n = *reinterpret_cast<const CString*>((char*)e + 0x10);
        if (n == name) return e;
    }
    return nullptr;
}

// Evaluate a CCustomizableLocalisation entry in a country scope.
// IMPORTANT: engine scopes carry the full 8 bytes at the country tag word (OFF_COUNTRY_TAGWORD; tag
// chars+index plus trailing bytes). Trigger evaluation checks byte 7 of
// the tag word as a validity sentinel; a reconstructed word with zeroed
// padding makes every country trigger see an "invalid" scope. Load the
// word from the country object, exactly like
// CCK2Text::SetCustomTextContext does (mov 0x1c(%rax),%rsi).
CString EntryDb::eval(const void* entry, void* country) {
    HookGuard::Scope guard(HookGuard::inHook);
    alignas(16) unsigned char scopeBuf[512];
    memset(scopeBuf, 0, sizeof(scopeBuf));
    uint64_t tw;
    memcpy(&tw, (char*)country + OFF_COUNTRY_TAGWORD, 8);
    scope_.scopeCtor(scopeBuf, tw, 0, 0);
    scope_.scopeSetTag(scopeBuf, tw);
    CString key = scope_.getLocKey(entry, scopeBuf);
    scope_.scopeDtor(scopeBuf);
    return key;
}


} // namespace dynname
