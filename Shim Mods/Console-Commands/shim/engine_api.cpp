#include "engine_api.h"
#include "shim_country.h"
#include <cstring>
#include <memory>

namespace consolecmd {

void* gameStateImpl() {
    return *reinterpret_cast<void**>(ADDR_GameStateInst);
}

void* countryByIndexImpl(int idx, int* countOut) {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    return shimcommon::countryByIndexAt(db, OFF_DB_COUNTRIES, OFF_DB_COUNTRYCOUNT, idx, countOut);
}

CountryApi::TagResolve CountryApi::resolveTagCountry(const std::vector<CString>& args, int pos) const {
    uint64_t word = getTagHelper(args, pos);
    int16_t idx = (int16_t)((word >> 32) & 0xffff);
    return {word, idx, countryByIndex(idx, nullptr)};
}

bool verifyRevolutionApi() {
    static constexpr struct {
        uintptr_t address;
        unsigned char bytes[4];
    } signatures[] = {
        {ADDR_GetScriptedEffect,   {0x50, 0x48, 0x83, 0xc7}},
        {ADDR_ScriptedEffectCtor,  {0x41, 0x56, 0x53, 0x50}},
        {ADDR_ScriptedEffectDtor,  {0x53, 0x48, 0x89, 0xfb}},
        {ADDR_BuildScriptedEffect, {0x53, 0x48, 0x81, 0xec}},
        {ADDR_ValidateEffect,      {0x41, 0x56, 0x53, 0x50}},
        {ADDR_ExecuteEffect,       {0x55, 0x41, 0x57, 0x41}},
        {ADDR_EventScopeCtor,      {0x53, 0x48, 0x89, 0xfb}},
        {ADDR_EventScopeDtor,      {0x41, 0x56, 0x53, 0x50}},
        {ADDR_IsRevolutionary,     {0x50, 0xe8, 0x60, 0x67}},
        {ADDR_IsRandomForbidden,   {0x8a, 0x05, 0x42, 0xb6}},
        {ADDR_SetRandomForbidden,  {0x40, 0x88, 0x3d, 0x49}},
    };
    for (const auto& signature : signatures) {
        if (std::memcmp(reinterpret_cast<const void*>(signature.address),
                        signature.bytes, sizeof(signature.bytes)) != 0) {
            logline("turn_revolutionary: engine signature mismatch at %p",
                    reinterpret_cast<const void*>(signature.address));
            return false;
        }
    }
    return true;
}

RevolutionResult enactRevolutionImpl(void* country) {
    const auto isRevolutionary = reinterpret_cast<Fn_IsRevolutionary>(ADDR_IsRevolutionary);
    if (isRevolutionary(country)) return RevolutionResult::AlreadyRevolutionary;
    const auto db = *reinterpret_cast<void* const*>(ADDR_ScriptedEffectDB);
    if (!db) return RevolutionResult::EffectUnavailable;
    // The engine takes this CString by value and returns its null template on a miss.
    const auto lookup = reinterpret_cast<const void* (*)(void*, CString)>(ADDR_GetScriptedEffect);
    const auto effectTemplate = lookup(db, CString("enact_revolution_effect"));
    if (!effectTemplate || effectTemplate == *reinterpret_cast<const void* const*>(ADDR_NullScriptedEffect))
        return RevolutionResult::EffectUnavailable;

    alignas(16) unsigned char effect[SCRIPTED_EFFECT_SIZE]{};
    reinterpret_cast<void (*)(void*, const void*)>(ADDR_ScriptedEffectCtor)(effect, effectTemplate);
    const std::unique_ptr<void, void (*)(void*)> destroyEffect(
        effect, reinterpret_cast<void (*)(void*)>(ADDR_ScriptedEffectDtor));
    reinterpret_cast<void (*)(void*)>(ADDR_BuildScriptedEffect)(effect);
    reinterpret_cast<void (*)(void*)>(ADDR_ValidateEffect)(effect);

    // The scope constructor sets ROOT and the current scope to itself.
    // Use the canonical country tag word, including its validity sentinel.
    uint64_t tag;
    std::memcpy(&tag, static_cast<char*>(country) + OFF_COUNTRY_TAGWORD, sizeof(tag));
    alignas(16) unsigned char scope[EVENT_SCOPE_SIZE]{};
    reinterpret_cast<void (*)(void*, uint64_t, int, int)>(ADDR_EventScopeCtor)(scope, tag, 0, 0);
    const std::unique_ptr<void, void (*)(void*)> destroyScope(
        scope, reinterpret_cast<void (*)(void*)>(ADDR_EventScopeDtor));

    // Match the vanilla run-effects console command's RNG permission scope.
    struct RandomPermission {
        void (*setForbidden)(bool);
        bool wasForbidden;
        ~RandomPermission() { setForbidden(wasForbidden); }
    } random{reinterpret_cast<void (*)(bool)>(ADDR_SetRandomForbidden),
             reinterpret_cast<bool (*)()>(ADDR_IsRandomForbidden)()};
    random.setForbidden(false);
    reinterpret_cast<void (*)(const void*, void*, int)>(ADDR_ExecuteEffect)(effect, scope, 0);
    return isRevolutionary(country) ? RevolutionResult::Applied : RevolutionResult::Unchanged;
}

} // namespace consolecmd
