#!/usr/bin/env python3
"""Parse EU5 flag_definitions (vanilla + 1444 mod) into structured form.

Clausewitz text -> nested dict/list AST. Each top-level key maps to a list of
(flag_definition dicts). REPLACE:TAG handled by caller.
"""
import re, sys
from collections import OrderedDict

TOKEN_RE = re.compile(r'''
    (?P<ws>\s+)
  | (?P<comment>\#[^\n]*)
  | (?P<string>"(?:[^"\\]|\\.)*")
  | (?P<brace>[{}])
  | (?P<op>[=<>!?]+)
  | (?P<word>[^\s{}=<>!"#]+)
''', re.X)

COLOR_FUNCTIONS = {"rgb", "hsv", "hsv360", "hex"}

def tokenize(s):
    toks = []
    # strip BOM
    if s.startswith("\ufeff"):
        s = s[1:]
    for m in TOKEN_RE.finditer(s):
        if m.lastgroup in ("ws", "comment"):
            continue
        toks.append(m.group())
    return toks

class Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0
    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None
    def next(self):
        t = self.peek(); self.i += 1; return t
    def parse_block(self):
        out = OrderedDict()
        while self.i < len(self.toks):
            t = self.peek()
            if t == "}":
                self.next(); break
            key = self.next()
            # merge comparison operator tokens (<, >, =, ! sequences)
            op = ""
            while self.peek() and all(c in "<>=!?" for c in self.peek()):
                op += self.next()
            if not op and self.peek() != "{":  # EU5 reads mask { 1 } like mask = { 1 }
                out.setdefault(key, []).append(None)
                continue
            val = self.parse_value()
            if op not in ("", "="):
                key = key + "@OP@" + op
            out.setdefault(key, []).append(val)
        return out
    def parse_value(self):
        t = self.peek()
        if t == "{":
            self.next()
            return self.parse_block()
        if t == "list":
            self.next()
            return ("list", self.next())
        t = self.next()
        if t in COLOR_FUNCTIONS and self.peek() == "{":  # rgb { 1 2 3 }
            self.next()
            self.parse_block()
        return t

# ---------------- text level, for files the parser cannot take whole ----------------
def read(path):
    """A script file without its comments."""
    with open(path, encoding="utf-8-sig") as f:
        return re.sub(r'("[^"\n]*")|#[^\n]*', lambda m: m[1] or "", f.read())

def block_at(text, brace):
    """The body of the block whose brace opens at this place."""
    depth = 0
    for m in re.compile(r'"[^"\n]*"|[{}]').finditer(text, brace):
        depth += {"{": 1, "}": -1}.get(m[0], 0)
        if depth == 0:
            return text[brace + 1:m.start()]
    return text[brace + 1:]

def blocks(text, name=r"[A-Za-z0-9_]+", indent=""):
    """(name, body) of the blocks at the start of a line."""
    for m in re.finditer(rf"(?m)^{indent}(?:REPLACE:)?({name})\s*=\s*\{{", text):
        yield m[1], block_at(text, m.end() - 1)

def parse_file(path):
    raw = open(path, "rb").read()
    try:
        s = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # EU4-generated script files are latin-1 (dynasty names with
        # accents must byte-match the engine); decode accordingly so
        # string values compare equal to latin-1-read EU4 history.
        s = raw.decode("latin-1")
    # drop @variable definition lines (values may contain arbitrary exprs)
    s = re.sub(r"(?m)^@.*$", "", s)
    # expand @vars simply: @name = value at top level becomes tokens; our parser treats @name as key token starting with @ - values like @[ expr ] are messy; strip lines starting with @...= for flag files (variables only in headers/canton offsets). For trigger files variables rare.
    out = Parser(tokenize(s)).parse_block()
    return out

def flag_defs_from(parsed):
    """Yield (listname, is_replace, definition-dict-as-python)"""
    for key, vals in parsed.items():
        is_rep = key.startswith("REPLACE:")
        name = key.split(":", 1)[1] if is_rep else key
        for v in vals:
            if isinstance(v, dict) and "flag_definition" in v:
                for fd in v["flag_definition"]:
                    yield name, is_rep, fd
            elif isinstance(v, dict):
                # maybe directly flag_definition list nested deeper (includes etc.)
                yield name, is_rep, v

if __name__ == "__main__":
    for path in sys.argv[1:]:
        p = parse_file(path)
        defs = list(flag_defs_from(p))
        print(path.split("/")[-1], "top-level keys:", len(p), "definitions:", len(defs))
        for name, rep, fd in defs[:2]:
            print(" ", name, "REPLACE" if rep else "", {k: (v if not isinstance(v, list) else v[:2]) for k, v in list(fd.items())[:6]})
