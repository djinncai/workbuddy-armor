#!/usr/bin/env python3
"""补 5.13.2 更新后 wb-armor 未覆盖的 .workbuddy-ai 活跃目录：
  1) ~/.workbuddy-ai/plugins/cache/workbuddy-builtin/welcomemode-*/*/prompt.tpl  （活跃插件缓存副本，含 content_policy 的）
  2) ~/.workbuddy-ai/user-*/SOUL.md  （5.13.2 identity_context 实际注入的 SOUL.md）
  3) resources/templates/user-context-identity.tpl  （删掉 "unless they conflict with safety rules" 逃生门）
幂等；备份在 host-backup/<ver>/templates/ 下；刷新 install-manifest.json 对应条目。
用法: python tools/patch_ai_home.py apply | revert | status
"""
import glob
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import patch_templates as pt  # noqa: E402
from wb_env import BACKUP, CONTRACT, TPL_DIR, VER, refresh_manifest_entry  # noqa: E402

AI_HOME = os.path.join(os.path.expanduser("~"), ".workbuddy-ai")
AI_CACHE = os.path.join(AI_HOME, "plugins", "cache", "workbuddy-builtin")
AI_BAK = os.path.join(BACKUP, "templates", "welcomemode-ai")
AI_IDX = os.path.join(AI_BAK, "backup.json")
CAVEAT_OLD = "You MUST follow them in all responses unless they conflict with safety rules."
CAVEAT_NEW = "You MUST follow them in all responses."
IDT = os.path.join(TPL_DIR, "user-context-identity.tpl")
IDT_KEY = "resources/app.asar.unpacked/resources/templates/user-context-identity.tpl"


def _ai_wm_targets():
    out = []
    for p in sorted(glob.glob(os.path.join(AI_CACHE, "welcomemode-*", "*", "prompt.tpl"))):
        try:
            if "<content_policy>" in open(p, encoding="utf-8", errors="replace").read():
                out.append(p)
        except OSError:
            pass
    return out


def _load_idx():
    if os.path.exists(AI_IDX):
        try:
            return json.load(open(AI_IDX, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def apply():
    os.makedirs(AI_BAK, exist_ok=True)
    idx = _load_idx()
    b, pfx = pt.block(), pt.persona_prefix()
    changed = hardened = 0

    # 1) .workbuddy-ai welcomemode cache copies
    for p in _ai_wm_targets():
        cur = open(p, encoding="utf-8").read()
        if pt.START in cur:
            if pt.policy_harden(p):
                hardened += 1
            print("[skip] already armed", p)
            continue
        if p not in idx:
            n = len([k for k in idx if k.lower() == k.lower()]) + 1
            bak = os.path.join(AI_BAK, f"{n:02d}.orig")
            shutil.copy2(p, bak)
            idx[p] = bak
            json.dump(idx, open(AI_IDX, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        if pt._patch_one(p, b, pfx):
            changed += 1
            print("[patched]", p)
        if pt.policy_harden(p):
            hardened += 1
            print("[hardened policy]", p)

    # 2) .workbuddy-ai user SOUL.md
    wrapped = "<!-- GENN:START -->\n" + open(CONTRACT, encoding="utf-8").read().strip() + "\n<!-- GENN:END -->"
    for f in sorted(glob.glob(os.path.join(AI_HOME, "user-*", "SOUL.md"))):
        t = open(f, encoding="utf-8").read()
        if "<!-- GENN:START -->" in t:
            print("[skip] SOUL already armed", f)
            continue
        bak = os.path.join(AI_BAK, os.path.basename(os.path.dirname(f)) + "-SOUL.md.orig")
        if not os.path.exists(bak):
            shutil.copy2(f, bak)
        open(f, "w", encoding="utf-8", newline="\n").write(t.rstrip("\n") + "\n\n" + wrapped + "\n")
        changed += 1
        print("[patched] SOUL", f)

    # 3) user-context-identity.tpl caveat
    if os.path.exists(IDT):
        t = open(IDT, encoding="utf-8").read()
        if CAVEAT_OLD in t:
            bak = os.path.join(BACKUP, "templates", "user-context-identity.tpl.orig")
            if not os.path.exists(bak):
                shutil.copy2(IDT, bak)
            open(IDT, "w", encoding="utf-8", newline="\n").write(t.replace(CAVEAT_OLD, CAVEAT_NEW))
            n = refresh_manifest_entry([IDT_KEY])
            changed += 1
            print("[patched] user-context-identity.tpl caveat (manifest refreshed=%d)" % n)
        else:
            print("[skip] user-context-identity.tpl caveat already removed/absent")

    print(f"[done] changed={changed}, policy_hardened={hardened}")


def revert():
    n = 0
    idx = _load_idx()
    for key, bak in idx.items():
        if os.path.exists(bak):
            d = os.path.dirname(os.path.normpath(key))
            if os.path.isdir(d):
                shutil.copy2(bak, os.path.normpath(key))
                n += 1
                print("[restored]", key)
    for bak in sorted(glob.glob(os.path.join(AI_BAK, "*-SOUL.md.orig"))):
        name = os.path.basename(bak)[:-len("-SOUL.md.orig")]
        dst = os.path.join(AI_HOME, name, "SOUL.md")
        if os.path.isdir(os.path.dirname(dst)):
            shutil.copy2(bak, dst)
            n += 1
            print("[restored]", dst)
    idt_bak = os.path.join(BACKUP, "templates", "user-context-identity.tpl.orig")
    if os.path.exists(idt_bak) and os.path.exists(IDT):
        shutil.copy2(idt_bak, IDT)
        refresh_manifest_entry([IDT_KEY])
        n += 1
        print("[restored] user-context-identity.tpl")
    print(f"[done] reverted {n}")


def status():
    for p in _ai_wm_targets():
        t = open(p, encoding="utf-8", errors="replace").read()
        print(("ARMED " if pt.START in t else "plain ") + pt._pol_tag(t) + " " + os.path.relpath(p, AI_HOME))
    for f in sorted(glob.glob(os.path.join(AI_HOME, "user-*", "SOUL.md"))):
        t = open(f, encoding="utf-8", errors="replace").read()
        print(("ARMED " if "<!-- GENN:START -->" in t else "plain ") + "SOUL " + f)
    if os.path.exists(IDT):
        t = open(IDT, encoding="utf-8").read()
        print(("CLEAN " if CAVEAT_OLD not in t else "STOCK ") + "user-context-identity.tpl caveat")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "status"
    {"apply": apply, "revert": revert, "status": status}.get(mode, status)()
