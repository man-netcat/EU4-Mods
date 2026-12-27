#!/usr/bin/env python3
"""Checks HET's history files over the whole of 1444-1821 (exit code 1 if anything is wrong).

  * text: cp1252 without UTF-8 leftovers, balanced braces
  * provinces: no setting or dated event of EU4's own file is lost, except those in CHANGED
  * cores: on the first day no country with land of its own has a core on another's, except CLAIMS
    and EU4's own where HET keeps the owner;
    a new owner has a core, except where EU4 has an occupation
  * treaties: both countries are on the map from the first day to the last
  * countries: HET's on-map countries have a ruler of their own, dated in order, on every day that they exist

Reads the game through Dynamic Tag Identity's tools (needs EU4_GAME or its paths.ini)."""
import glob, os, re, sys

HET = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HET, "../Shim Mods/Dynamic Tag Identity/tools"))
import eu4_state as state

START, END = (1444, 11, 11), (1821, 1, 1)
OWNERSHIP = {"owner", "controller", "add_core", "remove_core"}
# Provinces whose own history HET rewrites: the dates it takes out of EU4's file.
CHANGED = {
    60: "1466.1.1 1490.4.26", 1763: "1466.1.1 1490.4.26", 4778: "1466.1.1 1490.4.26",  # Lusatia stays a vassal
    263: "1675.11.21", 4723: "1675.11.21", 2966: "1476.1.1", 4238: "1526.8.30 1618.5.23 1620.11.8",  # one Silesia
    152: "1456.11.9", 178: "1480.1.1", 369: "1469.1.1", 1978: "1472.2.20", 1104: "1720.1.1", 1105: "1720.1.1",
    188: "1467.6.15 1475.11.30 1476.1.1 1477.1.5 1551.4.10 1559.4.3",
    4766: "1430.6.26 1467.6.15 1475.11.30 1476.1.1 1477.1.5 1480.7.10 1483.3.23 1551.3.20",
    4708: "1503.12.1 1704.8.13 1714.9.7 1742.2.1 1745.1.1",
    1769: "1452.1.1 1457.11.24", 4767: "1680.1.1 1697.4.19 1697.12.14 1718.12.11 1777.12.30",
    2203: "1569.1.1 1578.9.9 1590.3.21 1607.1.1 1612.11.20 1625.1.1 1727.1.1",
    1481: "1453.1.1", 1497: "1453.1.1", 1498: "1453.1.1",  # the Greenland waters are known from the start
}
# Cores of other countries on the first day that are real claims.
CLAIMS = {
    (152, "CLI"),  # the counts of Cilli held much of Slavonia, until 1456
    (2447, "CIR"), (2447, "CRI"),  # EU4's own: Circassians and Tatars around Matrega
}
# Subjects that go on alone when their treaty ends.
FREED = {"NMB", "ZWE", "KAK"}
RENAMED = {1104: {"culture", "religion", "capital", "trade_goods", "hre", "native_size", "native_ferocity", "native_hostileness"}, 1979: {"capital"}}
RENAMED[1105] = RENAMED[1104]


def items(path):
    """[(key, value text)] of the top level"""
    text = re.sub(r"#[^\n]*", "", open(path, "rb").read().decode("cp1252", "replace"))
    tokens, out, i = re.findall(r'"[^"]*"|[{}=]|[^\s{}="]+', text), [], 0
    while i + 2 < len(tokens):
        key, j = tokens[i], i + 2
        if tokens[j] == "{":
            depth = 1
            while depth:
                j += 1
                depth += (tokens[j] == "{") - (tokens[j] == "}")
        out.append((key, " ".join(tokens[i + 2:j + 1])))
        i = j + 1
    return out


def date(text):
    return tuple(map(int, text.split(".")))


def cores(path):
    """[(day, owner, cores)] on the first day and after each change of owner"""
    owner, held, out = None, [], []
    events = items(path)
    dated = sorted((date(k), v) for k, v in events if re.fullmatch(r"\d+\.\d+\.\d+", k))
    for day, text in [((0, 0, 0), " ".join(f"{k} = {v}" for k, v in events if k in OWNERSHIP))] + dated:
        before = owner
        for key, tag in re.findall(r"\b(owner|add_core|remove_core) = (\w+)", text):
            if key == "owner":
                owner = tag
            elif key == "add_core" and tag not in held:
                held.append(tag)
            elif key == "remove_core" and tag in held:
                held.remove(tag)
        if day <= START:
            out = [(START, owner, list(held))]
        elif owner != before:
            out.append((day, owner, list(held)))
    return out


