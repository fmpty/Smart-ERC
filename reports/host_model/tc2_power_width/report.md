# tc2_power_width — 修复前后对比报告

- 生成时间：2026-12-23 10:49:56
- 工程：`TC2_PowerWidth.eprj3`
- 客户端：JLCEDA Pro 4.1.128.eafc08c8 (JLCEDAPro959c9e52)

## 1. 输入规则（自然语言）

> 检查电源网络走线宽度是否满足载流要求，最小 20mil

规则解析来源：`host`（host=Agent 宿主模型 / deepseek=可选云端 API / builtin=内置中文解析器）

```json
{
  "id": "power_trace_width",
  "desc": "电源网络走线宽度不得小于 20mil，以保证载流能力",
  "params": {
    "min_width_mil": 20.0
  },
  "source": "host",
  "raw": "检查电源网络走线宽度是否满足载流要求，最小 20mil"
}
```

## 2. 修复前：AI 电气规则审查

| 目标 | 违规描述 | 实测 | 限值 | 单位 |
|---|---|---|---|---|
| +5V | 电源网络 +5V 走线宽度 6mil，电流载流能力不足 | 6.00 | 20.00 | mil |

- **+5V**：将 +5V 走线加宽至 20mil
  - 证据：`{"track_id": "b1000000000001", "net": "+5V", "layer": 1, "width_mil": 6.0, "length_mil": 1412.31, "points": [[-700.0, -700.0], [-200.0, -700.0], [200.0, -600.0], [700.0, -600.0]]}`

### 修复前 CLI 物理 DRC

**CLI 物理 DRC 结果：通过（0 项违规）**

## 3. Agent 生成的修复指令

1. **将 +5V 走线由 6mil 加宽至 20mil**  
   - 结构化：`{"op": "set_track_width", "target": "+5V", "params": {"track_id": "b1000000000001", "width": 20.0}, "natural_language": "将 +5V 走线由 6mil 加宽至 20mil", "reason": "电源网络 +5V 走线宽度 6mil，电流载流能力不足"}`

## 4. 经嘉立创EDA CLI 执行

执行链路：`lceda-pro format validate` 校验改写后的 eprj3 源 → `lceda-pro open --path *.eprj3` 建立会话 → `lceda-pro invoke` 激活画布 → `eda.pcb_Drc.check(true,false,true)` 复查。

```text
WIDTH +5V 6 → 20.0 mil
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
  --project testcases/tc2_power_width \
  --case tc2_power_width \
  --rule "检查电源网络走线宽度是否满足载流要求，最小 20mil" \
  --rule-json docs/model-samples/tc2.json \
  --out reports/tc2_power_width
```
