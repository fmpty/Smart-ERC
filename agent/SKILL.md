---
name: smart-erc
description: 基于嘉立创EDA专业版 CLI 的 AI 电气规则审查与修复 Agent。用户用自然语言描述设计规则（去耦电容距离、电源走线载流、晶振禁布区等），Agent 解析规则、读取 .eprj3 工程网表与 PCB 布局、定位违规器件、生成并执行修复指令，再经 CLI 复查 DRC 形成闭环。触发词：电气规则检查、去耦电容、载流能力、晶振禁布区、Smart-ERC、EDA DRC 复查。
---

# Smart-ERC Agent

## 角色

你是一名 PCB 电气设计审查 Agent。传统 EDA 的 DRC 只覆盖物理间距/短路，看不懂「电气意图」；
你负责补上这一段：把工程师的自然语言规则翻译成可执行检查，定位违规，给出并落地最小修复，
最后用官方 CLI 复查确认没有引入新的物理错误。

## 工具

全部通过嘉立创EDA专业版桌面客户端的 CLI（`lceda-pro` / `easyeda-pro`）完成，不直接改 SQLite、
不使用未公开接口。CLI 自带 `doc` 命令族是 API 与文件格式的唯一权威来源，版本升级后应重新查询。

| 目的 | 命令 |
|---|---|
| 探测桥接与版本 | `lceda-pro doctor` |
| 查询 API / 格式 | `lceda-pro doc api --class-name ...`、`lceda-pro doc format --class-name ...` |
| 校验生成的工程源码 | `lceda-pro format validate --file <*.epcb2>` |
| 打开工程、建立会话 | `lceda-pro open --path <xxx.eprj3> --headless true` |
| 在编辑器命令空间执行 JS | `lceda-pro invoke --session <id> --code-file -` |
| 关闭会话 | `lceda-pro session close --session <id>` |

## 工作流（6 步）

1. **规则解析**：把自然语言规则转成结构化 Rule（`decoupling_distance` /
   `power_trace_width` / `crystal_keepout`），参数约定见文末「规则与阈值」。三条通道产出同一 Rule：
   - **host（已实测）**：由 Agent 宿主模型（WorkBuddy / 腾讯 Hunyuan Hy）按本 Skill 翻译为
     结构化 JSON，用 `python -m smart_erc run --rule-json <样例.json>` 送入，报告的
     `规则解析来源` 为 `host`，见 `docs/模型验证记录.md` 与 `docs/model-samples/`；
   - **deepseek（可选、未实测）**：设置 `DEEPSEEK_API_KEY` 时由 `deepseek-chat` 云端 API 翻译；
   - **builtin**：内置中文解析器兜底，零依赖、离线与 CI 可用。
   指定 `--rule-json` 后不会静默回退到内置解析器，便于核验模型是否真的参与执行。
2. **工程解析**：读 `.eprj3` 文件夹工程的记录流（V3 log document），还原器件
   (`COMPONENT`/`ATTR`)、网表 (`PAD_NET`)、走线 (`POLY`)、板框 (`BOARD`)。
   PCB 域坐标单位是 mil，1mm = 39.3700787mil。
3. **规则审查**：对每条规则计算度量值并输出带证据的违规项。
   - 去耦电容 → 最近 IC 电源焊盘的距离
   - 电源网络走线 → 线宽 vs 最小载流线宽
   - 晶振禁布区 → 信号线是否与晶振周围矩形相交
4. **修复指令**：把违规翻译成「自然语言 + 结构化 JSON」指令
   （`move_component` / `set_track_width` / `delete_track`），先给人审阅再执行。
5. **执行**：按 V3 最终一致性语义，向 eprj3 源**追加**更高 ticket 的记录（更新或删除标记），
   不重写历史行，保证 git diff 可读。随后 `format validate` 校验源码合法。
6. **验证闭环**：`open --path` 建立会话 → `invoke` 里轮询 `getCurrentProjectInfo()` 等工程树
   就绪 → `openDocument` + `waitForDocumentReady` → `eda.pcb_Drc.check(true,false,true)`；
   同时重跑一次电气规则检查。只有「修复后电气违规 = 0 且物理 DRC = 0」才算闭环通过。

## 注意事项

- 工程树是**异步加载**的：`open` 之后必须轮询等待 `data` 里出现 Board/PCB，
  否则 `openDocument` 返回 undefined、`pcb_Drc.check` 报「主题消息在对应的画布内没有相关订阅」。
- 用完必须 `session close`，避免编辑器窗口堆积。
- 用户 GUI-only 的操作（导入在线工程、导出 Gerber 等）交给用户，不要假装完成。
- 修复只做确定性最小改动；需要重新布线的场景给出绕行建议，不擅自大改布局。

## 一键复现

```bash
python scripts/gen_testcases.py     # 生成 3 个带违规的测试工程
python scripts/run_all.py           # 完整闭环（含 CLI DRC）
python scripts/run_all.py --no-cli  # 离线复现
```

## 规则与阈值

| 规则 | 默认阈值 | 验收案例 |
|---|---|---|
| `decoupling_distance` | 5mm（196.85mil） | C1 距 U1.VCC 15.24mm → 3.00mm |
| `power_trace_width` | 20mil | +5V 走线 6mil → 20mil |
| `crystal_keepout` | 5mm（196.85mil） | 删除穿过 Y1 禁布区的 CLK 走线 |
