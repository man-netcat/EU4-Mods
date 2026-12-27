#include "hooks.h"

namespace dynname {

// CGenerateNamesWork::AddNameArea upper-cases map names (CString::ToUpper on a
// temporary). Without the call the map keeps the mixed-case name, as EU5 does.
BytePatch mapNameCasePatch() {
    return {"mapname ToUpper call in AddNameArea", ADDR_MapNameToUpperCall,
            {0xe8, 0x25, 0xf2, 0x9e, 0x00}, {0x90, 0x90, 0x90, 0x90, 0x90}};
}

// EU5 banners are 3:2, so the shipped flags are 192x128: the atlas needs wider
// cells and pages. The CEU3Graphics constructor passes both widths; counts per
// page, page sizes and UVs follow from them.
// CreateTexturesFromDisc counts the rows of a page as height / flagWidth, which
// is right only for square cells: wide ones would give 10 rows for a 16-row
// page and write row 10 out of bounds. So it has to divide by the flag height.
std::vector<BytePatch> wideFlagAtlasPatches() {
    return {{"wide flag atlas: flagWidth 128->192", ADDR_FlagWidthImm, {0x80}, {0xc0}},
            {"wide flag atlas: texWidth 2048->4096", ADDR_TexWidthImm, {0x08}, {0x10}},
            {"wide flag atlas: row-count divisor flagW->flagH", ADDR_FlagRowDivisor, {0xff}, {0xfd}}};
}

// RenderFlag sets "paint no half" only for ordinary tags. A colony with a flag of its
// own skips that and is painted over; the shorter jump (je) takes it there too.
BytePatch colonialTextFlagPatch() {
    return {"flag in text: a colony's own flag stays unpainted", ADDR_BitmapFlagColonialJump, {0x74, 0x4f}, {0x74, 0x31}};
}

// A flag in text is 18 pixels wide and the text went on right behind it. Everything
// that draws or measures text asks here; the flag's own size is set elsewhere.
BytePatch textFlagGapPatch() {
    constexpr unsigned char FLAG = 18, GAP = 4;
    return {"flag in text: a gap behind it", ADDR_TextFlagWidth, {0xb8, FLAG, 0, 0, 0, 0xc3}, {0xb8, FLAG + GAP, 0, 0, 0, 0xc3}};
}

// The countries that aggressive expansion angers stand one per line. The game
// puts two spaces between them; the new bytes are the address of its "\n".
std::vector<BytePatch> badboyListPatches() {
    const Bytes spaces{0x7f, 0xbc, 0x71, 0x02}, newline{0xae, 0x2d, 0x7d, 0x02};
    return {{"aggressive expansion: a line per lost ally", ADDR_BadboyAlliesSeparator, spaces, newline},
            {"aggressive expansion: a line per coalition candidate", ADDR_BadboyCoalitionSeparator, spaces, newline}};
}

} // namespace dynname
