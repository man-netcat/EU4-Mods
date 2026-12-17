#pragma once
#include "command_table.h"
#include "console_config.h"
#include "engine_api.h"

namespace consolecmd {
// Composition context owned by the root TU; handler modules reach
// engine/config/registry through this single indirection (the
// engine command table stores plain function pointers, so handlers
// cannot take parameters).
struct ConsoleContext {
    EngineApi engine;
    ConsoleConfig config{engine};
    CommandRegistry registry{engine};
};
extern ConsoleContext* g_ctx;
} // namespace consolecmd
