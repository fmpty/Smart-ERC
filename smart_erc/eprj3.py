# -*- coding: utf-8 -*-
"""eprj3 记录流（V3 log document）解析与改写。

格式规范（嘉立创EDA专业版 / EasyEDA Pro V3）：
    每行 = {"type","id","ticket"}||{内层原子数据}|
    DOCHEAD 是每份文档的第一行；删除记录的内层数据置为空字符串 ""。
    同一 (type, id) 保留 ticket 更大的记录（最终一致性）。

本模块只依赖 Python 标准库，保证在无 GUI、无 node、无网络环境下也能复现。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass
class Record:
    outer: dict
    inner: Any                       # dict 或 ""（删除标记）
    line: int = 0
    extra: str = ""                  # 保留原始尾部（如多余空白）

    @property
    def type(self) -> str:
        return self.outer.get("type", "")

    @property
    def id(self):
        return self.outer.get("id")

    @property
    def ticket(self) -> int:
        return int(self.outer.get("ticket", 0))

    @property
    def data(self) -> dict:
        return self.inner if isinstance(self.inner, dict) else {}

    @property
    def deleted(self) -> bool:
        return not isinstance(self.inner, dict)

    def clone_with(self, **patch) -> "Record":
        d = dict(self.data)
        d.update(patch)
        return Record(dict(self.outer), d, self.line, self.extra)

    def serialize(self) -> str:
        o = json.dumps(self.outer, ensure_ascii=False, separators=(",", ":"))
        i = json.dumps(self.inner, ensure_ascii=False, separators=(",", ":"))
        return o + "||" + i + "|"


def parse_line(line: str, lineno: int = 0) -> Record | None:
    """解析一行记录；非法行返回 None（保留在 raw_lines 中）。"""
    s = line.rstrip("\r\n")
    if "||" not in s:
        return None
    body = s
    tail = ""
    if body.endswith("|"):
        body = body[:-1]
    else:
        tail = ""
    a, b = body.split("||", 1)
    try:
        outer = json.loads(a)
        inner = json.loads(b)
    except (ValueError, TypeError):
        return None
    if not isinstance(outer, dict):
        return None
    return Record(outer, inner, lineno, tail)


class Source:
    """一份 .esch2 / .epcb2 / .epan2 源文件。"""

    def __init__(self, path: str, records: list[Record] | None = None):
        self.path = path
        self.records: list[Record] = records or []

    @classmethod
    def load(cls, path: str) -> "Source":
        recs = []
        with open(path, "r", encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                r = parse_line(line, n)
                if r is not None:
                    recs.append(r)
        return cls(path, recs)

    def save(self, path: str | None = None) -> str:
        p = path or self.path
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            for r in self.records:
                f.write(r.serialize() + "\n")
        return p

    # ---- 查询 ----
    def docs(self) -> list[dict]:
        """按 DOCHEAD 切分文档段。"""
        out, cur = [], None
        for r in self.records:
            if r.type == "DOCHEAD":
                cur = {"head": r.data, "records": [r], "startLine": r.line}
                out.append(cur)
            elif cur is not None:
                cur["records"].append(r)
        return out

    def of_type(self, *types: str) -> list[Record]:
        return [r for r in self.records if r.type in types and not r.deleted]

    def live(self) -> dict:
        """最终一致性视图：同一 (type,id) 取 ticket 最大者。"""
        best: dict[tuple, Record] = {}
        for r in self.records:
            if r.type == "DOCHEAD":
                continue
            k = (r.type, json.dumps(r.id, ensure_ascii=False, sort_keys=True))
            if k not in best or r.ticket >= best[k].ticket:
                best[k] = r
        return best

    def live_of_type(self, *types: str) -> list[Record]:
        return [r for r in self.live().values()
                if r.type in types and not r.deleted]

    def max_ticket(self) -> int:
        return max((r.ticket for r in self.records), default=0)

    # ---- 改写（追加记录，符合最终一致性语义）----
    def append_update(self, target: Record, **patch) -> Record:
        d = dict(target.data)
        d.update(patch)
        o = {"type": target.type, "ticket": self.max_ticket() + 1}
        if target.id is not None:
            o["id"] = target.id
        r = Record(o, d)
        self.records.append(r)
        return r

    def append_delete(self, target: Record) -> Record:
        o = {"type": target.type, "ticket": self.max_ticket() + 1}
        if target.id is not None:
            o["id"] = target.id
        r = Record(o, "")
        self.records.append(r)
        return r

    def append_new(self, type_: str, id_: Any, data: dict) -> Record:
        o = {"type": type_, "ticket": self.max_ticket() + 1}
        if id_ is not None:
            o["id"] = id_
        r = Record(o, data)
        self.records.append(r)
        return r


class Project:
    """一个 .eprj3 文件夹工程。"""

    SCH_EXT = (".esch2",)
    PCB_EXT = (".epcb2",)

    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.index_file = ""
        for name in os.listdir(self.root):
            if name.endswith(".eprj3") and os.path.isfile(os.path.join(self.root, name)):
                self.index_file = os.path.join(self.root, name)
                break
        if not self.index_file:
            raise FileNotFoundError("未找到 .eprj3 工程索引文件: " + self.root)

    @property
    def name(self) -> str:
        return os.path.splitext(os.path.basename(self.index_file))[0]

    def sources(self) -> list[Source]:
        out = []
        for base, _dirs, files in os.walk(self.root):
            for fn in sorted(files):
                if fn.endswith(self.SCH_EXT + self.PCB_EXT + (".epan2",)):
                    out.append(Source.load(os.path.join(base, fn)))
        return out

    def pcb_sources(self) -> list[Source]:
        return [s for s in self.sources() if s.path.endswith(self.PCB_EXT)]

    def sch_sources(self) -> list[Source]:
        return [s for s in self.sources() if s.path.endswith(self.SCH_EXT)]

    def single_pcb(self) -> Source:
        srcs = self.pcb_sources()
        if len(srcs) != 1:
            raise ValueError(f"期望恰好 1 个 .epcb2，实际 {len(srcs)} 个")
        return srcs[0]

    def rel(self, path: str) -> str:
        return os.path.relpath(path, self.root).replace("\\", "/")
