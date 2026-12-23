# -*- coding: utf-8 -*-
"""生成 3 个验收测试工程（.eprj3 文件夹工程，纯文本、git 友好）。

每个工程都刻意埋入一项「物理 DRC 查不出、电气规范不允许」的违规：
  TC1  C1 距 U1 的 VCC 引脚 600mil(15.24mm) > 5mm 要求
  TC2  +5V 电源走线宽度 6mil < 20mil 载流要求
  TC3  CLK 信号线从 Y1 晶振下方禁布区穿过

运行： python scripts/gen_testcases.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from smart_erc.eprj3 import Record, Source  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TC = os.path.join(ROOT, "testcases")
CLIENT = "b1a2c3d4e5f60718"


def rid(prefix: str, n: int) -> str:
    return "%s%012x" % (prefix, n)


def rec(t: str, id_, ticket: int, **data) -> Record:
    o = {"type": t, "ticket": ticket}
    if id_ is not None:
        o["id"] = id_
    return Record(o, data)


def dochead(uuid: str) -> Record:
    return rec("DOCHEAD", None, 1, docType="PCB", uuid=uuid, client=CLIENT,
               updateTime=1735689600000, version="4.1.128")


def canvas() -> Record:
    return rec("CANVAS", "CANVAS", 2, originX=0, originY=0, unit="mil",
               gridXSize=100, gridYSize=100, snapXSize=100, snapYSize=100,
               gridType="GRID", multiGridType="NONE", highlightValue=0.5,
               layerBrightness="NORMAL")


def meta(title: str, board_uuid: str) -> Record:
    return rec("META", "META", 3, board=board_uuid, parent="", title=title,
               source="", zIndex=None)


def board() -> Record:
    # 2000 x 2000 mil 矩形板框；path 是复杂多边形（外轮廓 + 内洞，只读首个）
    return rec("BOARD", "BOARD", 4, path=[["R", -1000, -1000, 2000, 2000, 0, 0]])


def component(cid: str, x: float, y: float, ticket: int, device: str, footprint: str):
    return rec("COMPONENT", cid, ticket, partitionId=None, groupId=0, layerId=1,
               locked=False, zIndex=-1, x=x, y=y, angle=0,
               attrs={"DeviceName": device, "Devices": device, "Footprints": footprint},
               footprintPrimitives=True)


def attr(cid: str, local: str, ticket: int, key: str, value: str) -> Record:
    return rec("ATTR", cid + local, ticket, locked=False, zIndex=None, layerId=1,
               parentId=cid, x=None, y=None, key=key, value=value,
               keyVisible=False, valueVisible=True, fontFamily="default",
               fontSize=None, strokeWidth=2, bold=0, italic=0,
               origin="LEFT_BOTTOM", angle=0, reverse=False, expansion=0, mirror=False)


def pad_net(cid: str, num: str, ticket: int, net: str, x: float, y: float) -> Record:
    key = json.dumps(["PAD_NET", cid, num, ""], ensure_ascii=False, separators=(",", ":"))
    return rec("PAD_NET", key, ticket, padNet=net, padLen=0,
               attrsMap={"padX": x, "padY": y})


def poly(pid: str, ticket: int, net: str, width: float, points) -> Record:
    path = [points[0][0], points[0][1], "L"]
    for x, y in points[1:]:
        path += [x, y]
    return rec("POLY", pid, ticket, groupId=0, layerId=1, locked=False,
               zIndex=-1, netName=net, width=width, path=path, polyType="NORMAL")


def via(vid: str, ticket: int, net: str, x: float, y: float) -> Record:
    """给走线端点一个真实连接点，避免物理 DRC 报「free line / No Connection」基线错误。"""
    return rec("VIA", vid, ticket, groupId=0, locked=False, netName=net,
               ruleName="", centerX=x, centerY=y, holeDiameter=12, viaDiameter=24,
               viaType="THROUGH", topSolderExpansion=None, bottomSolderExpansion=None)


def write_project(dirname: str, title: str, uuid: str, board_uuid: str, records: list[Record]):
    root = os.path.join(TC, dirname)
    os.makedirs(os.path.join(root, "pcb"), exist_ok=True)
    idx = os.path.join(root, title + ".eprj3")
    with open(idx, "w", encoding="utf-8") as f:
        json.dump({"title": title, "editorVersion": "4.1.128",
                   "introduction": "Smart-ERC 验收测试工程：" + dirname,
                   "description": "", "custom_tags": "[]"}, f, ensure_ascii=False, indent=2)
    src = os.path.join(root, "pcb", title + ".epcb2")
    base = [dochead(uuid), canvas(), meta(title, board_uuid), board()]
    Source(src, base + records).save()
    print(f"  {dirname}: {len(base + records)} 条记录 -> {src}")


def gen_tc1():
    """去耦电容距离违规：C1 距 U1.VCC 600mil = 15.24mm。"""
    u1, c1 = rid("a1", 1), rid("a2", 2)
    r = [
        component(u1, 0, 0, 10, "MCU_CH552G", "SOP-16"),
        attr(u1, "a1", 11, "Designator", "U1"),
        attr(u1, "a2", 12, "Device", "CH552G"),
        pad_net(u1, "8", 13, "VCC", 100, 0),      # 电源引脚
        pad_net(u1, "4", 14, "GND", -100, 0),
        component(c1, 700, 0, 20, "CAP_100nF", "R0805"),
        attr(c1, "a1", 21, "Designator", "C1"),
        attr(c1, "a2", 22, "Value", "100nF"),
        pad_net(c1, "1", 23, "VCC", 680, 0),
        pad_net(c1, "2", 24, "GND", 720, 0),
    ]
    write_project("tc1_decoupling", "TC1_Decoupling", "c1a1000000000001",
                  "c1b1000000000001", r)


def gen_tc2():
    """电源走线载流不足：+5V 走线仅 6mil。"""
    u1, c1 = rid("a1", 1), rid("a2", 2)
    r = [
        component(u1, 0, 0, 10, "MCU_CH552G", "SOP-16"),
        attr(u1, "a1", 11, "Designator", "U1"),
        attr(u1, "a2", 12, "Device", "CH552G"),
        pad_net(u1, "8", 13, "+5V", 100, 0),
        pad_net(u1, "4", 14, "GND", -100, 0),
        component(c1, 200, 200, 20, "CAP_100nF", "R0805"),
        attr(c1, "a1", 21, "Designator", "C1"),
        attr(c1, "a2", 22, "Value", "100nF"),
        pad_net(c1, "1", 23, "+5V", 180, 200),
        pad_net(c1, "2", 24, "GND", 220, 200),
        # 违规走线：6mil 电源走线，放在空旷区域避免物理 DRC 干扰
        poly(rid("b1", 1), 30, "+5V", 6, [(-700, -700), (-200, -700), (200, -600), (700, -600)]),
        via(rid("c2e", 1), 31, "+5V", -700, -700),
        via(rid("c2e", 2), 32, "+5V", 700, -600),
    ]
    write_project("tc2_power_width", "TC2_PowerWidth", "c2a1000000000001",
                  "c2b1000000000001", r)


def gen_tc3():
    """晶振禁布区违规：CLK 信号线从 Y1 下方穿过。"""
    y1, u1 = rid("a1", 1), rid("a2", 2)
    r = [
        component(y1, 0, 0, 10, "CRYSTAL_16MHz", "HC-49S"),
        attr(y1, "a1", 11, "Designator", "Y1"),
        attr(y1, "a2", 12, "Value", "16MHz"),
        pad_net(y1, "1", 13, "XIN", -60, 0),
        pad_net(y1, "2", 14, "XOUT", 60, 0),
        component(u1, 600, 600, 20, "MCU_CH552G", "SOP-16"),
        attr(u1, "a1", 21, "Designator", "U1"),
        attr(u1, "a2", 22, "Device", "CH552G"),
        pad_net(u1, "8", 23, "VCC", 700, 600),
        pad_net(u1, "4", 24, "GND", 500, 600),
        # 违规走线：横穿晶振禁布区（±5mm）
        poly(rid("b1", 1), 30, "CLK", 10, [(-600, 0), (600, 0)]),
    ]
    write_project("tc3_crystal_keepout", "TC3_CrystalKeepout", "c3a1000000000001",
                  "c3b1000000000001", r)


if __name__ == "__main__":
    print("生成测试工程：")
    gen_tc1(); gen_tc2(); gen_tc3()
    print("完成。")
