# 术语治理（Terminology Governance）

术语漂移是长稿最容易被忽略、也最容易被复核出来的问题：同一概念在引言叫 A、方法叫 B、
结论又变成 C。本文件规定如何抽取、冻结、统一、复用术语表。

## 1. 抽取什么

按优先级：

1. **领域核心名词**：出现 ≥2 次，或虽只出现 1 次但位于标题/摘要/结论。
2. **缩写与全称**：`convolutional neural network (CNN)`、`随机梯度下降（SGD）`。
   记录首现位置，规定首现形式。
3. **同义混用**：同一量/概念的不同说法。
   - `efficiency / performance / effectiveness` 是否同一量？
   - `训练集 / 训练数据集`、`卷积神经网络 / 卷积网 / CNN 模型`
   - `state-of-the-art / state of the art / SOTA`
4. **中英对照**：中译英/英译中任务必须同时登记 `en` 与 `zh`，保证双向一致。
5. **大小写/连字符/全半角**：`Dice 系数` vs `Dice系数`、`qPCR` vs `q-PCR`、`°C` vs `℃`。

## 2. 冻结规则

- **多数派优先**：原文 A 用 5 次、B 用 2 次 → 冻结 A，把 B 改成 A，并在表里注明"原第 N 段另有 B"。
- **不擅自判断对错**：两个写法都合理、无法判断时，`unified: false` 并在 `uncertainties` 请人确认；
  不要因为"听起来更专业"就换掉作者的术语。
- **case 自带术语表优先**：若 `case.json` 提供了术语/译名表，以它为准；冲突写入 `uncertainties`。
- **缩写首现**：首次出现写 `全称 (缩写)`，后文统一用缩写；表格里 `abbr`/`expansion` 两列支持审计。
- **标题与摘要**：标题里可保留全称；摘要首现仍需展开缩写（除非期刊要求不同）。
- **图注/表注**：与正文同一术语表，不另起一套。

## 3. `work/terms.json` 格式

```json
{
  "terms": [
    {
      "term": "卷积神经网络",
      "final": "卷积神经网络",
      "en": "convolutional neural network (CNN)",
      "zh": "卷积神经网络",
      "first_at": "p2s3",
      "variants": ["卷积网", "CNN模型"],
      "unified": true,
      "abbr": "CNN",
      "expansion": "convolutional neural network",
      "note": "正文统一用全称；如需缩写，首现写“卷积神经网络（CNN）”。"
    }
  ]
}
```

| 字段 | 含义 | 必填 |
|---|---|---|
| `term` | 原文写法（规范形式） | 是 |
| `final` | 冻结后的统一写法 | 是 |
| `en` / `zh` | 中英对照 | 建议 |
| `first_at` | 首现句号（p2s3） | 建议 |
| `variants` | 需要清除的变体 | 是（无则空数组） |
| `unified` | 是否允许审计按 high 处理漂移 | 是 |
| `abbr` / `expansion` | 缩写与全称（审计检查首现） | 可选 |
| `note` | 冲突/例外的说明 | 可选 |

`variants` 是审计的依据：改后正文里只要还出现变体，就报 `terminology-drift`。
因此**不要**把 `final` 本身放进 `variants`，也不要把 `final` 包含的子串当变体。

## 4. 跨节漂移处理

1. 用 `intake.py` 的 `terms_candidates.json` 找候选：种子词、缩写、`名词+（ABBR）`、中文术语后缀。
2. 逐段扫描同一概念的写法，统计各写法出现位置（引言/方法/结果/讨论）。
3. 定 `final`，把所有非 final 写法列入 `variants`。
4. 逐句替换（只改术语本身，不动句子其他部分），类型记 `terminology`。
5. 替换后重跑 `audit.py`；若某变体是**有意保留**（例如引文原题、仪器商标），
   在 `note` 说明并把它从 `variants` 移除，不要为了通过审计而删术语表。

## 5. 双语对齐

中译英任务最容易出现"一个中文术语、两个英文译名"：

| 中文 | 冻结英文 | 禁止的漂移 |
|---|---|---|
| 界面钝化 | interface passivation | interface deactivation, surface inactivation |
| 能量转换效率 | energy conversion efficiency | energy conversion rate, power efficiency |
| 注意力机制 | attention mechanism | attention model, attention module（除指模块实体） |
| 强化学习 | reinforcement learning | enhanced learning, reinforcement training |

规则：
- 同一英文术语在全篇只用一个形式；缩写首现展开。
- 中文原稿里的"进行/开展/加以"等虚动词不要直译成 `carry out / conduct`，先看是否需要名词化。
- 术语表同时登记 `en` 与 `zh`，方便回译核对。

## 6. 常见冲突与处置

| 冲突 | 处置 |
|---|---|
| 原文两写法各占一半 | 取与标题/摘要一致的写法；`unified: false` + `uncertainties` |
| case 术语表与原文冲突 | case 表优先；记录"已按 case 表统一，原文另有 X" |
| 缩写与全称都被当术语 | 只保留一条，`term` 写全称，`abbr` 写缩写 |
| 同形异义（`cell` 生物/电池） | 拆成两条，`note` 说明语境，避免误替换 |
| 术语只出现一次 | 一般不改；若明显错误，改后记 `terminology` |

## 7. 复用与维护

- 领域术语沉淀到 `assets/glossary-seed.json`，跨稿件复用；新增不要改脚本。
- 每篇稿件的最终术语表落在 `result.json.terminology` 与 `output/terminology.md`，可直接给下一轮润色用。
- 审计脚本只信 `terms.json`；术语表的修改即规则修改，需在 `uncertainties` 交代原因。
