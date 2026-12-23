# tc3_crystal_keepout — 修复前后对比报告

- 生成时间：2026-12-23 10:50:39
- 工程：`TC3_CrystalKeepout.eprj3`
- 客户端：JLCEDA Pro 4.1.128.eafc08c8 (JLCEDAPro959c9e52)

## 1. 输入规则（自然语言）

> 检查晶振下方禁止走线，禁布区 5mm

规则解析来源：`host`（host=Agent 宿主模型 / deepseek=可选云端 API / builtin=内置中文解析器）

```json
{
  "id": "crystal_keepout",
  "desc": "晶振下方 5mm 禁布区内禁止信号走线穿过",
  "params": {
    "keepout_mm": 5.0,
    "keepout_mil": 196.9
  },
  "source": "host",
  "raw": "检查晶振下方禁止走线，禁布区 5mm"
}
```

## 2. 修复前：AI 电气规则审查

| 目标 | 违规描述 | 实测 | 限值 | 单位 |
|---|---|---|---|---|
| Y1/CLK | 晶振 Y1 下方禁布区有信号线 CLK 穿过 | 196.90 | 196.90 | mil |

- **Y1/CLK**：移除穿过 Y1 禁布区的 CLK 走线，或改由禁布区外绕行（建议从 y=296.9 上方绕行）
  - 证据：`{"crystal": "Y1", "crystal_xy_mil": [0.0, 0.0], "keepout_rect_mil": [-196.9, -196.9, 196.9, 196.9], "keepout_mm": 5.001, "track_id": "b1000000000001", "net": "CLK", "track_points": [[-600.0, 0.0], [600.0, 0.0]]}`

### 修复前 CLI 物理 DRC

**CLI 物理 DRC 结果：1 类违规**

- [1] {"name": "Connection Error", "list": [{"name": "CLK", "list": [{"visible": true, "errorType": "Connection Error", "errorObjType": "Line", "ruleName": "Common", "obj1": {"typeName": "Line", "suffix": "(CLK): e0"}, "isFree": true, "net": "CLK", "explanation": {"str": "{obj1} is a free line", "param": {"obj1": "Object 1", "type": "ConnectError"}, "errData": {"globalIndex": "err0", "position": {"x": 0, "y": 0}, "name": "Common", "obj1": "b1000000000001", "obj1Type": "Line", "net": "CLK", "isFree": true, "layerIds": [1], "errorType": "No Connection", "obj1Suffix": "(CLK): e0"}}, "objs": ["b10000000

物理 DRC 只覆盖间距/短路等几何规则，不覆盖上述电气意图违规。

## 3. Agent 生成的修复指令

1. **移除穿过 Y1 禁布区的 CLK 走线**  
   - 结构化：`{"op": "delete_track", "target": "b1000000000001", "params": {"net": "CLK", "crystal": "Y1"}, "natural_language": "移除穿过 Y1 禁布区的 CLK 走线", "reason": "晶振 Y1 下方禁布区有信号线 CLK 穿过"}`

## 4. 经嘉立创EDA CLI 执行

执行链路：`lceda-pro format validate` 校验改写后的 eprj3 源 → `lceda-pro open --path *.eprj3` 建立会话 → `lceda-pro invoke` 激活画布 → `eda.pcb_Drc.check(true,false,true)` 复查。

```text
DELETE track b1000000000001 (CLK)
```

## 5. 修复后：复查

### 电气规则复查

_未发现电气规则违规_

### 修复后 CLI 物理 DRC

**CLI 物理 DRC 结果：通过（0 项违规）**

## 6. 结论

**验证闭环通过**：修复前 1 项电气违规 → 修复后 0 项；CLI 物理 DRC 通过，修复未引入新的物理设计规则错误。

## 7. 复现命令

```bash
python -m smart_erc run \
  --project testcases/tc3_crystal_keepout \
  --case tc3_crystal_keepout \
  --rule "检查晶振下方禁止走线，禁布区 5mm" \
  --rule-json docs/model-samples/tc3.json \
  --out reports/tc3_crystal_keepout
```
