# -*- coding: utf-8 -*-
"""把违规转成可审查、可复现的「修复指令」，并经 eprj3 源落盘执行。

指令是 Agent 的一等输出（自然语言 + 结构化 JSON），执行器只做确定性的最小改动：
按 V3 最终一致性语义追加更高 ticket 的记录，绝不重写历史行，方便 git diff 审阅。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, asdict

from .eprj3 import Source
from .model import DesignModel, MIL_PER_MM, mm
from .checker import Violation


@dataclass
class FixCommand:
    op: str
    target: str
    params: dict = field(default_factory=dict)
    natural_language: str = ""
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _free_spot(m: DesignModel, pad_xy, radius: float, exclude: str) -> tuple[float, float]:
    """在电源脚周围找一个不与已有器件重叠的落点。"""
    others = [(c.x, c.y) for c in m.components if c.designator != exclude]
    for k in range(16):
        ang = math.pi * 2 * k / 16
        x = pad_xy[0] + radius * math.cos(ang)
        y = pad_xy[1] + radius * math.sin(ang)
        if all(math.hypot(x - ox, y - oy) > 120 for ox, oy in others):
            return round(x, 2), round(y, 2)
    return round(pad_xy[0] + radius, 2), round(pad_xy[1], 2)


def plan(m: DesignModel, violations: list[Violation], rule) -> list[FixCommand]:
    cmds: list[FixCommand] = []
    for v in violations:
        if v.rule == "decoupling_distance":
            ev = v.evidence
            pad = (ev["power_pad_xy_mil"][0], ev["power_pad_xy_mil"][1])
            radius = v.limit * 0.6
            x, y = _free_spot(m, pad, radius, ev["capacitor"])
            d = math.hypot(x - pad[0], y - pad[1])
            cmds.append(FixCommand(
                op="move_component", target=ev["capacitor"],
                params={"x": x, "y": y, "expected_distance_mil": round(d, 2)},
                natural_language=f"将 {ev['capacitor']} 移动至 {ev['ic']} 的 "
                                 f"{ev['power_pad']} 电源引脚附近（{mm(d):.2f}mm）",
                reason=v.message,
            ))
        elif v.rule == "power_trace_width":
            ev = v.evidence
            cmds.append(FixCommand(
                op="set_track_width", target=ev["net"],
                params={"track_id": ev["track_id"], "width": v.limit},
                natural_language=f"将 {ev['net']} 走线由 {ev['width_mil']:g}mil "
                                 f"加宽至 {v.limit:g}mil",
                reason=v.message,
            ))
        elif v.rule == "crystal_keepout":
            ev = v.evidence
            cmds.append(FixCommand(
                op="delete_track", target=ev["track_id"],
                params={"net": ev["net"], "crystal": ev["crystal"]},
                natural_language=f"移除穿过 {ev['crystal']} 禁布区的 {ev['net']} 走线",
                reason=v.message,
            ))
    return cmds


def apply(src: Source, m: DesignModel, cmds: list[FixCommand]) -> list[str]:
    """把指令写成 eprj3 记录；返回人读的变更清单。"""
    log: list[str] = []
    by_id = {str(r.id): r for r in src.live().values()}
    for c in cmds:
        if c.op == "move_component":
            comp = m.by_designator(c.target)
            if comp is None or comp.record is None:
                log.append(f"跳过：找不到器件 {c.target}")
                continue
            dx = c.params["x"] - comp.x
            dy = c.params["y"] - comp.y
            src.append_update(comp.record, x=c.params["x"], y=c.params["y"])
            # 该器件焊盘坐标（若以绝对坐标记录）同步平移
            for p in comp.pads:
                d = p.record.data.get("attrsMap") or {}
                if isinstance(d, dict) and "padX" in d:
                    src.append_update(p.record, attrsMap={
                        **d, "padX": float(d["padX"]) + dx, "padY": float(d["padY"]) + dy})
            log.append(f"MOVE {c.target} → ({c.params['x']}, {c.params['y']}) mil")
        elif c.op == "set_track_width":
            r = by_id.get(c.params["track_id"])
            if r is None:
                log.append(f"跳过：找不到走线 {c.params['track_id']}")
                continue
            src.append_update(r, width=c.params["width"])
            log.append(f"WIDTH {c.target} {r.data.get('width')} → {c.params['width']} mil")
        elif c.op == "delete_track":
            r = by_id.get(c.target)
            if r is None:
                log.append(f"跳过：找不到走线 {c.target}")
                continue
            src.append_delete(r)
            log.append(f"DELETE track {c.target} ({c.params.get('net','')})")
    return log


def dump_commands(path: str, cmds: list[FixCommand]) -> str:
    import os
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([c.to_dict() for c in cmds], f, ensure_ascii=False, indent=2)
    return path
