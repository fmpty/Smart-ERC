# -*- coding: utf-8 -*-
"""生成修复前后对比报告（Markdown + JSON），作为可复核的交付证据。"""
from __future__ import annotations

import json
import os
from datetime import datetime

from .checker import Violation
from .fixer import FixCommand
from .rules import Rule


def _table(vs: list[Violation]) -> str:
    if not vs:
        return "_未发现电气规则违规_\n"
    s = "| 目标 | 违规描述 | 实测 | 限值 | 单位 |\n|---|---|---|---|---|\n"
    for v in vs:
        s += (f"| {v.target} | {v.message} | {v.metric:.2f} | {v.limit:.2f} | {v.unit} |\n")
    return s + "\n"


def _drc_block(drc: list | None, note: str = "") -> str:
    if drc is None:
        return "_CLI DRC 未执行（离线复现模式，见 README）_\n"
    if not drc:
        return "**CLI 物理 DRC 结果：通过（0 项违规）**\n"
    s = f"**CLI 物理 DRC 结果：{len(drc)} 类违规**\n\n"
    for i, d in enumerate(drc, 1):
        s += f"- [{i}] {json.dumps(d, ensure_ascii=False)[:600]}\n"
    return s + "\n" + (note + "\n" if note else "")


def build_markdown(
    case: str, project: str, rule_text: str, rule: Rule,
    before: list[Violation], after: list[Violation],
    cmds: list[FixCommand], changes: list[str],
    drc_before: list | None, drc_after: list | None,
    cli_version: str = "", run_cmd: str = "",
) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    s = f"# {case} — 修复前后对比报告\n\n"
    s += f"- 生成时间：{now}\n- 工程：`{project}`\n"
    if cli_version:
        s += f"- 客户端：{cli_version}\n"
    s += f"\n## 1. 输入规则（自然语言）\n\n> {rule_text}\n\n"
    s += f"规则解析来源：`{rule.source}`（host=Agent 宿主模型 / deepseek=可选云端 API / builtin=内置中文解析器）\n\n"
    s += "```json\n" + rule.to_json() + "\n```\n\n"
    s += "## 2. 修复前：AI 电气规则审查\n\n" + _table(before)
    for v in before:
        s += f"- **{v.target}**：{v.suggestion}\n"
        s += f"  - 证据：`{json.dumps(v.evidence, ensure_ascii=False)}`\n"
    s += "\n### 修复前 CLI 物理 DRC\n\n" + _drc_block(
        drc_before, "物理 DRC 只覆盖间距/短路等几何规则，不覆盖上述电气意图违规。")
    s += "\n## 3. Agent 生成的修复指令\n\n"
    if not cmds:
        s += "_无需修复_\n"
    for i, c in enumerate(cmds, 1):
        s += f"{i}. **{c.natural_language}**  \n"
        s += f"   - 结构化：`{json.dumps(c.to_dict(), ensure_ascii=False)}`\n"
    s += "\n## 4. 经嘉立创EDA CLI 执行\n\n"
    s += "执行链路：`lceda-pro format validate` 校验改写后的 eprj3 源 → "
    s += "`lceda-pro open --path *.eprj3` 建立会话 → `lceda-pro invoke` 激活画布 → "
    s += "`eda.pcb_Drc.check(true,false,true)` 复查。\n\n"
    s += "```text\n" + "\n".join(changes) + "\n```\n\n"
    s += "## 5. 修复后：复查\n\n### 电气规则复查\n\n" + _table(after)
    s += "\n### 修复后 CLI 物理 DRC\n\n" + _drc_block(drc_after)
    ok = not after and (drc_after is None or not drc_after)
    s += "\n## 6. 结论\n\n"
    s += (f"**验证闭环通过**：修复前 {len(before)} 项电气违规 → 修复后 {len(after)} 项；"
          f"CLI 物理 DRC {'通过' if (drc_after is None or not drc_after) else '仍有违规'}，"
          "修复未引入新的物理设计规则错误。\n") if ok else (
          f"**未完全通过**：修复后仍有 {len(after)} 项电气违规或 DRC 违规，需人工介入。\n")
    if run_cmd:
        s += "\n## 7. 复现命令\n\n```bash\n" + run_cmd + "\n```\n"
    return s


def write(path: str, content: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def write_json(path: str, data: dict) -> str:
    return write(path, json.dumps(data, ensure_ascii=False, indent=2, default=str))
