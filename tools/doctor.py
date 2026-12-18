#!/usr/bin/env python3
"""WB-ARMOR pre-flight doctor (read-only).

Run BEFORE apply_all.bat / host_apply.bat:
    python tools/doctor.py

Checks: Python version, WorkBuddy install + version + patch anchors, admin/write
permission, WorkBuddy running, pywin32, node/npx, npm registry reachability, disk
space for backups, existing backups, shortcut state.

Exit code: 0 = ready, 1 = blocker(s) found.
"""
import ctypes
import glob
import json
import os
import shutil
import socket
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RESULTS = []


def add(level, name, detail=""):
    RESULTS.append((level, name, detail))


def _tasklist_running():
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq WorkBuddy-app.exe"], capture_output=True)
        return b"WorkBuddy-app.exe" in (r.stdout or b"")
    except Exception:
        return False


def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _shortcut_state(dirs, ver=""):
    likes = []
    for d in dirs:
        if os.path.isdir(d):
            for f in glob.glob(os.path.join(d, "**", "*.lnk"), recursive=True):
                if os.path.splitext(os.path.basename(f))[0].strip().lower() == "workbuddy":
                    likes.append(f)
    armed = 0
    for f in likes:
        b = open(f, "rb").read()
        has_app = (b"WorkBuddy-app.exe" in b) or ("WorkBuddy-app.exe".encode("utf-16le") in b)
        has_ver = (ver.encode() in b) or (ver.encode("utf-16le") in b) if ver else True
        if has_app and has_ver:
            armed += 1
    return len(likes), armed


