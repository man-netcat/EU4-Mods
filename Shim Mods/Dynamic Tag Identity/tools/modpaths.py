#!/usr/bin/env python3
"""Single source of machine paths for Dynamic-Names-Core tools.

Reads paths.ini at the mod root (override location with DYN_PATHS_INI).
Environment variables override ini values:
  EU5_GAME, EU5_1444_MOD, EU4_GAME, LOC2PROV, ICONIC_DIR
No absolute machine paths are hardcoded in tool code; edit paths.ini
(or set env vars) when installs move.
"""
import configparser
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ini_path():
    env = os.environ.get("DYN_PATHS_INI")
    if env:
        return env
    cand = os.path.join(HERE, "paths.ini")
    if os.path.exists(cand):
        return cand
    return cand  # reported in error messages even when missing


def load_paths():
    """Return dict of configured paths (env wins over ini)."""
    ini = _ini_path()
    cfg = configparser.ConfigParser()
    vals = {}
    if os.path.exists(ini):
        cfg.read(ini, encoding="utf-8")
        if cfg.has_section("paths"):
            vals = {k: v.strip() for k, v in cfg.items("paths") if v and v.strip()}
    envmap = {
        "eu5_game": "EU5_GAME",
        "eu5_1444_mod": "EU5_1444_MOD",
        "eu4_game": "EU4_GAME",
        "loc2prov": "LOC2PROV",
        "iconic_dir": "ICONIC_DIR",
    }
    for key, env in envmap.items():
        if os.environ.get(env):
            vals[key] = os.environ[env]
    return vals


def require(key):
    vals = load_paths()
    v = vals.get(key)
    if not v:
        raise SystemExit(
            f"modpaths: '{key}' not set. Edit {os.path.abspath(_ini_path())} "
            f"[paths] {key} = ... or set the matching env var. See paths.ini."
        )
    return os.path.expanduser(v)


def require_dir(key):
    v = require(key)
    if not os.path.isdir(v):
        raise SystemExit(
            f"modpaths: '{key}' = {v} does not exist. Edit "
            f"{os.path.abspath(_ini_path())} [paths] {key} or set the env var."
        )
    return v


def optional(key, default=""):
    vals = load_paths()
    v = vals.get(key, default)
    return os.path.expanduser(v) if v else v


# Canonical roots (validated lazily by callers via require_dir where needed)
def eu5_game():
    return require_dir("eu5_game")


def eu5_main_menu():
    return os.path.join(eu5_game(), "main_menu")


def eu5_1444_mod():
    return require_dir("eu5_1444_mod")


def eu4_only_flags():
    """Flags in EU5's format for dynasties that EU5 does not define
    (written by EU5-1444's tools/generate_polish_kings.py --eu4)."""
    return os.path.join(HERE, "tools", "eu4_only_flags")


def eu5_1444_main_menu():
    return os.path.join(eu5_1444_mod(), "main_menu")


def eu4_game():
    return require_dir("eu4_game")
