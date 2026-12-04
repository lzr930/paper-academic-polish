# 文体与语域速查（Register Guide）

先判定目标文体，再决定什么该改。同一句话在期刊论文里是错误，在审稿回复里可能完全合适。
判错文体，比不改更糟。

## 0. 判定方法

从 `task.md`、`case.json`、文本特征三处取证：
- 明确词：`journal / 期刊 / manuscript / 论文`、`thesis / 学位论文`、`grant / 基金 / 申请书`、
  `referee / 审稿回复 / response`、`abstract / 摘要`、`conference / 会议`。
- 文本特征：有 Methods/Results → 期刊；有章节编号/目录 → 学位论文；有"拟开展/预期成果" → 基金；
  有"感谢审稿人/我们已补充" → 审稿回复。
- 判不出 → `register=unknown`，按期刊处理，并在 `uncertainties` 说明。

## 1. 期刊论文（journal）

**目标**：客观、信息密集、无营销腔、限定准确。

| 维度 | 规则 |
|---|---|
| 时态 | 方法与结果用过去时（`was measured`）；结论与一般事实用现在时（`These results indicate`）；图表描述可用现在时 |
| 人称 | 可用 `we`（多数期刊接受）；避免 `I`；避免"作者认为"式第三人称 |
| 句长 | 20–35 词为主；超过 45 词检查是否可切分 |
| 语气 | 中性；结论强度与证据匹配（见 hedge-strength.md） |
| 禁用 | `very`, `really`, `a lot of`, `huge`, `revolutionary`, `obviously`, 感叹号 |

改例：
- 原：`We did a lot of experiments and got really good results.`
- 改：`We performed 24 experiments, and the best configuration reduced error by 12.4%.`
- 说明：删除口语与空泛评价，补回原文已有的数量与数值（不得新增）。

## 2. 学位论文（thesis / dissertation）

**目标**：比期刊更详细，允许解释性段落；但术语与结论标准更严（篇幅长，漂移多）。

| 维度 | 规则 |
|---|---|
| 结构 | 保留章节编号、标题层级、"本章/本节"指代 |
| 术语 | 全篇统一（引言、方法、实验、结论），跨章再查一遍 |
| 时态 | 方法与结果为过去时；背景与原理为现在时 |
| 人称 | 中文常用"本文/本研究/本章"；英文可用 `we` 或 `this thesis` |
| 允许 | 更长的过渡句、更详细的解释；但不允许口语与宣传腔 |

改例：
- 原：`我们做了实验，效果很好。`
- 改：`本章通过 12 组对照实验评估了该方法的性能。`
- 注意：如果原文没有"12 组"，不得补数字；应写"通过对照实验评估了该方法"。

## 3. 基金申请书（grant proposal）

**目标**：清晰、有说服力、突出创新与可行性，但不浮夸、不把计划写成成果。

| 维度 | 规则 |
|---|---|
| 立场 | `拟/将/预期/有望`（未来）与 `已完成/已验证`（过去）严格区分 |
| 人称 | 中文用"本项目/申请人/项目组"；英文可用 `we` |
| 语气 | 自信但不绝对；`is expected to / has the potential to` 保留 |
| 结构 | 问题—缺口—目标—方法—可行性—预期成果，逻辑连接不可断 |
| 高频错误 | 中译英直译腔（见 translationese-catalog.md） |

改例：
- 原：`In order to solve this problem, we carry out the research on a new method, and it is worth noting that the method has the characteristics of high efficiency.`
- 改：`To address this gap, we will develop a method that targets the efficiency bottleneck.`
- 注意：`carry out the research on` 是直译；`will develop` 保留了未来计划；不新增"bottleneck"除非原文有。

## 4. 审稿回复（referee response）

**目标**：礼貌、逐点、专业；不回避、不硬顶、不篡改审稿人问题。

| 维度 | 规则 |
|---|---|
| 结构 | 保留 `Reviewer 1 / Comment 1.1 / Response / Changes` 编号与顺序 |
| 语气 | `We thank the reviewer for ...`；不同意见用 `We respectfully disagree because ...` |
| 事实 | `We have added ... (p. 5, lines 12–18)` 这类动作与位置不能改 |
| 禁止 | 把"我们已补充"改成"我们将补充"；把审稿人的批评删掉或弱化 |

改例：
- 原：`We think the reviewer is wrong. The method is good.`
- 改：`We respectfully disagree with this point. The method was validated on three independent cohorts (Section 3.2).`
- 注意：不得新增未做过的验证；若原文没有，保留"we believe"并说明理由。

## 5. 英文摘要（abstract）

**目标**：高度浓缩；每句承担功能（背景/问题/方法/结果/结论）。

| 维度 | 规则 |
|---|---|
| 长度 | 不改写成段落；不扩写；不删关键结果 |
| 要素 | 研究问题、方法、关键数值、结论、限定 |
| 时态 | 背景现在时；方法与结果过去时；结论现在时 |
| 缩写 | 首现展开（`intermittent fasting (IF)`），后文用缩写 |
| 数值 | 百分比、CI、p 值、样本量一个不能少 |

改例：
- 原：`The results suggests that IF may improve working memory, but the sample is small.`
- 改：`The results suggest that IF may improve working memory; however, the small sample limits generalization.`
- 注意：`may` 保留；`suggests→suggest` 是语法；`limits generalization` 是原文意思的等价表达。

## 6. 会议论文（conference）

**目标**：接近期刊但更紧凑；允许适度强调贡献，但仍需证据。

| 维度 | 规则 |
|---|---|
| 语气 | 可写 `We propose ...`，但效果陈述仍需数据 |
| 篇幅 | 句子更短；删背景铺垫，不删方法细节 |
| 时态 | 与期刊一致 |
| 禁止 | 把"初步结果"写成"最终结论" |

## 7. 跨文体红线

| 违规 | 说明 |
|---|---|
| 口语化 | `a lot of`, `really`, `stuff`, `搞`, `弄`, `东西` |
| 宣传化 | `revolutionary`, `groundbreaking`, `国际领先`, `填补空白` |
| 绝对化 | `always`, `never`, `完全`, `必然`（无数据支撑时） |
| 人称误用 | 中文期刊/学位论文中的"我们"未统一；英文中的 `I` |
| 时态漂移 | 同一段里过去时/现在时无理由切换 |
| 礼貌语丢失 | 审稿回复里的感谢、致歉被删 |
| 结构破坏 | 改标题编号、合并段落、移动图注 |

## 8. 语域调整的最小干预

- 只替换违规词，不重写整句：`really important` → `important`（不是 `plays a crucial role`）。
- 只在该段首次出现时统一人称，不逐句强改。
- 语域与主张强度冲突时，**强度优先**：宁可保留稍口语的表达，也不升级结论。
