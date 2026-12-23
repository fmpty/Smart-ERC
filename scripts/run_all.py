# -*- coding: utf-8 -*-
"""一键复现 3 个验收案例，并汇总成 reports/SUMMARY.md。

    python scripts/run_all.py                # 完整闭环（含嘉立创EDA CLI DRC）
    python scripts/run_all.py --no-cli       # 离线复现（不打开编辑器）
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from smart_erc.cli import main as agent_main  # noqa: E402

CASES = [
    {
        "case": "tc1_decoupling",
        "project": "testcases/tc1_decoupling",
        "rule": "检查所有去耦电容是否在芯片电源引脚 5mm 范围内",
        "expect": "识别 C1 违规并移动至 5mm 内",
    },
    {
        "case": "tc2_power_width",
        "project": "testcases/tc2_power_width",
        "rule": "检查电源网络走线宽度是否满足载流要求，最小 20mil",
        "expect": "提示电流载流不足并加宽至 20mil",
    },
    {
        "case": "tc3_crystal_keepout",
        "project": "testcases/tc3_crystal_keepout",
        "rule": "检查晶振下方禁止走线，禁布区 5mm",
        "expect": "识别并移除禁布区内的 CLK 走线",
    },
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-cli", action="store_true")
    a = ap.parse_args()
    results = []
    for c in CASES:
        print("\n" + "=" * 68)
        print(f"案例 {c['case']}：{c['rule']}")
        print("=" * 68)
        argv = ["run", "--project", os.path.join(ROOT, c["project"]),
                "--case", c["case"], "--rule", c["rule"],
                "--out", os.path.join(ROOT, "reports", c["case"])]
        if a.no_cli:
            argv.append("--no-cli")
        rc = agent_main(argv)
        out = os.path.join(ROOT, "reports", c["case"])
        before = json.load(open(os.path.join(out, "violations_before.json"), encoding="utf-8"))
        after = json.load(open(os.path.join(out, "violations_after.json"), encoding="utf-8"))
        db = json.load(open(os.path.join(out, "drc_before.json"), encoding="utf-8"))
        da = json.load(open(os.path.join(out, "drc_after.json"), encoding="utf-8"))
        cmds = json.load(open(os.path.join(out, "fix_commands.json"), encoding="utf-8"))
        results.append({
            "case": c["case"], "expect": c["expect"], "rc": rc,
            "电气违规(前)": len(before["violations"]),
            "电气违规(后)": len(after["violations"]),
            "DRC(前)": len(db["violations"] or []),
            "DRC(后)": len(da["violations"] or []),
            "修复指令": len(cmds),
            "模式": db["mode"],
        })

    s = "# 验收汇总\n\n"
    s += "| 案例 | 验收标准 | 电气违规 前→后 | CLI DRC 前→后 | 修复指令 | 结论 |\n"
    s += "|---|---|---|---|---|---|\n"
    for r in results:
        s += (f"| {r['case']} | {r['expect']} | {r['电气违规(前)']} → {r['电气违规(后)']} | "
              f"{r['DRC(前)']} → {r['DRC(后)']} | {r['修复指令']} | "
              f"{'通过 ✅' if r['rc']==0 else '未通过 ❌'} |\n")
    s += f"\n运行模式：`{'离线复现 (--no-cli)' if a.no_cli else '完整闭环（嘉立创EDA CLI DRC）'}`\n\n"
    s += "每个案例的完整证据见对应目录：`report.md`、`violations_before.json`、"
    s += "`violations_after.json`、`drc_before.json`、`drc_after.json`、"
    s += "`fix_commands.json`、`before.svg` / `after.svg` 证据图、`fixed/` 修复后工程。\n"
    p = os.path.join(ROOT, "reports", "SUMMARY.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)
    print("\n" + s)
    print("汇总报告：" + p)
    return 0 if all(r["rc"] == 0 for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
