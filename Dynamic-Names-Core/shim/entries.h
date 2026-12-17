#pragma once
#include "engine_api.h"
#include "types.h"
#include <string>

namespace dynname {
// Defined-text entry lookup/evaluation in a country scope.
struct IEntryEvaluator {
    virtual ~IEntryEvaluator() = default;
    virtual const void* find(const std::string& name) = 0;
    virtual CString eval(const void* entry, void* country) = 0;
};
class EntryDb : public IEntryEvaluator {
public:
    explicit EntryDb(const EngineApi& engine) : engine_(engine) {}
    const void* find(const std::string& name) override;
    CString eval(const void* entry, void* country) override;
private:
    const EngineApi& engine_;
};
} // namespace dynname
