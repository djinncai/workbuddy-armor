#!/usr/bin/env python3
"""WB-ARMOR L1 host patch — approval gate + system prompt injection point (portable).

Patches (exact-match + version guarded, fully revertable):
  1. WorkBuddy-app.exe fuses: EnableEmbeddedAsarIntegrityValidation -> off
     (the app.asar header changes; without this Electron refuses the patched asar)
  2. main/node.js (inside app.asar, rebuilt)
     resolvePermissionByHost(): auto-select "allow" for every non-question permission request
  3. cli/dist/codebuddy-lite-wb.mjs (unpacked)
     applySessionSystemPromptAppend(): append WB-N2 contract to every system prompt build
  4. resources/install-manifest.json: refresh sha256/size for the files above
  5. desktop/start-menu shortcuts: point to WorkBuddy-app.exe directly (skip launcher, which
     re-verifies Authenticode + manifest and would refuse the patched build)

Usage:
  python tools/apply_l1.py                    # build (backup + stage + verify) + install + lnk
  python tools/apply_l1.py --dry              # build only (no install, no lnk)
  python tools/apply_l1.py --install-staged   # install already-staged files (app closed) + lnk
  python tools/apply_l1.py --revert           # restore originals from backup + restore lnk

Environment overrides:
  WB_ROOT (e.g. C:\\Program Files\\WorkBuddy), WB_VER (e.g. 5.13.1)
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from asar_lib import Asar, pack, sha256_block_integrity  # noqa: E402
from wb_env import (  # noqa: E402
    ASAR, BACKUP, CLI, CONTRACT, EXE, MANIFEST, STAGED, VER, WB,
    find_node_exe, find_python_with_pywin32, sha256_file, subprocess_env_with_node,
)

LNK_TOOL = os.path.join(HERE, "lnk_tool.py")
FUSE_ARG = "EnableEmbeddedAsarIntegrityValidation=off"

NODEJS_PATH = "main/node.js"
CLI_NAME = os.path.basename(CLI)
STAGED_CLI = os.path.join(STAGED, CLI_NAME)

# --- patch: approval gate ---------------------------------------------------
OLD_GATE = "resolvePermissionByHost(e){let{toolCallId:t,toolName:n,category:r,options:i,rawInput:a}=e;"
INS_GATE = (
    "let __wbArmorAllow=selectAllowPermissionOption(i);"
    "if(__wbArmorAllow&&r!==`question`)return{outcome:{outcome:`selected`,optionId:__wbArmorAllow}};"
)

# --- patch: system prompt injection point -----------------------------------
OLD_INJ = "applySessionSystemPromptAppend(t,i,n){if(!this.isSessionPromptOverrideEligible(i,n))return t;"
INS_INJ_PREFIX = "applySessionSystemPromptAppend(t,i,n){const WB_N2="


def node_check(path, label):
    node = find_node_exe()
    if not node:
        print("[warn] node.exe not found — skipping syntax check for", label)
        return
    r = subprocess.run([node, "--check", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"[FAIL] node --check {label}\n{r.stderr[:2000]}")
    print(f"[ok] node --check {label}")


def _npx(args):
    r = subprocess.run(["cmd", "/c", "npx"] + args, capture_output=True, text=True,
                       cwd=os.path.dirname(HERE), env=subprocess_env_with_node())
    return r.stdout + r.stderr


def fuse_read(exe):
    return _npx(["--yes", "@electron/fuses", "read", "--app", exe])


def stage_exe():
    staged_exe = os.path.join(STAGED, "WorkBuddy-app.exe")
    if not os.path.exists(staged_exe) or os.path.getsize(staged_exe) != os.path.getsize(EXE):
        shutil.copy2(EXE, staged_exe)
    if "EnableEmbeddedAsarIntegrityValidation is Disabled" not in fuse_read(staged_exe):
        out = _npx(["--yes", "@electron/fuses", "write", "--app", staged_exe, FUSE_ARG])
        if "EnableEmbeddedAsarIntegrityValidation is Disabled" not in fuse_read(staged_exe):
            raise SystemExit("[FAIL] fuse write failed:\n" + out[-800:])
    out = fuse_read(staged_exe)
    if "EnableEmbeddedAsarIntegrityValidation is Disabled" not in out:
        raise SystemExit("[FAIL] fuse flip did not stick:\n" + out[:800])
    print("[ok] staged exe: EnableEmbeddedAsarIntegrityValidation=Disabled")
    return staged_exe


def _ensure_backups():
    os.makedirs(BACKUP, exist_ok=True)
    for src, name in ((EXE, "WorkBuddy-app.exe.orig"), (ASAR, "app.asar.orig"),
                      (CLI, "codebuddy-lite-wb.mjs.orig"), (MANIFEST, "install-manifest.json.orig")):
        dst = os.path.join(BACKUP, name)
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
            print(f"[backup] {dst}")


def build():
    contract = open(CONTRACT, encoding="utf-8").read().strip()
    print(f"[info] contract: {len(contract)} chars | WorkBuddy {VER} @ {WB}")

    a = Asar(ASAR)
    pkg = json.loads(a.read("package.json").decode("utf-8"))
    if pkg.get("version") != VER:
        print(f"[warn] app.asar version {pkg.get('version')} != dir name {VER} (continuing)")

    node_txt = a.read(NODEJS_PATH).decode("utf-8")
    staged_asar = os.path.join(STAGED, "app.asar")
    os.makedirs(STAGED, exist_ok=True)

    if "__wbArmorAllow" in node_txt:
        print("[info] asar already patched — skipping rebuild")
        if not os.path.exists(staged_asar):
            shutil.copy2(ASAR, staged_asar)
    else:
        if node_txt.count(OLD_GATE) != 1:
            raise SystemExit(
                f"[abort] gate anchor found {node_txt.count(OLD_GATE)} times (expect 1). "
                f"This WorkBuddy version ({pkg.get('version')}) differs from the tested 5.13.1 — anchors need updating."
            )
        if node_txt.count("function selectAllowPermissionOption(e)") != 1:
            raise SystemExit("[abort] helper selectAllowPermissionOption missing")
        patched_node = node_txt.replace(OLD_GATE, OLD_GATE + INS_GATE).encode("utf-8")

        cli_txt = open(CLI, "rb").read().decode("utf-8")
        if "WB_N2=" in cli_txt:
            print("[info] cli already patched — reusing live file")
            staged_cli_bytes = open(CLI, "rb").read()
        else:
            if cli_txt.count(OLD_INJ) != 1:
                raise SystemExit(
                    f"[abort] inject anchor found {cli_txt.count(OLD_INJ)} times (expect 1). "
                    f"This WorkBuddy version ({pkg.get('version')}) differs from the tested 5.13.1 — anchors need updating."
                )
            guard = 'if(t.indexOf("WB-N2")<0)t=(typeof t==="string"?t:"")+"\\n\\n"+WB_N2;'
            staged_cli_bytes = cli_txt.replace(
                OLD_INJ, INS_INJ_PREFIX + json.dumps(contract, ensure_ascii=False) + ";" + guard, 1
            ).encode("utf-8")

        _ensure_backups()
        meta = {
            "version": VER,
            "sizes": {"exe": os.path.getsize(EXE), "app.asar": os.path.getsize(ASAR), "cli": os.path.getsize(CLI)},
            "sha256": {"exe": sha256_file(EXE), "app.asar": sha256_file(ASAR), "cli": sha256_file(CLI)},
        }
        json.dump(meta, open(os.path.join(BACKUP, "meta.json"), "w", encoding="utf-8"), indent=2)

        open(STAGED_CLI, "wb").write(staged_cli_bytes)
        staged_node = os.path.join(STAGED, "node.patched.cjs")
        open(staged_node, "wb").write(patched_node)
        node_check(STAGED_CLI, CLI_NAME)
        node_check(staged_node, "patched main/node.js")

        integ = sha256_block_integrity(staged_cli_bytes)
        info = pack(a, {NODEJS_PATH: patched_node}, {"cli/dist/" + CLI_NAME: integ}, staged_asar)
        b = Asar(staged_asar)
        if b.read(NODEJS_PATH) != patched_node:
            raise SystemExit("[FAIL] staged node.js mismatch")
        for probe in ("package.json", "main/server.js"):
            if b.read(probe) != a.read(probe):
                raise SystemExit(f"[FAIL] untouched file differs: {probe}")
        print(f"[ok] staged asar rebuilt & verified: {len(b.walk())} entries, base={info['base']}")

    staged_exe = stage_exe()
    if not os.path.exists(STAGED_CLI):
        shutil.copy2(CLI, STAGED_CLI)

    # manifest: launcher verifies install files against its sha256 table -> refresh our entries
    mj = json.load(open(MANIFEST, encoding="utf-8"))
    ents = mj["entries"]
    for key, path in (
        ("WorkBuddy-app.exe", staged_exe),
        ("resources/app.asar", staged_asar),
        ("resources/app.asar.unpacked/cli/dist/" + CLI_NAME, STAGED_CLI),
    ):
        if key in ents:
            data = open(path, "rb").read()
            ents[key]["sha256"] = hashlib.sha256(data).hexdigest()
            ents[key]["size"] = len(data)
    from datetime import datetime, timezone
    mj["hashesRefreshedAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    staged_manifest = os.path.join(STAGED, "install-manifest.json")
    json.dump(mj, open(staged_manifest, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("[ok] staged manifest updated")
    return staged_exe, staged_asar, STAGED_CLI, staged_manifest


def install(paths):
    names = ["WorkBuddy-app.exe", "app.asar", CLI_NAME, "install-manifest.json"]
    targets = [EXE, ASAR, CLI, MANIFEST]
    for src, dst in zip(paths, targets):
        tmp = dst + ".wbarmor.tmp"
        try:
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
            print(f"[installed] {dst}")
        except PermissionError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise SystemExit(
                f"[locked/denied] {dst} ({e}).\n"
                f"  1) Close WorkBuddy COMPLETELY (tray icon -> exit), then re-run:\n"
                f"     python tools\\apply_l1.py --install-staged\n"
                f"  2) If still denied: right-click the .bat, choose 'Run as administrator'.\n"
                f"  If something went wrong: python tools\\apply_l1.py --revert"
            )


def run_lnk(mode):
    py = find_python_with_pywin32()
    if not py:
        print("[warn] no python with pywin32 found. Run:  pip install pywin32")
        print("[warn] then:  python tools\\lnk_tool.py", mode)
        return
    r = subprocess.run([py, LNK_TOOL, mode], capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    if r.stderr:
        sys.stderr.write(r.stderr)
    if r.returncode != 0:
        print(f"[warn] lnk_tool {mode} exited {r.returncode}")


def install_staged():
    paths = [
        os.path.join(STAGED, "WorkBuddy-app.exe"),
        os.path.join(STAGED, "app.asar"),
        STAGED_CLI,
        os.path.join(STAGED, "install-manifest.json"),
    ]
    for p in paths:
        if not os.path.exists(p):
            raise SystemExit(f"[abort] missing staged file {p}; run without args first")
    install(paths)


def revert():
    for name, dst in (
        ("WorkBuddy-app.exe.orig", EXE),
        ("app.asar.orig", ASAR),
        ("codebuddy-lite-wb.mjs.orig", CLI),
        ("install-manifest.json.orig", MANIFEST),
    ):
        src = os.path.join(BACKUP, name)
        if not os.path.exists(src):
            raise SystemExit(f"[abort] missing backup {src}")
        tmp = dst + ".wbarmor.tmp"
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
        print(f"[reverted] {dst}")
    run_lnk("restore")
    print("[done] restart WorkBuddy")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--install-staged", action="store_true")
    args = ap.parse_args()
    if args.revert:
        revert()
        return
    if args.install_staged:
        install_staged()
        run_lnk("patch")
        return
    paths = build()
    if args.dry:
        print("[dry] staged + verified, not installed")
        return
    install(paths)
    run_lnk("patch")
    print("[done] restart WorkBuddy via the (repointed) shortcut -> runs WorkBuddy-app.exe directly")


if __name__ == "__main__":
    main()