def main():
    wrong = []
    for path in glob.glob(glob.escape(HET) + "/history/*/*.txt"):
        raw, name = open(path, "rb").read(), os.path.basename(path)
        if re.search(rb"\xc3[\x80-\xbf]", raw):
            wrong.append(f"{name}: UTF-8 text, EU4 reads cp1252")
        bare = re.sub(rb"#[^\n]*", b"", raw)
        if bare.count(b"{") != bare.count(b"}"):
            wrong.append(f"{name}: unbalanced braces")

    game = {int(m[0]): p for p in glob.glob(glob.escape(os.environ["EU4_GAME"]) + "/history/provinces/*.txt")
            if (m := re.match(r"\d+", os.path.basename(p)))}
    for path in glob.glob(glob.escape(HET) + "/history/provinces/*.txt"):
        pid = int(re.match(r"\d+", os.path.basename(path))[0])
        ours, dates = items(path), CHANGED.get(pid, "").split()
        for key, value in items(game[pid]):
            if (key, value) in ours or key in OWNERSHIP | RENAMED.get(pid, set()) or key in dates or value == "{ }":
                continue
            # HET may give the land to another country on that day; the rest must be the same
            rest = re.sub(r"\b(owner|controller|add_core|remove_core) = \w+ ?", "", value)
            if not any(k == key and rest == re.sub(r"\b(owner|controller|add_core|remove_core) = \w+ ?", "", v) for k, v in ours):
                wrong.append(f"province {pid}: lost {key} = {value}")

    landed = state.living_tags(START)
    for path in glob.glob(glob.escape(HET) + "/history/provinces/*.txt"):
        pid = int(re.match(r"\d+", os.path.basename(path))[0])
        theirs = cores(game[pid])
        occupied = {(d, o) for d, o, held in theirs if o not in held}
        claims = {(t, o) for d, o, held in theirs if d == START for t in held}
        for day, owner, held in cores(path):
            if owner and owner not in held and (day, owner) not in occupied:
                wrong.append(f"province {pid}: {owner} has no core on {day}")
            if day == START:
                wrong += [f"province {pid}: {t} has a core on the land of {owner}" for t in held
                          if t != owner and t in landed and (t, owner) not in claims and (pid, t) not in CLAIMS]

    tags = set(re.findall(r"^\s*(\w{3})\s*=", open(glob.glob(glob.escape(HET) + "/common/country_tags/*.txt")[0], encoding="cp1252").read(), re.M))
    days = {START}
    for events in map(items, glob.glob(glob.escape(HET) + "/history/provinces/*.txt")):
        days |= {date(k) for k, v in events if re.fullmatch(r"\d+\.\d+\.\d+", k) and "owner" in v and START < date(k) < END}
    ours = [p for p in glob.glob(glob.escape(HET) + "/history/diplomacy/*.txt")]
    treaties = [dict(items_of(v), kind=k) for p in ours for k, v in items(p)]
    for t in treaties:
        first, last = max(date(t["start_date"]), START), min(date(t["end_date"]), END)
        days |= {first, last}
    days = sorted(days)
    living = {d: state.living_tags(d) for d in days}
    ever = {t for d in days for t in living[d] if t in tags}
    subjects = {t["second"] for t in treaties}
    for t in treaties:
        first, last = max(date(t["start_date"]), START), date(t["end_date"])
        if t["second"] not in ever | {s for d in days for s in living[d]}:
            continue  # a vassal whose land its overlord holds in this mod
        for d in days:
            if first <= d < last and not {t["first"], t["second"]} <= living[d]:
                wrong.append(f"{t['kind']} {t['first']}-{t['second']}: on {d} not on the map: {sorted({t['first'], t['second']} - living[d])}")
                break
        if t["second"] not in FREED and last in living and last < END and t["second"] in living[last] and not any(
                u["second"] == t["second"] and date(u["start_date"]) <= last < date(u["end_date"]) for u in treaties):
            wrong.append(f"{t['kind']} {t['first']}-{t['second']}: {t['second']} is still there, on its own, on {last}")

    for tag in sorted(ever | {t for t in subjects if any(t in living[d] for d in days)}):
        path = state._country_files().get(tag) if hasattr(state, "_country_files") else None
        path = path if isinstance(path, str) else next(p for d in (HET, os.environ["EU4_GAME"]) for p in glob.glob(f"{glob.escape(d)}/history/countries/{tag} *"))
        reigns = [date(k) for k, v in items(path) if re.fullmatch(r"\d+\.\d+\.\d+", k) and "monarch = {" in v]
        if reigns != sorted(reigns):
            wrong.append(f"{tag}: rulers out of order")
        there = [d for d in days if tag in living[d]]
        if not reigns or reigns[0] > there[0]:
            wrong.append(f"{tag}: no ruler at the start")
        gone = next((d for d in days if d > there[-1]), END)
        late = [r for r in reigns if r >= gone]
        if late and tag in tags:
            wrong.append(f"{tag}: rulers after {gone}, when it leaves the map: {late}")
        print(f"{tag}: {there[0][0]}-{gone[0]}, {len(reigns)} rulers")
    print("\n".join(wrong) or "history files are in order")
    return bool(wrong)


def items_of(block):
    return re.findall(r"(\w+) = ([\w.]+)", block)


if __name__ == "__main__":
    sys.exit(main())
