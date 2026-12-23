# -*- coding: utf-8 -*-
"""电气规则审查：物理 DRC 看不出来的「电气意图」违规。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict

from .model import DesignModel, Component, Track, Pad, MIL_PER_MM, mm, is_power_net, is_ground_net
from .rules import Rule


@dataclass
class Violation:
    rule: str
    target: str
    message: str
    metric: float
    limit: float
    unit: str = "mil"
    evidence: dict = field(default_factory=dict)
    suggestion: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["metric"] = round(self.metric, 3)
        d["limit"] = round(self.limit, 3)
        return d

    def human(self) -> str:
        return (f"[{self.target}] {self.message} "
                f"（实测 {self.metric:.2f} {self.unit}，限值 {self.limit:.2f} {self.unit}）")


def _dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def check_decoupling(m: DesignModel, rule: Rule) -> list[Violation]:
    limit = float(rule.params.get("max_distance_mil", 5 * MIL_PER_MM))
    ics = [c for c in m.components if c.is_ic and c.power_pads()]
    caps = [c for c in m.components if c.is_decoupling]
    out = []
    for c in caps:
        best: tuple[float, Pad | None, Component | None] = (float("inf"), None, None)
        for ic in ics:
            for p in ic.power_pads():
                d = _dist((c.x, c.y), (p.x, p.y))
                if d < best[0]:
                    best = (d, p, ic)
        d, pad, ic = best
        if pad is None:
            continue
        if d > limit:
            ev = {
                "capacitor": c.designator,
                "capacitor_xy_mil": [c.x, c.y],
                "ic": ic.designator,
                "power_net": pad.net,
                "power_pad": pad.pad_num,
                "power_pad_xy_mil": [pad.x, pad.y],
                "distance_mil": round(d, 2),
                "distance_mm": round(mm(d), 3),
            }
            out.append(Violation(
                rule="decoupling_distance", target=c.designator,
                message=f"去耦电容 {c.designator} 距芯片 {ic.designator} 电源脚 {pad.pad_num}"
                        f"（{pad.net}）过远，超出 {mm(limit):.2f}mm 范围",
                metric=d, limit=limit, unit="mil", evidence=ev,
                suggestion=f"将 {c.designator} 移动至 {ic.designator} 的 {pad.pad_num} "
                           f"电源引脚附近（{mm(limit):.2f}mm 内）",
            ))
    return out


def check_power_width(m: DesignModel, rule: Rule) -> list[Violation]:
    limit = float(rule.params.get("min_width_mil", 20))
    out = []
    for t in m.power_tracks():
        if t.width < limit:
            ev = {
                "track_id": t.id, "net": t.net, "layer": t.layer,
                "width_mil": t.width, "length_mil": round(t.length(), 2),
                "points": t.points,
            }
            out.append(Violation(
                rule="power_trace_width", target=t.net,
                message=f"电源网络 {t.net} 走线宽度 {t.width:g}mil，电流载流能力不足",
                metric=t.width, limit=limit, unit="mil", evidence=ev,
                suggestion=f"将 {t.net} 走线加宽至 {limit:g}mil",
            ))
    return out


def check_crystal_keepout(m: DesignModel, rule: Rule) -> list[Violation]:
    half = float(rule.params.get("keepout_mil", 5 * MIL_PER_MM))
    crystals = [c for c in m.components if c.is_crystal]
    out = []
    for y in crystals:
        rect = (y.x - half, y.y - half, y.x + half, y.y + half)
        for t in m.tracks:
            if is_power_net(t.net) or is_ground_net(t.net):
                continue
            if t.intersects_rect(*rect):
                ev = {
                    "crystal": y.designator, "crystal_xy_mil": [y.x, y.y],
                    "keepout_rect_mil": list(rect),
                    "keepout_mm": round(mm(half), 3),
                    "track_id": t.id, "net": t.net, "track_points": t.points,
                }
                out.append(Violation(
                    rule="crystal_keepout", target=f"{y.designator}/{t.net}",
                    message=f"晶振 {y.designator} 下方禁布区有信号线 {t.net} 穿过",
                    metric=half, limit=half, unit="mil", evidence=ev,
                    suggestion=f"移除穿过 {y.designator} 禁布区的 {t.net} 走线，"
                               f"或改由禁布区外绕行（建议从 y={rect[3]+100:g} 上方绕行）",
                ))
    return out


CHECKS = {
    "decoupling_distance": check_decoupling,
    "power_trace_width": check_power_width,
    "crystal_keepout": check_crystal_keepout,
}


def check(m: DesignModel, rule: Rule) -> list[Violation]:
    fn = CHECKS.get(rule.id)
    if fn is None:
        raise ValueError("未知规则: " + rule.id)
    return fn(m, rule)
