#!/usr/bin/env python3
"""Read-only L1 status probe (portable)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from asar_lib import Asar  # noqa: E402
from wb_env import ASAR, CLI, VER  # noqa: E402


def main():
    a = Asar(ASAR)
    pkg = json.loads(a.read("package.json"))
    node = a.read("main/node.js").decode("utf-8", "replace")
    cli = open(CLI, "rb").read().decode("utf-8", "replace")
    print("version       :", pkg.get("version"), "(dir", VER + ")")
    print("L1 gate patch :", "ACTIVE" if "__wbArmorAllow" in node else "absent")
    print("L1 inject     :", "ACTIVE" if "WB_N2=" in cli else "absent")
    print("asar entries  :", len(a.walk()))
    print("registry bytes:", os.path.getsize(ASAR), os.path.getsize(CLI))


if __name__ == "__main__":
    main()
