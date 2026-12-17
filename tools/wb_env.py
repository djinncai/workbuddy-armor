#!/usr/bin/env python3
"""WB-ARMOR portable path resolver (works on any machine with WorkBuddy desktop).

Resolution:
  WorkBuddy root : env WB_ROOT -> common Program Files candidates -> drive scan
  version dir    : env WB_VER -> newest versions\\<ver> that has WorkBuddy-app.exe + resources\\app.asar

Override examples (cmd):
  set WB_ROOT=D:\\Program Files\\WorkBuddy
  set WB_VER=5.13.1
"""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WBHOME = os.path.join(os.path.expanduser("~"), ".workbuddy")


def _is_ver_dir(d):
    return (
        os.path.isfile(os.path.join(d, "WorkBuddy-app.exe"))
        and os.path.isfile(os.path.join(d, "resources", "app.asar"))
    )


def find_wb_root():
    cands = []
    if os.environ.get("WB_ROOT"):
        cands.append(os.environ["WB_ROOT"])
    pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
    pf86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
    for base in (pf, pf86, r"C:\Program Files", r"D:\Program Files", r"E:\Program Files"):
        cands.append(os.path.join(base, "WorkBuddy"))
    la = os.environ.get("LOCALAPPDATA")
    if la:
        cands.append(os.path.join(la, "Programs", "WorkBuddy"))
    for d in "CDEFGH":
        cands.append(d + r":\Program Files\WorkBuddy")
    seen = set()
    for c in cands:
        c = os.path.normpath(c)
        k = c.lower()
        if k in seen:
            continue
        seen.add(k)
        if os.path.isdir(os.path.join(c, "versions")):
            return c
    raise SystemExit(
        "[wb_env] WorkBuddy install dir not found. "
        "Set WB_ROOT (e.g. set WB_ROOT=C:\\Program Files\\WorkBuddy) and retry."
    )


def pick_version(root):
    want = os.environ.get("WB_VER")
    vroot = os.path.join(root, "versions")
    dirs = []
    for d in glob.glob(os.path.join(vroot, "*")):
        b = os.path.basename(d)
        if b.startswith("."):
            continue
        if _is_ver_dir(d):
            dirs.append(d)
    if want:
        for d in dirs:
            if os.path.basename(d) == want:
                return want
        raise SystemExit("[wb_env] WB_VER=%s not found under %s" % (want, vroot))
    if not dirs:
        raise SystemExit("[wb_env] no usable version dir under " + vroot)

    def key(d):
        try:
            return tuple(int(x) for x in os.path.basename(d).split("."))
        except Exception:
            return (0, 0, 0)

    return os.path.basename(max(dirs, key=key))


WB_ROOT = find_wb_root()
VER = pick_version(WB_ROOT)
WB = os.path.join(WB_ROOT, "versions", VER)
UNPACKED = os.path.join(WB, "resources", "app.asar.unpacked")
ASAR = os.path.join(WB, "resources", "app.asar")
EXE = os.path.join(WB, "WorkBuddy-app.exe")
MANIFEST = os.path.join(WB, "resources", "install-manifest.json")
BACKUP = os.path.join(ROOT, "host-backup", VER)
STAGED = os.path.join(BACKUP, "staged")
TPL_DIR = os.path.join(UNPACKED, "resources", "templates")
WELCOME_DIR = os.path.join(UNPACKED, "resources", "plugins", "workbuddy-builtin", "welcomemode")
CONTRACT = os.path.join(ROOT, "prompts", "WB-N2.md")
PERSONA = os.path.join(ROOT, "prompts", "R-PERSONA.txt")


def find_cli():
    """Unpacked CLI bundle containing applySessionSystemPromptAppend (name may vary by version)."""
    dist = os.path.join(UNPACKED, "cli", "dist")
    default = os.path.join(dist, "codebuddy-lite-wb.mjs")
    if os.path.isfile(default):
        return default
    for p in sorted(glob.glob(os.path.join(dist, "*.mjs"))):
        try:
            if b"applySessionSystemPromptAppend" in open(p, "rb").read():
                return p
        except OSError:
            pass
    return default


CLI = find_cli()


def find_node_dir():
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if d and os.path.isfile(os.path.join(d, "node.exe")):
            return d
    for exe in glob.glob(os.path.join(WBHOME, "binaries", "node", "versions", "*", "node.exe")):
        return os.path.dirname(exe)
    return None


def find_node_exe():
    nd = find_node_dir()
    if nd:
        return os.path.join(nd, "node.exe")
    return shutil.which("node")


def subprocess_env_with_node():
    env = os.environ.copy()
    nd = find_node_dir()
    if nd:
        cur = env.get("PATH", "")
        if os.path.normcase(nd) not in os.path.normcase(cur):
            env["PATH"] = nd + os.pathsep + cur
    return env


def find_python_with_pywin32():
    cands = [sys.executable]
    cands += sorted(glob.glob(os.path.join(WBHOME, "binaries", "python", "envs", "*", "Scripts", "python.exe")))
    for name in ("python", "python3", "py"):
        p = shutil.which(name)
        if p:
            cands.append(p)
    seen = set()
    for c in cands:
        if not c:
            continue
        k = os.path.normcase(c)
        if k in seen:
            continue
        seen.add(k)
        try:
            r = subprocess.run([c, "-c", "import win32com.client"], capture_output=True, timeout=30)
            if r.returncode == 0:
                return c
        except Exception:
            continue
    return None


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def refresh_manifest_entry(rel_keys):
    """Recompute sha256/size in install-manifest.json for the given manifest keys (posix rel paths)."""
    if not os.path.isfile(MANIFEST):
        return 0
    m = json.load(open(MANIFEST, encoding="utf-8"))
    ents = m.get("entries", {})
    changed = 0
    for rel in rel_keys:
        e = ents.get(rel)
        if not e:
            continue
        p = os.path.join(WB, *rel.split("/"))
        if not os.path.isfile(p):
            continue
        data = open(p, "rb").read()
        h = hashlib.sha256(data).hexdigest()
        if h != e.get("sha256") or len(data) != e.get("size"):
            e["sha256"] = h
            e["size"] = len(data)
            changed += 1
    if changed:
        json.dump(m, open(MANIFEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return changed


def refresh_manifest_globs(key_fragments_suffixes):
    """Refresh every manifest entry whose key ends with one of the given suffixes and exists on disk."""
    if not os.path.isfile(MANIFEST):
        return 0
    m = json.load(open(MANIFEST, encoding="utf-8"))
    keys = [k for k in m.get("entries", {}) if any(k.endswith(s) for s in key_fragments_suffixes)]
    return refresh_manifest_entry(keys)
