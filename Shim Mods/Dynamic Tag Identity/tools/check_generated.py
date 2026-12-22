#!/usr/bin/env python3
"""Regenerate the country names in a temporary copy and compare them with the
committed files. Exits 1 if they differ: then run make_eu5_base_names.py and
port_eu5_names.py, and commit the result. Changes nothing in the mod (~40 s).
"""
import filecmp, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HET = os.path.join(HERE, "..", "..", "Historical European Tags")
DIRS = ("customizable_localization", "common", "localisation")

def main():
    with tempfile.TemporaryDirectory() as tmp:
        mod = os.path.join(tmp, "mods", "Dynamic Tag Identity")
        for d in (*DIRS, "tools"):
            shutil.copytree(os.path.join(HERE, d), os.path.join(mod, d),
                            ignore=shutil.ignore_patterns("__pycache__", "*.png"))
        if os.path.isdir(HET):
            os.symlink(os.path.realpath(HET), os.path.join(tmp, "Historical European Tags"))
        for script in ("make_eu5_base_names.py", "port_eu5_names.py"):
            subprocess.run([sys.executable, os.path.join(mod, "tools", script)],
                           check=True, stdout=subprocess.DEVNULL)
        bad = []
        for d in DIRS:
            for root, _, files in os.walk(os.path.join(mod, d)):
                for f in files:
                    new = os.path.join(root, f)
                    rel = os.path.relpath(new, mod)
                    old = os.path.join(HERE, rel)
                    if not os.path.exists(old) or not filecmp.cmp(new, old, shallow=False):
                        bad.append(rel)
    print("\n".join(f"DIFFERS: {b}" for b in sorted(bad)) or "generated names are up to date")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
