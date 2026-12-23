#!/usr/bin/env python3
"""Regenerate everything in a temporary copy and compare it with the committed
files. Exits 1 if they differ: then run the scripts below in this order and
commit the result. Changes nothing in the mod (~40 s). The flag pictures are
not rendered; it only checks that each one is there.
"""
import filecmp, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HET = os.path.join(HERE, "..", "..", "Historical European Tags")
SCRIPTS = ("make_polish_kings.py", "make_setup_ranks.py", "make_eu4_ranks.py", "port_eu5_flags.py",
           "make_eu5_base_names.py", "port_eu5_names.py")
DIRS = ("customizable_localization", "common", "localisation", "tools")

def _files(root):
    for d in DIRS:
        for folder, _, files in os.walk(os.path.join(root, d)):
            for f in files:
                if "__pycache__" not in folder and not f.endswith((".png", ".pyc")):
                    yield os.path.relpath(os.path.join(folder, f), root)

def missing_flags():
    with open(os.path.join(HERE, "tools", "flag_keys.txt")) as f:
        files = [line.split()[0] for line in f]
    with open(os.path.join(HERE, "tools", "flag_manifest.txt")) as f:
        built = {line.split()[0] for line in f}
    return [f"MISSING: gfx/flags/{x}.tga (run build_flag_tgas.py)" for x in files
            if x not in built or not os.path.exists(os.path.join(HERE, "gfx", "flags", x + ".tga"))]

def main():
    with tempfile.TemporaryDirectory() as tmp:
        mod = os.path.join(tmp, "mods", "Dynamic Tag Identity")
        for rel in _files(HERE):
            os.makedirs(os.path.dirname(os.path.join(mod, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(HERE, rel), os.path.join(mod, rel))
        if os.path.isdir(HET):
            os.symlink(os.path.realpath(HET), os.path.join(tmp, "Historical European Tags"))
        for script in SCRIPTS:
            subprocess.run([sys.executable, os.path.join(mod, "tools", script)],
                           check=True, stdout=subprocess.DEVNULL)
        bad = [f"DIFFERS: {rel}" for rel in _files(mod)
               if not os.path.exists(os.path.join(HERE, rel))
               or not filecmp.cmp(os.path.join(mod, rel), os.path.join(HERE, rel), shallow=False)]
    bad += missing_flags()
    print("\n".join(sorted(bad)) or "generated files are up to date")
    return bool(bad)

if __name__ == "__main__":
    sys.exit(main())
