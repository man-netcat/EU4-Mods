#include "names.h"
#include "blocks.h"
#include "log.h"
#include <algorithm>

namespace dynname {

CString NameResolver::evalConfigured(const char* setting, const char* entryName, void* country) {
    const void*& entry = configured_[setting];
    if (!entry) entry = entries_.find(config_.str(setting, entryName));
    return entry ? entries_.eval(entry, country) : CString();
}

// The engine returns the key itself for a missing text; that must not show.
CString NameResolver::locOrEmpty(const std::string& key) {
    CString v = loc_.rawLocalize(key);
    return v.empty() || v == key ? CString() : loc_.resolveNested(v);
}

// EU5's country name construction ("Kingdom of X"). The entries pick a
// template and fill it from the live country (rank, government, ...); they are
// evaluated at the EU5 tier the texts were written for.
NameResolver::Construction NameResolver::construct(void* country, LiveRank& rank, const std::string& tagStr,
                                                   const std::string& baseKey, const CString& baseName,
                                                   const CString& baseAdj, bool madeUp) {
    std::string govName;
    rank.set(std::max(ranks_.virtualNameRank(country, tagStr, rank.actual(), govName),
                      floors_.floorFor(tagStr)));

    Construction out;
    const CString key = evalConfigured("constr_entry", "country_name_construction", country);
    if (key.empty()) return out;
    const CString text = loc_.resolveNested(loc_.rawLocalize(key));
    out.ranked = text.find("$RANK$") != std::string::npos || text.find("$ADJ$") != std::string::npos;

    // Title word: an EU5 flavour title, else EU4's own government name, else
    // EU5's rank word. EU4 answers "nogovernmentname" when it has none, and
    // its exotic words (Kiralyság, ...) give way to EU5's.
    const CString flavourKey = evalConfigured("flavour_entry", "country_flavor", country);
    CString rankText;
    if (!flavourKey.empty()) {
        rankText = loc_.resolveNested(loc_.rawLocalize(flavourKey));
    } else if (!govName.empty() && !ranks_.govNameIs(govName, "nogovernmentname") &&
               !ranks_.isExoticGovName(govName)) {
        rankText = govName;
    } else {
        const CString rankKey = evalConfigured("rank_entry", "country_rank_name", country);
        if (!rankKey.empty()) rankText = loc_.resolveNested(loc_.rawLocalize(rankKey));
    }

    // Prefix ("Hafsid", "Holy", "Grand"): EU5 derives this entry from
    // country_flavor by adding "_prefix" to its keys.
    const CString prefixKey = evalConfigured("prefix_entry", "country_flavor_prefix", country);
    const TitleBlocks title = composeTitle(prefixKey.empty() ? CString() : locOrEmpty(prefixKey),
                                           isGradeKey(prefixKey), rankText);
    CString article = locOrEmpty(baseKey + "_THE");
    if (article.empty()) article = locOrEmpty(tagStr + "_THE");
    // "Thirteen Colonies" says it already.
    if (madeUp && repeatsTitle(baseName, title.title)) {
        out.ranked = false;
        return out;
    }

    // A variable that only EU5 has ($liege$, ...) cannot be filled: the plain
    // base name is shown instead.
    auto fill = [&](const CString& tmpl) -> CString {
        // "Colony of the Caribbean"
        const bool the = article.empty() && baseName.compare(0, 4, "The ") == 0 &&
                         tmpl.find("$ARTICLE$") != std::string::npos;
        CString s = fillTemplate(tmpl, {{"NAME", the ? baseName.substr(4) : baseName}, {"ADJ", baseAdj},
                                        {"PREFIX", title.prefix}, {"RANK", title.title},
                                        {"ARTICLE", the ? CString("the") : article}});
        return s == baseName || s.find('$') != std::string::npos ? CString() : s;
    };
    out.full = fill(text);
    out.map = fill(locOrEmpty(key + "_map"));
    return out;
}

} // namespace dynname
