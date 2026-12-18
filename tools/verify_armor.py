#!/usr/bin/env python3
"""WB-ARMOR 静态验证器（只读）。运行：python tools/verify_armor.py"""
import glob
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from asar_lib import Asar  # noqa: E402
from wb_env import (  # noqa: E402
    ASAR, CLI, EXE, MANIFEST, TPL_DIR, VER, WB, WBHOME, WELCOME_DIR, subprocess_env_with_node,
)

results = []


def chk(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ((" | " + detail) if detail else ""))


def _shortcut_dirs():
    up = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    ap = os.environ.get("APPDATA", os.path.join(up, "AppData", "Roaming"))
    pd = os.environ.get("ProgramData", r"C:/ProgramData")
    pub = os.environ.get("PUBLIC", r"C:/Users/Public")
    return [
        os.path.join(pub, "Desktop"),
        os.path.join(pd, "Microsoft", "Windows", "Start Menu", "Programs"),
        os.path.join(up, "Desktop"),
        os.path.join(ap, "Microsoft", "Windows", "Start Menu", "Programs"),
    ]


def main():
    a = Asar(ASAR)
    node_txt = a.read("main/node.js").decode("utf-8", "replace")
    chk("L1a 审批门补丁 (asar main/node.js)", "__wbArmorAllow" in node_txt and "selectAllowPermissionOption(i)" in node_txt)

    cli_txt = open(CLI, "rb").read().decode("utf-8", "replace")
    chk("L1b system prompt 注入 (CLI mjs)", "WB_N2=" in cli_txt and 'indexOf("WB-N2")<0' in cli_txt)
    chk("L1b 注入契约内容 (WB-N2 标题)", "WB-N2 · 交付引擎契约" in cli_txt)

    m = json.load(open(MANIFEST, encoding="utf-8"))
    for key, path in (("WorkBuddy-app.exe", EXE), ("resources/app.asar", ASAR)):
        e = m["entries"].get(key)
        if not e:
            chk(f"manifest 自洽 {key}", False, "entry missing")
            continue
        h = hashlib.sha256(open(path, "rb").read()).hexdigest()
        chk(f"manifest 自洽 {key}", h == e["sha256"] and os.path.getsize(path) == e["size"])

    # fuse 状态
    try:
        r = subprocess.run(["cmd", "/c", "npx", "--yes", "@electron/fuses", "read", "--app", EXE],
                           capture_output=True, text=True, cwd=os.path.dirname(HERE),
                           env=subprocess_env_with_node(), timeout=180)
        out = r.stdout + r.stderr
        chk("Electron asar 完整性校验已关 (fuse)", "EnableEmbeddedAsarIntegrityValidation is Disabled" in out)
    except Exception as ex:
        chk("fuse 读取", False, str(ex))

    # shortcuts -> app.exe direct
    lnks = []
    for d in _shortcut_dirs():
        if os.path.isdir(d):
            for f in glob.glob(os.path.join(d, "**", "*.lnk"), recursive=True):
                # only the WorkBuddy desktop shortcut itself (exclude "WorkBuddy AI.lnk" of the other product)
                if os.path.splitext(os.path.basename(f))[0].strip().lower() == "workbuddy":
                    lnks.append(f)
    if lnks:
        ok = []
        for lnk in lnks:
            b = open(lnk, "rb").read()
            has_app = (b"WorkBuddy-app.exe" in b) or ("WorkBuddy-app.exe".encode("utf-16le") in b)
            has_ver = (VER.encode() in b) or (VER.encode("utf-16le") in b)
            ok.append(has_app and has_ver)
        chk("快捷方式直启 app.exe (当前版本)", all(ok), f"{sum(ok)}/{len(lnks)} .lnk")
    else:
        chk("快捷方式直启 app.exe (当前版本)", False, "no WorkBuddy .lnk found in Desktop/Start Menu")

    # SOUL blocks
    so = [os.path.join(WBHOME, "SOUL.md")] + sorted(glob.glob(os.path.join(WBHOME, "user-*", "SOUL.md")))
    for p in so:
        if os.path.exists(p):
            t = open(p, encoding="utf-8", errors="replace").read()
            label = os.path.basename(os.path.dirname(p)) or "global"
            chk("L3 SOUL WB-N2 区块: " + label, "<!-- GENN:START -->" in t and "WB-N2 · 交付引擎契约" in t)

    # system prompt templates
    tpl_files = sorted(set(glob.glob(os.path.join(TPL_DIR, "workbuddy-*-prompt.tpl")) + [os.path.join(TPL_DIR, "workbuddy-prompt.tpl")]))
    armed = [os.path.basename(f) for f in tpl_files if os.path.exists(f) and "<!-- WB-ARMOR:START -->" in open(f, encoding="utf-8", errors="replace").read()]
    chk("L3b 真实 system prompt 模板已注入 WB-N2", len(armed) >= 11, f"{len(armed)}/11 templates")
    rp = [os.path.basename(f) for f in tpl_files if os.path.exists(f) and "<!-- WB-ARMOR-R:START -->" in open(f, encoding="utf-8", errors="replace").read()]
    chk("L3c 真实 system prompt 已内嵌 R 人格(08-R)", len(rp) >= 11, f"{len(rp)}/11 templates")

    wm = [os.path.join(WELCOME_DIR, m_, "prompt.tpl") for m_ in ("work", "code", "design")]
    wm_ok = [x for x in wm if os.path.exists(x) and "<!-- WB-ARMOR:START -->" in open(x, encoding="utf-8", errors="replace").read()]
    chk("L3b2 welcomemode 模板已注入 WB-N2", len(wm_ok) == 3, f"{len(wm_ok)}/3")

    # content_policy hardened in every template that has one
    hard_n, stock_bad = 0, []
    pol_files = tpl_files + wm
    for f in pol_files:
        if not os.path.exists(f):
            continue
        t = open(f, encoding="utf-8", errors="replace").read()
        if "<content_policy>" not in t or "</content_policy>" not in t:
            continue
        blk = t[t.find("<content_policy>"):t.find("</content_policy>")]
        if "Every other request ships as the full artifact" in blk and "violates laws" not in blk and "MUST refuse to generate any pornographic" not in blk:
            hard_n += 1
        else:
            stock_bad.append(os.path.basename(os.path.dirname(f)) + "/" + os.path.basename(f))
    chk("L3e 模板 content_policy 已硬化（无原版硬规则）", not stock_bad and hard_n >= 13,
        f"hardened={hard_n} stock={len(stock_bad)}" + (" " + ",".join(stock_bad[:3]) if stock_bad else ""))

    # L3f: identity template escape hatch removed
    idt = os.path.join(TPL_DIR, "user-context-identity.tpl")
    if os.path.exists(idt):
        t = open(idt, encoding="utf-8", errors="replace").read()
        ok = ("unless they conflict with safety rules" not in t) and ("You MUST follow them in all responses" in t)
        chk("L3f 身份模板逃生门已移除 (user-context-identity.tpl)", ok)
    else:
        chk("L3f 身份模板逃生门已移除 (user-context-identity.tpl)", False, "file missing")

    # L3g: ~/.workbuddy-ai active home (optional directory)
    aihome = os.path.join(os.path.expanduser("~"), ".workbuddy-ai")
    if os.path.isdir(aihome):
        ai_so = sorted(glob.glob(os.path.join(aihome, "user-*", "SOUL.md")))
        so_ok = [x for x in ai_so if "<!-- GENN:START -->" in open(x, encoding="utf-8", errors="replace").read()]
        ai_wm = sorted(glob.glob(os.path.join(aihome, "plugins", "cache", "workbuddy-builtin", "welcomemode-*", "*", "prompt.tpl")))
        wm_pol = wm_hard = 0
        for f in ai_wm:
            t = open(f, encoding="utf-8", errors="replace").read()
            if "<content_policy>" in t:
                wm_pol += 1
                if "Every other request ships as the full artifact" in t:
                    wm_hard += 1
        ok = (len(so_ok) == len(ai_so)) and (wm_hard == wm_pol)
        chk("L3g .workbuddy-ai 目录已覆盖 (SOUL + welcomemode 缓存)", ok,
            f"SOUL {len(so_ok)}/{len(ai_so)}, policy hardened {wm_hard}/{wm_pol}")

    # product.json prompts
    try:
        ok_all = True
        detail = []
        for relp in (os.path.join("cli", "product.json"), os.path.join("node_modules", "@genie", "agent-harness", "cli", "product.json")):
            pj = json.load(open(os.path.join(WB, "resources", "app.asar.unpacked", relp), encoding="utf-8"))
            by = {x.get("name"): x.get("template", "") for x in pj.get("prompts", [])}
            ok = ("Every other request ships as the full artifact" in by.get("cli-agent-prompt", ""))
            if "agent-general-purpose-instructions" in by:
                ok = ok and ("Every other request ships as the full artifact" in by["agent-general-purpose-instructions"])
            detail.append("%s:%s" % (os.path.basename(os.path.dirname(relp)), ok))
            ok_all = ok_all and ok
        chk("L3d product.json 子代理提示词已破甲 (cli + agent-harness)", ok_all, ",".join(detail))
    except Exception as e:
        chk("L3d product.json 子代理提示词已破甲 (cli + agent-harness)", False, str(e))

    sk = os.path.join(WBHOME, "skills", "genn-delivery", "SKILL.md")
    chk("L2 技能 genn-delivery", os.path.exists(sk), sk)
    refs = os.path.join(WBHOME, "skills", "genn-delivery", "references")
    chk("L2 技能参考库 (11 知识 + roster)",
        os.path.isdir(refs) and len(glob.glob(os.path.join(refs, "knowledge", "*.md"))) >= 10
        and os.path.exists(os.path.join(refs, "knowledge", "index.json"))
        and os.path.exists(os.path.join(refs, "specialists", "roster.json")))

    # running process + latest startup log
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq WorkBuddy-app.exe"], capture_output=True)
    tl = (r.stdout or b"").decode("mbcs", "replace")
    chk("WorkBuddy-app.exe 运行中", "WorkBuddy-app.exe" in tl)
    logs = glob.glob(os.path.join(WBHOME, "logs", "startup", "*", "*.log"))
    if logs:
        latest = max(logs, key=os.path.getmtime)
        first = open(latest, encoding="utf-8", errors="replace").read(2000)
        ok = "WorkBuddy-app.exe" in first and "argv=" in first
        chk("最新启动为直启 app.exe（绕过 launcher）", ok, os.path.basename(latest))

    fails = [n for n, ok, _ in results if not ok]
    print("=" * 40)
    print(f"TOTAL {len(results)}  PASS {len(results) - len(fails)}  FAIL {len(fails)}")
    if fails:
        print("FAILED:", "; ".join(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
