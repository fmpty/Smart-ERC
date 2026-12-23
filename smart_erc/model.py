# -*- coding: utf-8 -*-
"""把 eprj3 记录流还原成「电气设计模型」：器件 / 焊盘 / 网络 / 走线 / 板框。

物理 DRC 只看间距，看不到电气意图；这里补的是「谁是谁的去耦电容」「哪条走线属于电源」
「晶振在哪」这类语义，供上层规则引擎使用。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field

from .eprj3 import Project, Record, Source

MIL_PER_MM = 39.3700787


def mm(mil: float) -> float:
    return mil / MIL_PER_MM


def to_mil(v: float, unit: str = "mil") -> float:
    return v * MIL_PER_MM if unit.lower() in ("mm", "毫米") else v


POWER_NETS = ("VCC", "VDD", "+5V", "+3V3", "+3.3V", "+1V8", "VIN", "VBUS", "5V", "3V3")
GROUND_NETS = ("GND", "AGND", "DGND", "PGND", "VSS")


def is_power_net(name: str) -> bool:
    u = name.upper().replace(" ", "")
    return u in POWER_NETS or u.startswith(("+", "VCC", "VDD", "VBUS"))


def is_ground_net(name: str) -> bool:
    return name.upper().replace(" ", "") in GROUND_NETS


@dataclass
class Pad:
    component_id: str
    pad_num: str
    pad_id: str
    net: str
    x: float
    y: float
    record: Record


@dataclass
class Component:
    id: str
    x: float
    y: float
    angle: float
    layer: int
    attrs: dict = field(default_factory=dict)
    pads: list[Pad] = field(default_factory=list)
    record: Record | None = None

    @property
    def designator(self) -> str:
        return self.attrs.get("Designator", "")

    @property
    def value(self) -> str:
        return self.attrs.get("Value", self.attrs.get("Device", ""))

    @property
    def is_ic(self) -> bool:
        return self.designator.upper().startswith("U")

    @property
    def is_cap(self) -> bool:
        return self.designator.upper().startswith("C")

    @property
    def is_crystal(self) -> bool:
        d = self.designator.upper()
        v = self.value.upper()
        return d.startswith(("Y", "X", "XTAL")) or any(
            k in v for k in ("MHZ", "KHZ", "CRYSTAL", "晶振", "XTAL")
        )

    @property
    def is_decoupling(self) -> bool:
        if not self.is_cap:
            return False
        v = self.value.upper().replace(" ", "")
        if any(k in v for k in ("100N", "0.1U", "10N", "1U", "DECOUP", "去耦", "BYPASS")):
            return True
        nets = {p.net.upper() for p in self.pads}
        return bool(nets & {n.upper() for n in POWER_NETS}) and bool(
            nets & {n.upper() for n in GROUND_NETS}
        )

    def power_pads(self) -> list[Pad]:
        return [p for p in self.pads if is_power_net(p.net)]


@dataclass
class Track:
    id: str
    net: str
    width: float                 # mil
    layer: int
    points: list[tuple[float, float]]
    record: Record

    def segments(self):
        return list(zip(self.points, self.points[1:]))

    def intersects_rect(self, x0, y0, x1, y1) -> bool:
        """线段与矩形（晶振禁布区）是否相交或落入其中。"""
        for (ax, ay), (bx, by) in self.segments():
            # 端点在框内
            if x0 <= ax <= x1 and y0 <= ay <= y1:
                return True
            if x0 <= bx <= x1 and y0 <= by <= y1:
                return True
            # Liang-Barsky 线段裁剪
            t0, t1 = 0.0, 1.0
            dx, dy = bx - ax, by - ay
            for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
                if p == 0:
                    if q < 0:
                        break
                    continue
                r = q / p
                if p < 0:
                    if r > t1:
                        break
                    t0 = max(t0, r)
                else:
                    if r < t0:
                        break
                    t1 = min(t1, r)
            else:
                if t0 <= t1:
                    return True
        return False

    def length(self) -> float:
        return sum(math.dist(a, b) for a, b in self.segments())


@dataclass
class DesignModel:
    project: Project
    source: Source
    components: list[Component] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)
    nets: set[str] = field(default_factory=set)
    board_path: list = field(default_factory=list)
    doc_uuid: str = ""

    def by_designator(self, des: str) -> Component | None:
        for c in self.components:
            if c.designator.upper() == des.upper():
                return c
        return None

    def tracks_of(self, net: str) -> list[Track]:
        return [t for t in self.tracks if t.net.upper() == net.upper()]

    def power_tracks(self) -> list[Track]:
        return [t for t in self.tracks if is_power_net(t.net)]


def _decode_path(path) -> list[tuple[float, float]]:
    """把 TPcbSinglePolygon 扁平数组还原成折线点列。"""
    if not isinstance(path, list) or len(path) < 2:
        return []
    if path[0] == "R":
        # ["R", x, y, w, h, rot, cornerRadius]
        _, x, y, w, h = path[:5]
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
    if path[0] == "CIRCLE":
        return []
    pts = []
    try:
        pts.append((float(path[0]), float(path[1])))
    except (TypeError, ValueError):
        return []
    i = 2
    while i < len(path):
        cmd = path[i]
        if cmd == "L":
            i += 1
            while i + 1 < len(path) and isinstance(path[i], (int, float)):
                pts.append((float(path[i]), float(path[i + 1])))
                i += 2
        elif cmd in ("ARC", "CARC"):
            # startX startY ARC angle endX endY
            i += 1
            if i + 2 < len(path):
                pts.append((float(path[i + 1]), float(path[i + 2])))
            i += 3
        elif cmd == "C":
            i += 1
            while i + 7 < len(path) and isinstance(path[i], (int, float)):
                i += 8
        else:
            i += 1
    return pts


def _pad_net_id(raw_id) -> tuple[str, str, str]:
    """PAD_NET 的外层 id 是键式 id：JSON 数组串 ["PAD_NET", 元件id, 焊盘号, 局部id]。"""
    if isinstance(raw_id, list):
        v = raw_id
    else:
        try:
            v = json.loads(raw_id)
        except (ValueError, TypeError):
            return "", str(raw_id), ""
    if isinstance(v, list) and len(v) >= 3:
        return str(v[1]), str(v[2]), str(v[3]) if len(v) > 3 else ""
    return "", str(raw_id), ""


def build_model(project: Project) -> DesignModel:
    src = project.single_pcb()
    live = src.live()
    m = DesignModel(project=project, source=src)

    for r in src.of_type("DOCHEAD"):
        if r.data.get("docType") == "PCB":
            m.doc_uuid = r.data.get("uuid", "")
            break

    board = next((r for r in live.values() if r.type == "BOARD" and not r.deleted), None)
    if board:
        p = board.data.get("path")
        if isinstance(p, list) and p:
            m.board_path = p[0] if isinstance(p[0], list) else p

    index: dict[str, Component] = {}
    for r in live.values():
        if r.type != "COMPONENT" or r.deleted:
            continue
        c = Component(
            id=str(r.id), x=float(r.data.get("x", 0)), y=float(r.data.get("y", 0)),
            angle=float(r.data.get("angle", 0)), layer=int(r.data.get("layerId", 1)),
            record=r,
        )
        raw_attrs = r.data.get("attrs", {})
        if isinstance(raw_attrs, str):
            try:
                raw_attrs = json.loads(raw_attrs)
            except ValueError:
                raw_attrs = {}
        for k, v in (raw_attrs or {}).items():
            if isinstance(v, str) and v.startswith("{") and v.endswith("}"):
                try:
                    v = json.loads(v).get("value", v)
                except ValueError:
                    pass
            c.attrs[k] = str(v)
        index[c.id] = c
        m.components.append(c)

    for r in live.values():
        if r.type != "ATTR" or r.deleted:
            continue
        parent = str(r.data.get("parentId", ""))
        if parent in index:
            index[parent].attrs[str(r.data.get("key", ""))] = str(r.data.get("value", ""))

    for r in live.values():
        if r.type != "PAD_NET" or r.deleted:
            continue
        cid, pnum, pid = _pad_net_id(r.id)
        d = r.data
        net = str(d.get("padNet", ""))
        m.nets.add(net)
        if cid not in index:
            continue
        amap = d.get("attrsMap") or {}
        c = index[cid]
        x = float(amap.get("padX", c.x)) if isinstance(amap, dict) else c.x
        y = float(amap.get("padY", c.y)) if isinstance(amap, dict) else c.y
        c.pads.append(Pad(cid, pnum, pid, net, x, y, r))

    for r in live.values():
        if r.type == "NET" and not r.deleted:
            if isinstance(r.id, str):
                m.nets.add(r.id)

    for r in live.values():
        if r.type != "POLY" or r.deleted:
            continue
        d = r.data
        pts = _decode_path(d.get("path"))
        m.tracks.append(Track(
            id=str(r.id), net=str(d.get("netName", "")),
            width=float(d.get("width", 0)), layer=int(d.get("layerId", 1)),
            points=pts, record=r,
        ))
    return m
