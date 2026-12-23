# 验收汇总

| 案例 | 验收标准 | 电气违规 前→后 | CLI DRC 前→后 | 修复指令 | 结论 |
|---|---|---|---|---|---|
| tc1_decoupling | 识别 C1 违规并移动至 5mm 内 | 1 → 0 | 0 → 0 | 1 | 通过 ✅ |
| tc2_power_width | 提示电流载流不足并加宽至 20mil | 1 → 0 | 0 → 0 | 1 | 通过 ✅ |
| tc3_crystal_keepout | 识别并移除禁布区内的 CLK 走线 | 1 → 0 | 1 → 0 | 1 | 通过 ✅ |

运行模式：`完整闭环（嘉立创EDA CLI DRC）`

每个案例的完整证据见对应目录：`report.md`、`violations_before.json`、`violations_after.json`、`drc_before.json`、`drc_after.json`、`fix_commands.json`、`before.svg` / `after.svg` 证据图、`fixed/` 修复后工程。
