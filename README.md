# Smart-ERC：基于嘉立创EDA CLI 的 AI 电气规则审查与修复 Agent

> AI Agent 赛道（Agent / Skill / Workflow） · 已验证的全球模型厂商：DeepSeek

在硬件开发中，新手工程师或小团队常因忽略「隐性」设计规则（去耦电容布局距离、电源走线载流能力、
晶振下方禁止走线等）导致首板失败。传统 EDA 的 DRC 只覆盖物理间距，无法理解电气意图。
Smart-ERC 用 **AI Agent + 嘉立创EDA专业版 CLI** 填补这段空白：

**自然语言规则 → 结构化规则 → 工程网表/布局解析 → 定位违规 → 生成修复指令 → 经 CLI 落地 → 复查 DRC 闭环。**

---

## 快速开始

环境：

- 嘉立创EDA专业版**桌面客户端** v4.1.70+（本项目验证于 `JLCEDA Pro 4.1.128.eafc08c8`），
  浏览器/在线版不支持会话与桥接；CLI 内置于客户端，国内版命令为 `lceda-pro`。
- Python 3.9+；**零第三方依赖**（规则解析、eprj3 读写、报告生成均为标准库）。
- 可选：设置 `DEEPSEEK_API_KEY` 启用 DeepSeek 规则解析；不设置时自动使用内置中文解析器，
  3 个验收案例结论完全一致。

```bash
# 0) 确认 CLI 可用
lceda-pro doctor

# 1) 生成 3 个带违规的测试工程（可跳过，仓库已含原始文件）
python scripts/gen_testcases.py

# 2) 一键跑完 3 个验收案例并产出全部证据
python scripts/run_all.py

# 3) 只看某一个案例
python -m smart_erc run \
  --project testcases/tc1_decoupling \
  --case tc1_decoupling \
  --rule "检查所有去耦电容是否在芯片电源引脚 5mm 范围内" \
  --out reports/tc1_decoupling

# 4) 无编辑器环境（CI）下离线复现
python scripts/run_all.py --no-cli

# 5) 只解析规则 / 只校验工程源码
python -m smart_erc parse-rule --rule "检查晶振下方禁止走线，禁布区 5mm"
python -m smart_erc validate --file testcases/tc3_crystal_keepout/pcb/TC3_CrystalKeepout.epcb2
```

`--cli <完整路径>` 可指定 CLI；也可用环境变量 `LCEDA_CLI`。

---

## 验收标准 → 实际结果

| 验收标准（报名时提交） | 本仓库实际结果 | 证据 |
|---|---|---|
| 案例1：C1 离 U1 电源脚 >10mm，应识别并报告「C1违规」，移动至 5mm 内，修复后 DRC 通过 | 识别 `C1` 距 `U1` 电源脚 8（VCC）**600mil = 15.24mm** > 5mm；生成「将 C1 移动至 U1 的 8 电源引脚附近」指令，移至 118.11mil = **3.00mm**；修复后电气违规 0、物理 DRC 0 | `reports/tc1_decoupling/` |
| 案例2：电源网络走线 6mil，应提示「电流载流不足」并加宽至 20mil | 报告「电源网络 +5V 走线宽度 6mil，电流载流能力不足」；`set_track_width` 加宽至 **20mil**；修复后电气违规 0、物理 DRC 0 | `reports/tc2_power_width/` |
| 案例3：晶振下方有信号线穿过，应识别并自动移除该走线或建议重新布线 | 识别 `Y1` 5mm 禁布区内的 `CLK` 走线；生成 `delete_track` 指令移除，并给出绕行建议；修复后电气违规 0、物理 DRC 由 1 类降为 0 类 | `reports/tc3_crystal_keepout/` |
| 复现性：仓库含 3 个测试工程原始文件、Agent 执行脚本、修复前后 DRC 报告截图、README 运行命令 | 见下方「复现性清单」 | `reports/SUMMARY.md` |

汇总：`reports/SUMMARY.md`（三案例 1→0 项电气违规，CLI DRC 全部通过）。

---

## 复现性清单

