# -*- coding: utf-8 -*-
"""Smart-ERC 命令行入口：一句话规则 → 审查 → 修复 → 复查闭环。"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

from . import __version__
from .checker import check
from .eda_cli import EdaCli, EdaCliError, EdaSession
from .eprj3 import Project
from .fixer import apply, dump_commands, plan
from .model import build_model
from .report import build_markdown, write, write_json
from .rules import host_parse, parse_rule
from .visual import render_svg


def _copy_project(root: str, dest: str) -> str:
    """复制原始工程到报告目录作为「修复后工程」；同名文件覆盖，不做递归删除。"""
    os.makedirs(dest, exist_ok=True)
    shutil.copytree(root, dest, dirs_exist_ok=True)
    return dest


def _load_rule(args):
    """规则来源优先级：宿主模型 JSON > 云端 DeepSeek > 内置中文解析器。"""
    if getattr(args, "rule_json", None):
        payload = args.rule_json
        if os.path.isfile(payload):
            with open(payload, encoding="utf-8") as f:
                payload = f.read()
        rule = host_parse(payload, raw=args.rule)
        if rule is None:
            raise ValueError("--rule-json 不是合法的结构化规则 JSON：" + str(payload)[:200])
        return rule
    return parse_rule(args.rule)


def run(args) -> int:
    root = os.path.abspath(args.project)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    rule_text = args.rule
    rule = _load_rule(args)
    print(f"[1/6] 规则解析 [{rule.source}] -> {rule.id} {rule.params}")

    proj = Project(root)
    m = build_model(proj)
    print(f"[2/6] 工程解析：{len(m.components)} 器件 / {len(m.tracks)} 走线 / "
          f"{len(m.nets)} 网络 / PCB uuid={m.doc_uuid}")

    before = check(m, rule)
    print(f"[3/6] 电气规则审查：{len(before)} 项违规")
    for v in before:
        print("   -", v.human())
    write_json(os.path.join(out, "violations_before.json"),
               {"case": args.case, "rule": rule.to_json(), "violations": [v.to_dict() for v in before],
                "components": [{"designator": c.designator, "x": c.x, "y": c.y,
                                "pads": [{"num": p.pad_num, "net": p.net, "x": p.x, "y": p.y}
                                         for p in c.pads]} for c in m.components],
                "tracks": [{"id": t.id, "net": t.net, "width": t.width, "points": t.points}
                           for t in m.tracks]})
    render_svg(m, rule, before, os.path.join(out, "before.svg"), f"{args.case} 修复前")

    cmds = plan(m, before, rule)
    dump_commands(os.path.join(out, "fix_commands.json"), cmds)
    print(f"[4/6] 生成 {len(cmds)} 条修复指令")
    for c in cmds:
        print("   *", c.natural_language)

    fixed_root = _copy_project(root, os.path.join(out, "fixed", proj.name))
    fixed_proj = Project(fixed_root)
    fixed_src = fixed_proj.single_pcb()
    changes = apply(fixed_src, m, cmds)
    fixed_src.save()
    m2 = build_model(fixed_proj)
    after = check(m2, rule)
    render_svg(m2, rule, after, os.path.join(out, "after.svg"), f"{args.case} 修复后")
    write_json(os.path.join(out, "violations_after.json"),
               {"case": args.case, "violations": [v.to_dict() for v in after],
                "changes": changes})
    print(f"[5/6] 修复后复查：{len(after)} 项电气违规")

    drc_before = drc_after = None
    cli_version = ""
    cli_err = ""
    if not args.no_cli:
        try:
            cli = EdaCli(args.cli)
            d = cli.doctor()
            cli_version = f"JLCEDA Pro {d.get('bridgeVersion','')} ({d.get('endpoint','')})"
            # 校验我们生成的源码合法性
            for label, src in (("原始", proj.single_pcb()), ("修复后", fixed_src)):
                v = cli.validate(src.path)
                if not v.get("ok"):
                    raise EdaCliError(f"{label}工程源码 format validate 未通过")
                print(f"       format validate ({label})：error={v['summary']['error']}, "
                      f"warning={v['summary']['warning']}")
            with EdaSession(cli, proj.index_file) as s:
                drc_before = cli.drc(s.session, m.doc_uuid)
            with EdaSession(cli, fixed_proj.index_file) as s:
                drc_after = cli.drc(s.session, m2.doc_uuid)
            print(f"[6/6] CLI 物理 DRC：修复前 {len(drc_before)} 类 / 修复后 {len(drc_after)} 类")
        except (EdaCliError, OSError) as e:
            cli_err = str(e)
            print("[6/6] CLI 不可用，进入离线复现模式：" + cli_err, file=sys.stderr)
    else:
        print("[6/6] --no-cli：跳过 CLI DRC（离线复现模式）")

    write_json(os.path.join(out, "drc_before.json"),
               {"mode": "cli" if drc_before is not None else "offline",
                "violations": drc_before, "error": cli_err})
    write_json(os.path.join(out, "drc_after.json"),
               {"mode": "cli" if drc_after is not None else "offline",
                "violations": drc_after, "error": cli_err})

    run_cmd = (f"python -m smart_erc run \\\n"
               f"  --project testcases/{args.case} \\\n"
               f"  --case {args.case} \\\n"
               f"  --rule \"{rule_text}\" \\\n"
               + (f"  --rule-json {args.rule_json} \\\n"
                  if getattr(args, "rule_json", None) else "")
               + f"  --out reports/{args.case}")
    md = build_markdown(args.case, proj.rel(proj.index_file), rule_text, rule,
                        before, after, cmds, changes, drc_before, drc_after,
                        cli_version, run_cmd)
    write(os.path.join(out, "report.md"), md)

    ok = (not after) and (drc_after is None or len(drc_after) == 0)
    print("\n结论：" + ("验证闭环通过 ✅" if ok else "未通过 ❌"))
    print("报告：" + os.path.join(out, "report.md"))
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="smart-erc",
        description="Smart-ERC：基于嘉立创EDA CLI 的 AI 电气规则审查与修复 Agent")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="执行一次完整的审查→修复→复查闭环")
    r.add_argument("--project", required=True, help=".eprj3 工程根目录")
    r.add_argument("--rule", required=True, help="自然语言检查规则")
    r.add_argument("--rule-json", default=None,
                   help="Agent 宿主模型翻译出的结构化规则 JSON 字符串或 .json 文件路径；"
                        "指定后规则解析走宿主模型通道（source=host）")
    r.add_argument("--case", default="case", help="案例名（用于报告目录与标题）")
    r.add_argument("--out", default="reports/case", help="报告输出目录")
    r.add_argument("--cli", default=None, help="lceda-pro 可执行文件完整路径")
    r.add_argument("--no-cli", action="store_true", help="离线模式：不调用编辑器 DRC")
    r.set_defaults(func=run)

    d = sub.add_parser("validate", help="用 CLI 校验一个 eprj3 源码文件")
    d.add_argument("--file", required=True)
    d.set_defaults(func=lambda a: _validate_cmd(a))

    q = sub.add_parser("parse-rule", help="只解析自然语言规则并打印结构化 JSON")
    q.add_argument("--rule", required=True)
    q.set_defaults(func=lambda a: (print(parse_rule(a.rule).to_json()), 0)[1])

    a = p.parse_args(argv)
    return a.func(a)


def _validate_cmd(args) -> int:
    try:
        v = EdaCli().validate(args.file)
        print(json.dumps(v, ensure_ascii=False, indent=2))
        return 0 if v.get("ok") else 1
    except EdaCliError as e:
        print(e, file=sys.stderr)
        return 1
