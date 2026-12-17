#pragma once
#include <string>

// The engine's CString is ABI-compatible with std::string for the
// uses these shims make of it (verified by the SOLID refactor);
// both shims share this one alias.
using CString = std::string;