```
Smart-ERC/
├── README.md                       # 本文件：运行命令与复现步骤
├── agent/SKILL.md                  # Agent / Skill 定义（赛道要求）
├── smart_erc/                      # Agent 本体（零第三方依赖）
│   ├── cli.py                      # 命令行入口：一句话规则跑完整闭环
│   ├── eda_cli.py                  # 嘉立创EDA CLI 适配层（doctor/open/invoke/validate/close）
│   ├── eprj3.py                    # eprj3 记录流解析与改写（V3 最终一致性语义）
│   ├── model.py                    # 器件/焊盘/网表/走线/板框 → 电气设计模型
│   ├── rules.py                    # 自然语言 → 结构化规则（DeepSeek + 内置解析器）
│   ├── checker.py                  # 3 类电气规则审查
│   ├── fixer.py                    # 修复指令生成与执行
│   ├── report.py                   # 修复前后对比报告
│   └── visual.py                   # 布局证据图（SVG）
├── scripts/
│   ├── gen_testcases.py            # 生成 3 个测试工程
│   └── run_all.py                  # 一键复现 + 汇总
├── testcases/                      # ★ 3 个测试工程的原始文件（.eprj3 文件夹工程，纯文本）
│   ├── tc1_decoupling/
│   ├── tc2_power_width/
│   └── tc3_crystal_keepout/
├── reports/                        # ★ 修复前后 DRC 报告、证据图、修复后工程
│   ├── SUMMARY.md
│   ├── tc1_decoupling/  … before.svg / after.svg / report.md / *.json / fixed/
│   ├── tc2_power_width/ …
│   └── tc3_crystal_keepout/ …
└── docs/
    ├── 立项目标完成情况简述.md      # 提交表单用文本
    └── format-ref/                 # 从 lceda-pro doc format 导出的字段定义
```

每个案例目录含：`report.md`（修复前后对比报告）、`violations_before.json` /
`violations_after.json`（电气审查）、`drc_before.json` / `drc_after.json`（**CLI 物理 DRC 原始结果**）、
`fix_commands.json`（Agent 生成的修复指令）、`before.svg` / `after.svg`（**修复前后布局证据图，可直接截图**）、
`fixed/`（修复后工程副本）。

---

## Agent 工作流与 CLI 用法

| 步骤 | 实现 | 用到的官方 CLI / API |
|---|---|---|
| 1 规则解析 | DeepSeek `deepseek-chat` 或内置中文解析器 | — |
| 2 工程解析 | 解析 `.eprj3` 的 `.epcb2` 记录流 | `lceda-pro doc format`（字段定义来源） |
| 3 规则审查 | 距离 / 线宽 / 禁布区相交计算 | — |
| 4 修复指令 | 自然语言 + 结构化 JSON，可人工审阅 | — |
| 5 执行 | 追加更高 ticket 记录，不重写历史行 | `lceda-pro format validate --file <*.epcb2>` |
| 6 验证闭环 | 打开工程、激活画布、复查 | `lceda-pro open --path *.eprj3` → `lceda-pro invoke` → `eda.dmt_EditorControl.openDocument` → `eda.pcb_Drc.check(true,false,true)` |

关键实现细节（踩过的坑，供复现者参考）：

- `.eprj3` 是 `epro2` 的**解包**格式：纯文本 JSON 记录流，`git` 友好；`open --path` 要指向目录内的
  `*.eprj3` 索引文件，而不是工程文件夹。
- 每行是 `{"type","id","ticket"}||{内层数据}|`；删除记录内层置空字符串 `""`；
  同一 `(type,id)` 保留 ticket 最大者。`PAD_NET` 的外层 id 是键式 id（JSON 数组串），不是普通 hex。
- 工程树**异步加载**：`open` 返回 sessionId 后必须轮询 `getCurrentProjectInfo()` 直到 `data` 出现
  Board/PCB，再 `openDocument` + `waitForDocumentReady`，否则 DRC 报「主题消息在对应的画布内没有相关订阅」。
- 会话用完 `lceda-pro session close`，避免编辑器窗口堆积。

---

## 关于「物理 DRC 与电气规范」的分工

三个测试工程的**修复前物理 DRC 均无法通过检查发现上述电气违规**：
TC1/TC2 修复前 DRC 是 0 项；TC3 修复前 DRC 只有 1 类 `Connection Error`（测试工程为最小可复现工程，
走线端点未接封装焊盘的基线项），**并不是**晶振禁布区被物理 DRC 抓到。
这正好印证项目立论：物理 DRC 覆盖间距，电气意图要靠 Agent 理解。
修复后 Agent 复查两类检查，确认违规消除且未引入新的物理错误。

> 说明：TC3 修复后 `format validate` 会有 1 条 `DATA_NOT_OBJECT` warning，这是按 V3 规范
> 追加「删除标记」（内层载荷为字符串 `""`）导致的预期提示，`error` 始终为 0。

---

## 已知边界

- 需要**桌面客户端**且桥接在线（`doctor` 返回 `connected:true`）；在线模式下
  `mode switch` 不支持切换到离线，但 `open --path *.eprj3` 可正常打开文件夹工程。
- 测试工程是为验收构造的**最小可复现工程**（不含完整符号/封装库文件），足够表达网表与布局语义；
  接入真实工程时，焊盘几何可由 `eda.pcb_PrimitiveComponent.getState_Pad()` 等 API 补齐。
- 修复只做确定性最小改动；需要重新布线的场景输出绕行建议，不擅自大改布局。
- DeepSeek 为可插拔通道（已验证厂商），无 API key 时内置解析器保证 CI 与离线复现。

## 许可

MIT
