#pragma once
#include <string>

namespace dynname {
// C00, C01, ...: a colonial nation, made during the game. It keeps the tag when it
// breaks away.
bool isColonyTag(const std::string& tag);

// The generic flags of colonies (tools/colonial_flags.py). A text names a region's
// flag without its field; these files have an empty corner for the overlord's flag.
inline constexpr const char* COLONY_REGION_FLAG = "colony_region_";
inline constexpr const char* COLONY_FREE_FLAG = "colony_free_";

// The field nearest to a map colour (0..1 each): "blue", "red", "green" or "yellow".
const char* fieldForColor(float red, float green, float blue);

// Writes `background` to `out` with `corner` in its upper left quarter, edged in
// white. All are TGA files with 24 or 32 bits. False if one can't be used.
bool composeColonyFlag(const std::string& background, const std::string& corner, const std::string& out);
} // namespace dynname
