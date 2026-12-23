# Smart-ERC：基于嘉立创EDA CLI 的 AI 电气规则审查与修复 Agent

> `#嘉立创EDA AI生态热身赛` · AI Agent 赛道（Agent / Skill / Workflow）
> 已实测通过的模型厂商：腾讯 Hunyuan Hy（WorkBuddy Agent 宿主接入）

在硬件开发中，新手工程师或小团队常因忽略「隐性」设计规则（去耦电容布局距离、电源走线载流能力、
晶振下方禁止走线等）导致首板失败。传统 EDA 的 DRC 只覆盖物理间距，无法理解电气意图。
Smart-ERC 用 **AI Agent + 嘉立创EDA专业版 CLI** 填补这段空白：

**自然语言规则 → 结构化规则 → 工程网表/布局解析 → 定位违规 → 生成修复指令 → 经 CLI 落地 → 复查 DRC 闭环。**

---

## 安装步骤

```bash
# 1) 克隆仓库（无需 pip install，零第三方依赖）
git clone https://github.com/fmpty/Smart-ERC.git
cd Smart-ERC
```

2) 安装并打开[最新版嘉立创EDA专业版**桌面客户端**](https://lceda.cn/page/download)（v4.1.70+，本项目实测于 `JLCEDA Pro 4.1.128.eafc08c8`）。CLI 内置于客户端，无需单独安装；网页版不能替代。
3) 准备 Python 3.9+（`python --version` 确认）。无需虚拟环境、无需安装任何第三方包。
4) 确认客户端桥接在线：

```bash
lceda-pro doctor     # 期望：connected=true, versionMatch=true, resultChannel=true
```

若找不到 `lceda-pro`，用 `--cli "<可执行文件完整路径>"` 或设置环境变量 `LCEDA_CLI`；实测输出见 `docs/CLI验证记录.md`。无桌面客户端时可跳过第 4 步，直接用 `--no-cli` 离线复现。

---

## 快速开始

环境：

- 嘉立创EDA专业版**桌面客户端** v4.1.70+（本项目验证于 `JLCEDA Pro 4.1.128.eafc08c8`），
  浏览器/在线版不支持会话与桥接；CLI 内置于客户端，国内版命令为 `lceda-pro`。
- Python 3.9+；**零第三方依赖**（规则解析、eprj3 读写、报告生成均为标准库）。
- 模型通道（三选一，均产出同一 Rule，不影响 3 个验收案例结论）：
  - **host（已实测）**：Agent 宿主模型 WorkBuddy / 腾讯 Hunyuan Hy 按 `agent/SKILL.md` 翻译规则，
    用 `--rule-json` 送入；运行记录见 `docs/模型验证记录.md`。
  - **deepseek（可选，未实测）**：设置 `DEEPSEEK_API_KEY` 启用 `deepseek-chat` 云端 API 通道；
    本机未配置密钥，故**不列为通过验证的厂商**。
  - **builtin**：内置中文解析器，零依赖、离线与 CI 兜底。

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

# 6) Agent 宿主模型通道实测（规则 JSON 由宿主模型按 SKILL.md 输出）
python -m smart_erc run --project testcases/tc1_decoupling --case tc1_decoupling \
  --rule "检查所有去耦电容是否在芯片电源引脚 5mm 范围内" \
  --rule-json docs/model-samples/tc1.json --out reports/host_model/tc1_decoupling

