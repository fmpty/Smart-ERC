# tc1_decoupling — 修复前后对比报告

- 生成时间：2026-12-23 10:51:35
- 工程：`TC1_Decoupling.eprj3`
- 客户端：JLCEDA Pro 4.1.128.eafc08c8 (JLCEDAPro959c9e52)

## 1. 输入规则（自然语言）

> 检查所有去耦电容是否在芯片电源引脚 5mm 范围内

规则解析来源：`host`（host=Agent 宿主模型 / deepseek=可选云端 API / builtin=内置中文解析器）

```json
{
  "id": "decoupling_distance",
  "desc": "去耦电容到芯片电源引脚的距离不得超过 5mm",
  "params": {
    "max_distance_mm": 5.0,
    "max_distance_mil": 196.85
  },
  "source": "host",
  "raw": "检查所有去耦电容是否在芯片电源引脚 5mm 范围内"
}
```

## 2. 修复前：AI 电气规则审查

| 目标 | 违规描述 | 实测 | 限值 | 单位 |
|---|---|---|---|---|
| C1 | 去耦电容 C1 距芯片 U1 电源脚 8（VCC）过远，超出 5.00mm 范围 | 600.00 | 196.85 | mil |

- **C1**：将 C1 移动至 U1 的 8 电源引脚附近（5.00mm 内）
  - 证据：`{"capacitor": "C1", "capacitor_xy_mil": [700.0, 0.0], "ic": "U1", "power_net": "VCC", "power_pad": "8", "power_pad_xy_mil": [100.0, 0.0], "distance_mil": 600.0, "distance_mm": 15.24}`

### 修复前 CLI 物理 DRC

**CLI 物理 DRC 结果：通过（0 项违规）**

## 3. Agent 生成的修复指令

1. **将 C1 移动至 U1 的 8 电源引脚附近（3.00mm）**  
   - 结构化：`{"op": "move_component", "target": "C1", "params": {"x": 218.11, "y": 0.0, "expected_distance_mil": 118.11}, "natural_language": "将 C1 移动至 U1 的 8 电源引脚附近（3.00mm）", "reason": "去耦电容 C1 距芯片 U1 电源脚 8（VCC）过远，超出 5.00mm 范围"}`

## 4. 经嘉立创EDA CLI 执行

执行链路：`lceda-pro format validate` 校验改写后的 eprj3 源 → `lceda-pro open --path *.eprj3` 建立会话 → `lceda-pro invoke` 激活画布 → `eda.pcb_Drc.check(true,false,true)` 复查。

```text
MOVE C1 → (218.11, 0.0) mil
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
  --project testcases/tc1_decoupling \
  --case tc1_decoupling \
  --rule "检查所有去耦电容是否在芯片电源引脚 5mm 范围内" \
  --rule-json docs/model-samples/tc1.json \
  --out reports/tc1_decoupling
```
