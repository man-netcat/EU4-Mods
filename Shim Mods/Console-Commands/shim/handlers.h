#pragma once
#include "common.h"
#include "engine_api.h"
#include <cstddef>
#include <map>
#include <string>
#include <vector>

namespace consolecmd {
struct ConsoleContext;

// One console command. Implementations hold the runtime context by
// reference (injected at registration by the composition root) and
// never reach through the g_ctx global themselves; the registry's
// trampolines are the only g_ctx consumers.
struct ICommand {
    virtual ~ICommand() = default;
    virtual CmdResult execute(const std::vector<CString>& args) = 0;
};

class ChangeCultureHandler : public ICommand {
public:
    explicit ChangeCultureHandler(ConsoleContext& ctx) : ctx_(ctx) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    ConsoleContext& ctx_;
};

class TechHandler : public ICommand {
public:
    TechHandler(ConsoleContext& ctx, const char* tableName, const char* label)
        : ctx_(ctx), tableName_(tableName), label_(label) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    ConsoleContext& ctx_;
    const char* tableName_;
    const char* label_;
};

class ChangeGovernmentHandler : public ICommand {
public:
    explicit ChangeGovernmentHandler(ConsoleContext& ctx) : ctx_(ctx) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    ConsoleContext& ctx_;
};

class FreeCountryHandler : public ICommand {
public:
    explicit FreeCountryHandler(ConsoleContext& ctx) : ctx_(ctx) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    ConsoleContext& ctx_;
};

class EmperorHandler : public ICommand {
public:
    EmperorHandler(ConsoleContext& ctx, size_t gsOff, Fn_SetEmperor fn,
                   const char* label, const char* doneMsg)
        : ctx_(ctx), gsOff_(gsOff), fn_(fn), label_(label), doneMsg_(doneMsg) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    ConsoleContext& ctx_;
    size_t gsOff_;
    Fn_SetEmperor fn_;
    const char* label_;
    const char* doneMsg_;
};

class PapalControllerHandler : public ICommand {
public:
    explicit PapalControllerHandler(ConsoleContext& ctx) : ctx_(ctx) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    ConsoleContext& ctx_;
};

class OwnHandler : public ICommand {
public:
    OwnHandler(ConsoleContext& ctx, bool core, bool region, const char* label)
        : ctx_(ctx), core_(core), region_(region), label_(label) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    bool loadData();
    ConsoleContext& ctx_;
    bool core_, region_;
    const char* label_;
    bool loaded_ = false;
    std::map<std::string, std::vector<int>> areas_;
    std::map<std::string, std::vector<std::string>> regions_;
};

class ChangeRankHandler : public ICommand {
public:
    explicit ChangeRankHandler(ConsoleContext& ctx) : ctx_(ctx) {}
    CmdResult execute(const std::vector<CString>& args) override;
private:
    ConsoleContext& ctx_;
};

} // namespace consolecmd
