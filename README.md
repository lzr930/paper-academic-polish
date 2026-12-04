# arm-polish — 写作02｜学术语言润色（product-arena-02-7051d92d）

围绕题目四个核心问题「改得对 / 说得像 / 没改坏 / 讲得清」的可调用 Skill：
**最小编辑 + 逐句留痕 + 语义守恒**。只改有缺陷的地方；每一处改动都有
原文、改文、类型、理由；数字、单位、引用、图表指向、限定强度一律不许
在润色中悄悄变化。

## 快速开始

```bash
# 完整管线（对已有 work 目录：intake → edits → audit → assemble → selfcheck）
python scripts/intake.py --case /input/case.json --task /input/task.md --work .t/work
python scripts/seed_edits.py --work .t/work          # 全覆盖骨架
python scripts/audit.py --work .t/work               # 语义守恒审计
python scripts/assemble.py --work .t/work --output .t/out
python scripts/selfcheck.py --work .t/work --output .t/out

# 结果契约与产物见 .t/out/result.json、polished_text.md、change-log.md、
# terminology.md、audit.json
```

## 自查

```bash
python tests/run_tests.py      # 53 项检查：3 个合成案例全流程 + 种子缺陷检出 + 确定性 + 诚实失败
python src/reproduce.py        # 包级体检 + 回归全跑 + 两轮逐字节一致
```

## 包结构

| 路径 | 内容 |
|---|---|
| `SKILL.md` | 用途、调用方式、强制流程、输出契约、异常处理、适用边界 |
| `scripts/polishlib.py` | 切句、span 保护、edits 读写、审计原语（纯标准库） |
| `scripts/intake.py` | 第 0 步：读案例、切句、术语候选、契约提取 |
| `scripts/seed_edits.py` | 全覆盖 no-change 骨架（保证逐句留痕） |
| `scripts/merge_edits.py` | 合并分段产出的 edits 片段 |
| `scripts/audit.py` | 语义守恒审计：数字/单位/引用/图表指向/限定强度/因果方向/否定/量词/时态/术语漂移 |
| `scripts/review.py` | 编辑纪律复审（模糊理由、过度改写、漏改风格缺陷） |
| `scripts/assemble.py` | 组装 result.json + 可编辑交付物 |
| `scripts/selfcheck.py` | 交付前一致性闸门 |
| `assets/glossary-seed.json` | 44 个双语术语种子 + 17 条短语替换 |
| `assets/style-rules.json` | 18 条机器可读风格 lint 规则 |
| `tests/run_tests.py` | 53 项回归（3 案例 × 全流程 + 对抗 + 确定性 + 空输入诚实失败） |
| `tests/comparison.md` | 技能 vs 模拟基线对照（对应题目命名的失败模式） |
| `references/` | 9 份规则文档（工作流、输出契约、最小编辑政策、限定强度、语域指南、术语治理、直译腔目录、质量量表、案例接管） |
| `examples/demo-case/` | 完整输入输出示例（示意输出，非正式案例结果） |
| `environment/resources.yaml` | 运行时契约（纯标准库 Python、无第三方依赖） |
| `src/reproduce.py` / `src/write_trace.py` | 包级体检 / ARM trace 生成（trace 走 CLI --trace，包外） |
| `results/run.txt` | reproduce 实跑输出 |

## 设计要点

- **没改坏**：确定性审计逐句比对数字、单位、引用编号、图表指向、限定词强度、
  因果/相关、否定范围、量词与时态；未声明的变化即 blocking，不靠模型自觉。
- **讲得清**：每句一行 edit 记录（含未改句子），original/revised/type/reason
  齐全；模糊理由（"更地道"）被 review.py 标记。
- **说得像**：术语表在改稿前冻结，缩写首现形式、大小写、连字符全篇统一。
- **可复现**：管线纯标准库、确定性切句与审计；tests 含两轮逐字节一致检查；
  无 Python 环境时按 references/workflow.md 手工执行同样步骤。