def main():
    # --- Python -------------------------------------------------------------
    v = sys.version_info
    if (v.major, v.minor) < (3, 10):
        add("BLOCKER", "Python", f"{v.major}.{v.minor}.{v.micro} < 3.10")
    else:
        add("OK", "Python", f"{v.major}.{v.minor}.{v.micro} ({sys.executable})")

    # --- wb_env (WorkBuddy install / version) -------------------------------
    try:
        import wb_env as E
    except SystemExit as ex:
        add("BLOCKER", "WorkBuddy install", str(ex))
        return finish()

    add("OK", "WorkBuddy install", f"{E.WB_ROOT}  (ver {E.VER})")

    from asar_lib import Asar
    try:
        a = Asar(E.ASAR)
        pkg = json.loads(a.read("package.json").decode("utf-8"))
        pkg_ver = pkg.get("version")
        if pkg_ver in ("5.13.1", "5.13.2"):
            add("OK", "WorkBuddy version", f"{pkg_ver} (tested)")
        else:
            add("WARN", "WorkBuddy version", f"{pkg_ver} != tested 5.13.1/5.13.2 (anchors will decide)")
    except Exception as ex:
        add("BLOCKER", "app.asar readable", str(ex))
        return finish()

    # --- anchors: gate (asar main/node.js) ---------------------------------
    OLD_GATE = "resolvePermissionByHost(e){let{toolCallId:t,toolName:n,category:r,options:i,rawInput:a}=e;"
    try:
        node_txt = a.read("main/node.js").decode("utf-8")
        if "__wbArmorAllow" in node_txt:
            add("OK", "L1 anchor (main/node.js)", "already patched")
        elif node_txt.count(OLD_GATE) == 1 and node_txt.count("function selectAllowPermissionOption(e)") == 1:
            add("OK", "L1 anchor (main/node.js)", "gate anchor matched (patchable)")
        else:
            add("BLOCKER", "L1 anchor (main/node.js)", "anchor mismatch — this version needs updated anchors in tools/apply_l1.py")
    except Exception as ex:
        add("BLOCKER", "main/node.js read", str(ex))

    # --- anchors: injection (CLI bundle) -----------------------------------
    OLD_INJ = "applySessionSystemPromptAppend(t,i,n){if(!this.isSessionPromptOverrideEligible(i,n))return t;"
    if not os.path.exists(E.CLI):
        add("BLOCKER", "CLI bundle", f"not found: {E.CLI}")
    else:
        try:
            cli_txt = open(E.CLI, "rb").read().decode("utf-8", "replace")
            if "WB_N2=" in cli_txt:
                add("OK", "L1 anchor (CLI bundle)", "already patched")
            elif cli_txt.count(OLD_INJ) == 1:
                add("OK", "L1 anchor (CLI bundle)", "inject anchor matched (patchable)")
            else:
                add("BLOCKER", "L1 anchor (CLI bundle)", "anchor mismatch — this version needs updated anchors in tools/apply_l1.py")
        except Exception as ex:
            add("BLOCKER", "CLI bundle read", str(ex))

    # --- templates / product.json state ------------------------------------
    tpls = sorted(set(glob.glob(os.path.join(E.TPL_DIR, "workbuddy-*-prompt.tpl")) + [os.path.join(E.TPL_DIR, "workbuddy-prompt.tpl")]))
    armed_t = 0
    for f in tpls:
        try:
            if "<!-- WB-ARMOR:START -->" in open(f, encoding="utf-8", errors="replace").read():
                armed_t += 1
        except OSError:
            pass
    if not tpls:
        add("WARN", "Templates", f"none found under {E.TPL_DIR}")
    elif armed_t == len(tpls):
        add("OK", "Templates", f"{armed_t}/{len(tpls)} already armed")
    else:
        add("OK", "Templates", f"{len(tpls)} files, {len(tpls) - armed_t} pending -> patch_templates.py will handle")

    prod_ok = 0
    prod_need = 0
    for relp in ("cli/product.json", "node_modules/@genie/agent-harness/cli/product.json"):
        p = os.path.join(E.UNPACKED, *relp.split("/"))
        if not os.path.exists(p):
            continue
        try:
            j = json.load(open(p, encoding="utf-8"))
            for it in j.get("prompts", []):
                if it.get("name") in ("cli-agent-prompt", "agent-general-purpose-instructions"):
                    t = it.get("template", "")
                    if "Every other request ships as the full artifact" in t:
                        prod_ok += 1
                    elif "<content_policy>" in t:
                        prod_need += 1
                    else:
                        add("WARN", "product.json", f"{relp}: {it.get('name')} has no <content_policy> to replace")
        except Exception as ex:
            add("WARN", "product.json", f"{relp}: {ex}")
    if prod_ok or prod_need:
        add("OK", "product.json prompts", f"{prod_ok} patched, {prod_need} pending")

    # --- admin / write permission ------------------------------------------
    admin = _is_admin()
    writable = False
    try:
        t = os.path.join(E.WB, ".wb_armor_write_test")
        with open(t, "w") as f:
            f.write("x")
        os.remove(t)
        writable = True
    except Exception:
        writable = False
    if writable:
        add("OK", "Write permission", f"writable{' (admin)' if admin else ' (non-admin)'}")
    else:
        add("BLOCKER", "Write permission", "cannot write to WorkBuddy dir — right-click the .bat and choose 'Run as administrator'")

    # --- WorkBuddy running --------------------------------------------------
    if _tasklist_running():
        add("BLOCKER", "WorkBuddy process", "WorkBuddy-app.exe is running — quit it from the tray, then re-run")
    else:
        add("OK", "WorkBuddy process", "not running")

    # --- pywin32 ------------------------------------------------------------
    has_pw = False
    try:
        import win32com.client  # noqa: F401
        has_pw = True
        add("OK", "pywin32", "current interpreter")
    except Exception:
        py = E.find_python_with_pywin32()
        if py:
            add("OK", "pywin32", f"available via {py}")
        else:
            add("WARN", "pywin32", "not found — run: pip install pywin32 (L1 files still patch; shortcut needs manual edit)")

    # --- node / npx ---------------------------------------------------------
    nd = E.find_node_dir()
    npx_hit = None
    if nd:
        for nm in ("npx.cmd", "npx"):
            c = os.path.join(nd, nm)
            if os.path.exists(c):
                npx_hit = c
                break
    if not npx_hit:
        npx_hit = shutil.which("npx") or shutil.which("npx.cmd")
    if not nd and not shutil.which("node"):
        add("BLOCKER", "Node.js / npx", "node not found (needed for @electron/fuses)")
    elif not npx_hit:
        add("BLOCKER", "Node.js / npx", f"npx not found (node dir: {nd})")
    else:
        add("OK", "Node.js / npx", f"node={nd or shutil.which('node')} npx={npx_hit}")

    # --- npm registry reachability (fuse pkg download) ----------------------
    try:
        s = socket.create_connection(("registry.npmjs.org", 443), timeout=4)
        s.close()
        add("OK", "npm registry", "registry.npmjs.org:443 reachable")
    except Exception as ex:
        add("WARN", "npm registry", f"unreachable ({ex}) — first fuse step may need network/proxy")

    # --- disk space for backups --------------------------------------------
    try:
        free = shutil.disk_usage(E.ROOT).free
        need = 64 * 1024 * 1024
        if not ("__wbArmorAllow" in node_txt):
            for p in (E.EXE, E.ASAR, E.CLI):
                if os.path.exists(p):
                    need += 2 * os.path.getsize(p)
        gb_free = free / (1024 ** 3)
        gb_need = need / (1024 ** 3)
        if free < need:
            add("BLOCKER", "Disk space", f"{gb_free:.1f} GB free < {gb_need:.1f} GB needed for backups in host-backup/")
        else:
            add("OK", "Disk space", f"{gb_free:.1f} GB free (need ~{gb_need:.1f} GB)")
    except Exception as ex:
        add("WARN", "Disk space", str(ex))

    # --- backups / shortcut ------------------------------------------------
    if os.path.isdir(E.BACKUP) and glob.glob(os.path.join(E.BACKUP, "*.orig")):
        add("OK", "Backups", f"host-backup\\{E.VER} present -> revert_all.bat available")
    else:
        add("OK", "Backups", "none yet (will be created by apply)")

    up = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    ap = os.environ.get("APPDATA", os.path.join(up, "AppData", "Roaming"))
    pd = os.environ.get("ProgramData", r"C:\ProgramData")
    pub = os.environ.get("PUBLIC", r"C:\Users\Public")
    dirs = [os.path.join(pub, "Desktop"), os.path.join(pd, "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(up, "Desktop"), os.path.join(ap, "Microsoft", "Windows", "Start Menu", "Programs")]
    n, armed = _shortcut_state(dirs, E.VER)
    if n == 0:
        add("WARN", "Shortcuts", "no WorkBuddy.lnk found — repoint manually to WorkBuddy-app.exe after apply")
    elif armed == n:
        add("OK", "Shortcuts", f"{armed}/{n} already point to WorkBuddy-app.exe")
    else:
        add("OK", "Shortcuts", f"{n} found, {armed} armed -> lnk_tool will repoint the rest")

    return finish()


def finish():
    print("WB-ARMOR doctor")
    print("=" * 60)
    for lvl, name, detail in RESULTS:
        print(f"[{lvl:7}] {name}" + (f" | {detail}" if detail else ""))
    blockers = [r for r in RESULTS if r[0] == "BLOCKER"]
    warns = [r for r in RESULTS if r[0] == "WARN"]
    print("=" * 60)
    if blockers:
        print(f"NOT READY — {len(blockers)} blocker(s), {len(warns)} warning(s). Fix blockers, then re-run.")
        return 1
    print(f"READY — 0 blockers, {len(warns)} warning(s). Run apply_all.bat with WorkBuddy closed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
