#pragma once
#include "types.h"
#include <set>
#include <string>
#include <utility>
#include <vector>

// Country names as building blocks. A title is [qualifier] noun ("Grand
// Republic"); an EU5 prefix is either a grade ("Grand": how big) or an
// identity ("Peasant", "Hafsid": who). Pure string logic, mirrored by
// tools/name_blocks.py; tests/name_blocks.tsv holds the cases both must pass.
namespace dynname {
// Prefix keys with this ending are grades (tools/name_blocks.py marks them).
bool isGradeKey(const std::string& key);

struct TitleBlocks { std::string prefix, title; };
// - a title has one grade: its own qualifier beats an EU5 grade
// - an identity is never lost: it joins a qualified title before the noun
// - no word, nor the noun's root, appears twice
TitleBlocks composeTitle(const std::string& prefix, bool grade, const std::string& title);

// A plural name of the title's own noun ("Thirteen Colonies", a Colony).
bool repeatsTitle(const std::string& name, const std::string& title);

// Words of all titles (tools/title_words.txt), lower case.
struct TitleWords { std::set<std::string> nouns, others; };
void addTitleWord(TitleWords& words, const std::string& line);

// The name without a title in front: "Duchy of Warsaw" -> "Warsaw",
// "Confederation of the Rhine" -> "The Rhine". Other names stay as they are.
std::string withoutTitle(const std::string& name, const TitleWords& titles);

// Fills $TOKEN$s left to right; a block that starts with the word just
// written does not repeat it ("Timurid" + "Timurid Emirate").
// Unknown tokens stay as they are.
std::string fillTemplate(const std::string& text,
                         const std::vector<std::pair<std::string, std::string>>& blocks);
} // namespace dynname