# 7) 重新生成项目演示视频（可选，仅此脚本需要第三方包，见「项目演示视频」）
python scripts/make_video.py --out ../Smart-ERC_演示视频.mp4
```

`--cli <完整路径>` 可指定 CLI；也可用环境变量 `LCEDA_CLI`。

---

## 各案例预期结果（验收标准）→ 实际结果

第一列即报名立项时提交的**各案例预期结果**，第二列为实测结果，第三列为可核验证据：

| 预期结果（报名时提交的验收标准） | 本仓库实际结果 | 证据 |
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
├── README.md                       # 本文件：安装步骤、运行命令、各案例预期结果与复现步骤
├── agent/SKILL.md                  # Agent / Skill 定义（赛道要求）
├── smart_erc/                      # Agent 本体（零第三方依赖）
│   ├── cli.py                      # 命令行入口：一句话规则跑完整闭环
│   ├── eda_cli.py                  # 嘉立创EDA CLI 适配层（doctor/open/invoke/validate/close）
│   ├── eprj3.py                    # eprj3 记录流解析与改写（V3 最终一致性语义）
│   ├── model.py                    # 器件/焊盘/网表/走线/板框 → 电气设计模型
│   ├── rules.py                    # 自然语言 → 结构化规则（宿主模型 / DeepSeek 可选 / 内置解析器）
│   ├── checker.py                  # 3 类电气规则审查
│   ├── fixer.py                    # 修复指令生成与执行
│   ├── report.py                   # 修复前后对比报告
│   └── visual.py                   # 布局证据图（SVG）
├── scripts/
│   ├── gen_testcases.py            # 生成 3 个测试工程
│   ├── run_all.py                  # 一键复现 + 汇总
│   └── make_video.py               # 由真实运行记录渲染生成演示视频
├── testcases/                      # ★ 3 个测试工程的原始文件（.eprj3 文件夹工程，纯文本）
│   ├── tc1_decoupling/
│   ├── tc2_power_width/
│   └── tc3_crystal_keepout/
├── reports/                        # ★ 修复前后 DRC 报告、证据图、修复后工程
│   ├── SUMMARY.md
│   ├── 演示视频运行记录.txt         # 生成视频时真实捕获的 CLI 原始输出，可逐行核对视频画面
│   ├── tc1_decoupling/  … before.svg / after.svg / report.md / *.json / fixed/
│   ├── tc2_power_width/ …
│   ├── tc3_crystal_keepout/ …
│   └── host_model/                 # 宿主模型通道实测：3 案例报告 + run_log.txt 原始输出
└── docs/
    ├── 立项目标完成情况简述.md      # 提交表单用文本（≤2000 字）
    ├── 目标验收表.md               # ★ 目标验收表（开源交付要求）
    ├── CLI验证记录.md              # ★ 测试 CLI 验证记录（参赛流程第 1 步）
    ├── 模型验证记录.md             # ★ 模型厂商实测运行记录（模型名/版本/样例/预期/命令）
    ├── 演示视频脚本.md             # 视频分镜、口播稿与发布要求
    ├── model-samples/              # 宿主模型输出的结构化规则 JSON（3 个测试样例）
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
| 1 规则解析 | Agent 宿主模型（腾讯 Hunyuan Hy，`--rule-json`）/ 可选 DeepSeek `deepseek-chat` / 内置中文解析器 | — |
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
- DeepSeek 为**可选但未实测**的云端 API 通道，不宣称通过验证；已实测通过的是腾讯 Hunyuan Hy
  （WorkBuddy Agent 宿主接入），详见 `docs/模型验证记录.md`。无密钥时内置解析器保证 CI 与离线复现。
- 项目演示视频已由 `scripts/make_video.py` 基于真实运行记录生成；发布时话题/简介须完整保留
  `#嘉立创EDA AI生态热身赛`，见「项目演示视频」章节。

## 项目演示视频

成品 `Smart-ERC_演示视频.mp4`（4 分 38 秒，1600×900，中文旁白 + 同步字幕）**不入库**；
按赛事要求上传 B 站 / 小红书 / 抖音后，把链接填入表单「项目演示视频」。
**发布话题或简介须完整保留 `#嘉立创EDA AI生态热身赛`**（视频画面右上角也已固定展示）。

视频不使用任何 AI 生成画面，而是由 `scripts/make_video.py` 把仓库真实运行产物逐帧渲染成录屏式画面：
现场执行 `python scripts/run_all.py` 捕获终端标准输出（同时存档为 `reports/演示视频运行记录.txt`），
加上 `lceda-pro doctor`、`parse-rule` 的真实输出、`reports/` 下的 DRC 报告、修复指令与
`before.svg` / `after.svg` 证据图，配中文 TTS 旁白与滚动字幕。评委可对照运行记录逐行核对视频里的终端内容。

重新生成（**仅此脚本**需要第三方包，Agent 本体仍是零第三方依赖）：

```bash
pip install pillow imageio-ffmpeg edge-tts
python scripts/make_video.py --out ../Smart-ERC_演示视频.mp4
# 网络不可用：--no-tts 生成无声字幕版；已有运行记录：--skip-capture 跳过重跑 CLI 链路
```

分镜、口播文案与赛事要求覆盖点见 `docs/演示视频脚本.md`。

---

## 合规与验证材料

| 赛事要求 | 本仓库对应材料 |
|---|---|
| 测试 CLI（报名前必做） | `docs/CLI验证记录.md`（`doctor` 原始输出 + 端到端命令链） |
| 中文 README + 目标验收表 | 本文件、`docs/目标验收表.md` |
| 至少 3 个可运行测试案例 + 复现命令 | `testcases/`、`scripts/run_all.py`、本文件快速开始 |
| 至少验证一家模型厂商，附模型名/版本/样例/预期/命令 | `docs/模型验证记录.md`、`docs/model-samples/`、`reports/host_model/run_log.txt` |
| 统一参赛话题 | 本文件顶部 `#嘉立创EDA AI生态热身赛`（视频话题/简介同样须保留） |
| 项目演示视频（真实操作过程、条件变化/异常、完成情况与限制） | `scripts/make_video.py`、`reports/演示视频运行记录.txt`、`docs/演示视频脚本.md` |
| 立项目标完成情况简述 | `docs/立项目标完成情况简述.md` |

## 许可

MIT
