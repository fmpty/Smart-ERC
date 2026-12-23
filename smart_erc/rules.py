# -*- coding: utf-8 -*-
"""自然语言规则 → 结构化规则。

三通道（对应赛事「通过云端 API、Agent 宿主或本地模型接入」）：
  1) host：Agent 宿主模型（WorkBuddy / Tencent Hunyuan Hy）按 agent/SKILL.md
     把规则翻译成结构化 JSON，由 `--rule-json` 送入；**已实测**，见 docs/模型验证记录.md；
  2) deepseek：可选云端 API 通道（设置 DEEPSEEK_API_KEY 即启用）；
     本仓库**未实测**，不宣称通过验证；
  3) builtin：内置中文解析器（零依赖、离线可用），负责兜底与 CI 复现。

三通道产出同一个 Rule 对象，因此「用哪条模型通道」不影响 3 个验收案例的结论。
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass, field, asdict

from .model import MIL_PER_MM

RULE_SPEC = {
    "decoupling_distance": {
        "desc": "去耦电容到芯片电源引脚的距离",
        "params": {"max_distance_mm": 5.0},
        "keywords": ("去耦", "旁路", "decoupl", "bypass", "电容", "cap"),
    },
    "power_trace_width": {
        "desc": "电源网络走线宽度的载流能力",
        "params": {"min_width_mil": 20.0},
        "keywords": ("载流", "电流", "走线宽度", "线宽", "加宽", "trace width", "current", "width"),
    },
    "crystal_keepout": {
        "desc": "晶振下方禁止走线（禁布区）",
        "params": {"keepout_mm": 5.0},
        "keywords": ("晶振", "禁布", "禁止走线", "下方", "crystal", "xtal", "keepout", "oscillator"),
    },
}


@dataclass
class Rule:
    id: str
    desc: str
    params: dict = field(default_factory=dict)
    source: str = "builtin"          # builtin | deepseek | host
    raw: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


def _to_mil(text: str, default_mil: float) -> float:
    """从文本里抽「数字 + 单位」，统一换算成 mil；无单位时按 mil 解释。"""
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(mm|毫米|mil|密尔)?", text, re.I):
        val = float(m.group(1))
        unit = (m.group(2) or "").lower()
        if unit in ("mm", "毫米"):
            return val * MIL_PER_MM
        return val                          # mil / 密尔 / 无单位
    return default_mil


def builtin_parse(text: str) -> Rule:
    t = text.lower()
    # 打分：关键词命中数
    scores = {rid: sum(1 for k in spec["keywords"] if k in t)
              for rid, spec in RULE_SPEC.items()}
    # 强特征加权
    if any(k in t for k in ("去耦", "decoupl", "bypass")):
        scores["decoupling_distance"] += 5
    if any(k in t for k in ("载流", "电流", "线宽", "走线宽度", "trace width")):
        scores["power_trace_width"] += 5
    if any(k in t for k in ("晶振", "crystal", "xtal", "禁布", "禁止走线")):
        scores["crystal_keepout"] += 5
    rid = max(scores, key=lambda k: scores[k])
    spec = RULE_SPEC[rid]
    params = dict(spec["params"])

    if rid == "decoupling_distance":
        mil = _to_mil(text, 5.0 * MIL_PER_MM)
        params["max_distance_mil"] = round(mil, 2)
        params["max_distance_mm"] = round(mil / MIL_PER_MM, 3)
    elif rid == "power_trace_width":
        params["min_width_mil"] = _to_mil(text, 20.0)
    elif rid == "crystal_keepout":
        mil = _to_mil(text, 5.0 * MIL_PER_MM)
        params["keepout_mm"] = round(mil / MIL_PER_MM, 3)
        params["keepout_mil"] = round(mil, 1)
    return Rule(rid, spec["desc"], params, "builtin", text)


DEEPSEEK_SYSTEM = """你是嘉立创EDA电气规则审查 Agent 的规则解析器。
把用户的自然语言规则翻译成且只翻译成如下 JSON（不要 markdown 代码块）：
{"id":"decoupling_distance|power_trace_width|crystal_keepout",
 "desc":"规则简述",
 "params":{...}}
参数约定：
- decoupling_distance: {"max_distance_mm": 数值, "max_distance_mil": 数值}，默认 5mm
- power_trace_width: {"min_width_mil": 数值}，默认 20mil
- crystal_keepout: {"keepout_mm": 数值, "keepout_mil": 数值}，默认 5mm
单位换算：1mm = 39.3700787mil。若用户未给数值则用默认值。"""


def deepseek_parse(text: str) -> Rule | None:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        return None
    payload = {
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        "messages": [
            {"role": "system", "content": DEEPSEEK_SYSTEM},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "stream": False,
    }
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"].strip()
        content = re.sub(r"^```(?:json)?|```$", "", content, flags=re.M).strip()
        d = json.loads(content)
        return rule_from_json(d, source="deepseek", raw=text)
    except Exception:
        return None


def rule_from_json(d: dict, source: str = "host", raw: str = "") -> Rule | None:
    """把模型（宿主 / 云端 API）输出的结构化 JSON 转成 Rule，并补齐单位。"""
    if not isinstance(d, dict):
        return None
    rid = d.get("id")
    if rid not in RULE_SPEC:
        return None
    spec = RULE_SPEC[rid]
    params = dict(spec["params"])
    params.update(d.get("params") or {})
    if rid == "decoupling_distance":
        params.setdefault("max_distance_mil",
                          float(params.get("max_distance_mm", 5)) * MIL_PER_MM)
    if rid == "crystal_keepout":
        params.setdefault("keepout_mil", float(params.get("keepout_mm", 5)) * MIL_PER_MM)
    return Rule(rid, d.get("desc") or spec["desc"], params, source, raw)


def host_parse(payload, raw: str = "") -> Rule | None:
    """Agent 宿主模型通道：payload 为模型输出的 JSON 对象（或 JSON 字符串）。"""
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            return None
    return rule_from_json(payload, source="host", raw=raw)


def parse_rule(text: str) -> Rule:
    """优先 DeepSeek（可选、未实测），失败或离线时回退内置解析器。

    宿主模型通道由 CLI 的 `--rule-json` 显式指定，不在这里隐式调用。
    """
    return deepseek_parse(text) or builtin_parse(text)
