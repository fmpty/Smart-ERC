# 测试 CLI 验证记录（参赛流程第 1 步 / 报名前必做）

> 赛事页「参赛流程」第 1 步与 FAQ 08/09/11：CLI 内置于嘉立创EDA专业版**桌面客户端**，网页版不能替代；建议先运行 `lceda-pro doctor` 检查连接，再参照教程验证流程；无需 Bridge 插件，支持无头运行，CLI 默认半离线。

## 1. 连接探测（实测输出）

命令：

```bash
lceda-pro doctor
lceda-pro mode query
```

实测结果（2026-12-23，Windows，CLI 位于 `D:/Program Files/lceda-pro/lceda-pro`）：

```json
{"ok":true,"value":{"endpoint":"JLCEDAPro959c9e52","connected":true,
 "bridgeVersion":"4.1.128.eafc08c8","versionMatch":true,"resultChannel":true},
 "logs":[],"durationMs":113}
{"ok":true,"value":{"mode":"HALF_OFFLINE"},"logs":[],"durationMs":1}
```

结论：`connected=true`、`versionMatch=true`、`resultChannel=true`，模式 `HALF_OFFLINE`，**CLI 验证 OK**，满足报名前必做要求。

## 2. 端到端流程验证（真实命令链）

| 步骤 | 命令 | 实测结果 |
|---|---|---|
| 查询 API / 格式定义 | `lceda-pro doc api --class-name ...`、`lceda-pro doc format --class-name ...` | 取得 `PCB_Drc.check`、`DMT_EditorControl.openDocument` 签名与 `DOCHEAD`/`META`/`COMPONENT`/`POLY` 等格式定义，见 `docs/format-ref/` |
| 校验生成的工程源码 | `lceda-pro format validate --file <*.epcb2>` | 三个测试工程原始源码 `error=0`；修复后源码 `error=0`（tc3 有 1 条预期 warning） |
| 打开工程建立会话 | `lceda-pro open --path <xxx.eprj3> --headless true` | 返回 `sessionId`，无头会话正常建立 |
| 在编辑器命令空间执行 | `lceda-pro invoke --session <id> --code-file -` | 轮询 `eda.dmt_Project.getCurrentProjectInfo()` 等工程树就绪 → `openDocument(uuid)` → `waitForDocumentReady(uuid)` → `eda.pcb_Drc.check(true,false,true)` |
| 收尾 | `lceda-pro session close --session <id>` | 会话正常关闭，不残留 headless 窗口 |

Agent 侧对应实现：`smart_erc/eda_cli.py`（`doctor` / `validate` / `open` / `invoke` / `drc` / `close`），无 SQLite 直读、无未公开接口。

## 3. 三个案例的 DRC 实测数据

`python scripts/run_all.py`（完整闭环）与 `python -m smart_erc run --rule-json ...`（宿主模型通道）均在真实 CLI 上跑通，原始结果保存在：

- `reports/<case>/drc_before.json`、`drc_after.json`（内置解析器通道）
- `reports/host_model/<case>/drc_before.json`、`drc_after.json`（宿主模型通道，运行日志 `reports/host_model/run_log.txt`）

| 案例 | 物理 DRC 修复前 | 物理 DRC 修复后 | `mode` |
|---|---|---|---|
| tc1 去耦电容距离 | 0 类 | 0 类 | `cli` |
| tc2 电源走线宽度 | 0 类 | 0 类 | `cli` |
| tc3 晶振禁布区 | 1 类（Connection Error 基线项） | 0 类 | `cli` |

修复前物理 DRC 基本检不出电气意图违规，正是立项痛点；修复后三例物理 DRC 均为 0，未引入新的物理规则错误。

## 4. 过程中解决的两个关键问题（真实排障记录）

1. **工程树异步加载**：`open --path` 返回后文档树尚未就绪，直接 `openDocument` 返回 `undefined`，`pcb_Drc.check` 报「主题消息在对应的画布内没有相关订阅」。解决：`invoke` 内轮询 `getCurrentProjectInfo()` 直到 `data` 中出现 Board/PCB，再打开文档。
2. **`free line` 基线 DRC 错误**：悬空装饰走线端点会被物理 DRC 判为错误。解决：测试工程在走线端点补 `VIA` 记录或去掉装饰走线，让物理 DRC 基线干净，从而把「电气违规」和「物理错误」区分开。
3. 偶发 `REQUEST_TIMEOUT`：某次 `invoke` 耗尽 180s 预算，Agent 按设计回退离线复现；排查后重跑恢复完整 CLI 闭环。该次输出保留在 `reports/host_model/run_log.txt`，未删除。

## 5. 与赛事要求的对应

- FAQ 08：CLI 内置于桌面客户端、无需单独安装 ✅
- FAQ 09：`doctor` 已运行并按 `doc` 命令族验证 API/格式流程 ✅
- FAQ 11：无 Bridge 插件、无头运行（`--headless true`）、默认 `HALF_OFFLINE` ✅
- 赛事页「报名前必做」：已手动安装并打开最新版专业版客户端，并用 CLI 完成复杂工程的解析、改写与 DRC 闭环验证 ✅
