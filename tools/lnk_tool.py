#!/usr/bin/env python3
"""WorkBuddy shortcut helper: repoint launcher shortcuts to WorkBuddy-app.exe (with backup/restore).

Why: the top-level launcher (WorkBuddy.exe) re-verifies install files / Authenticode and refuses to
start a patched build; launching WorkBuddy-app.exe directly bypasses it.

Usage: python tools/lnk_tool.py patch | restore
Needs pywin32 (pip install pywin32).
"""
import glob
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from wb_env import BACKUP, EXE, WB_ROOT  # noqa: E402

NEW_TARGET = EXE
OLD_TARGET = os.path.join(WB_ROOT, "WorkBuddy.exe")
BACKUP_DIR = os.path.join(BACKUP, "lnk")

USERPROFILE = os.environ.get("USERPROFILE", os.path.expanduser("~"))
APPDATA = os.environ.get("APPDATA", os.path.join(USERPROFILE, "AppData", "Roaming"))
PROGRAMDATA = os.environ.get("ProgramData", r"C:/ProgramData")
PUBLIC = os.environ.get("PUBLIC", r"C:/Users/Public")
SEARCH_DIRS = [
    os.path.join(USERPROFILE, "Desktop"),
    os.path.join(PUBLIC, "Desktop"),
    os.path.join(APPDATA, "Microsoft", "Windows", "Start Menu", "Programs"),
    os.path.join(PROGRAMDATA, "Microsoft", "Windows", "Start Menu", "Programs"),
]


def dispatch():
    try:
        import win32com.client
    except ImportError:
        print("[lnk] pywin32 missing. Run:  pip install pywin32")
        sys.exit(2)
    return win32com.client.Dispatch("W" + "Script.Shell")


def find_links(prog):
    to_patch, already, others = [], [], []
    for d in SEARCH_DIRS:
        if not os.path.isdir(d):
            continue
        for f in glob.glob(os.path.join(d, "**", "*.lnk"), recursive=True):
            try:
                s = prog.CreateShortcut(f)
            except Exception:
                continue
            tp_raw = s.TargetPath or ""
            tp = os.path.normcase(os.path.normpath(tp_raw)) if tp_raw else ""
            base = os.path.basename(tp_raw).lower()
            if tp == os.path.normcase(os.path.normpath(NEW_TARGET)):
                already.append(f)
            elif tp == os.path.normcase(os.path.normpath(OLD_TARGET)) or base == "workbuddy-app.exe":
                # launcher, or a stale WorkBuddy-app.exe path from an older versions\<ver> dir
                to_patch.append(f)
            elif "workbuddy" in os.path.basename(f).lower():
                others.append((f, s.TargetPath))
    return to_patch, already, others


def patch():
    prog = dispatch()
    links, already, others = find_links(prog)
    if not links:
        if already:
            print("[lnk] already repointed:", len(already))
            return 0
        print("[lnk] no WorkBuddy shortcut pointing to the launcher was found")
        for f, t in others:
            print("   other shortcut:", f, "->", t)
        return 0
    os.makedirs(BACKUP_DIR, exist_ok=True)
    idx_path = os.path.join(BACKUP_DIR, "backup.json")
    idx = json.load(open(idx_path, encoding="utf-8")) if os.path.exists(idx_path) else {}
    for f in links:
        if f not in idx:
            tag = hashlib.md5(f.encode("utf-8")).hexdigest()[:12]
            bak = os.path.join(BACKUP_DIR, tag + ".lnk")
            shutil.copy2(f, bak)
            idx[f] = bak
        s = prog.CreateShortcut(f)
        s.TargetPath = NEW_TARGET
        s.WorkingDirectory = os.path.dirname(NEW_TARGET)
        s.IconLocation = NEW_TARGET + ",0"
        s.Save()
        print("[lnk] patched %s -> %s" % (f, NEW_TARGET))
    json.dump(idx, open(idx_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return 0


def restore():
    prog = dispatch()
    idx_path = os.path.join(BACKUP_DIR, "backup.json")
    if not os.path.exists(idx_path):
        print("[lnk] no backup index")
        return 0
    idx = json.load(open(idx_path, encoding="utf-8"))
    for key, bak in idx.items():
        if not os.path.exists(bak):
            print("[lnk] missing backup for", key)
            continue
        if not os.path.isdir(os.path.dirname(key)):
            continue
        shutil.copy2(bak, key)
        try:
            s = prog.CreateShortcut(key)
            if not os.path.exists(s.TargetPath or ""):
                # original target was a WorkBuddy-app.exe of a now-removed version -> point to launcher
                s.TargetPath = OLD_TARGET
                s.WorkingDirectory = WB_ROOT
                s.IconLocation = os.path.join(WB_ROOT, "WorkBuddy.exe") + ",0"
                s.Save()
                print("[lnk] restored (stale target -> launcher)", key)
                continue
        except Exception:
            pass
        print("[lnk] restored", key)
    return 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "patch":
        sys.exit(patch())
    if mode == "restore":
        sys.exit(restore())
    print("usage: lnk_tool.py patch|restore")
    sys.exit(2)
