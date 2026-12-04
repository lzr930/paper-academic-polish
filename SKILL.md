---
name: academic-language-polish
description: >-
  Polish, revise or proofread academic text in English or Chinese (journal papers,
  theses, grant proposals, abstracts, referee responses, conference papers) while
  preserving the author's claims. Produces a minimal-edit revision, a sentence-level
  original/revised/type/reason change log, a frozen bilingual terminology table, and a
  deterministic audit of numbers, units, citations, figure/table refs, math, hedge
  strength, causal direction, negation, quantifiers and completed-vs-future stance.
  Trigger on: 润色, 学术润色, 语言润色, 改写, 审校, 校对, polish this paragraph,
  revise my abstract, improve the academic English, check terminology consistency,
  修改语法, 术语统一, 中译英润色, referee response polish. Do NOT trigger for pure
  content questions ("what does this mean", "explain this result"), translation as the
  primary request, literature search, or writing new findings from scratch. Never
  rewrite when the user only asks a question about the text.
---

# 学术语言润色 / Academic Language Polish

目标：**改得对、说得像、没改坏、讲得清**。核心纪律是**最小编辑 + 逐句留痕 + 语义守恒**：
只改有缺陷的地方；每一处改动都有原文、改文、类型、理由；数字、单位、引用、图表指向、
限定强度一律不许在润色中悄悄变化。

> 本 Skill 只做语言层编辑，不判断研究结论是否正确，不补造数据、文献或新内容。

## 0. 何时使用 / 何时不用

**使用**：用户要求对已有学术文本做润色、改写、审校、语法/术语/语气修改，或要求
"改得像期刊论文/基金申请书/审稿回复"，且输入是完整文本或章节。

**不用**：
- 纯内容问答（"这段什么意思""这个结果说明什么""帮我解释"）→ 直接回答，**不改写原文**。
- 以翻译为主的任务 → 先翻译，再按本流程润色中/英文，并在修改记录中区分两类操作。
- 从零写论文、编造数据/引用 → 拒绝补造，只处理用户给的材料。

## 1. 输入与输出

运行环境（评测/容器）：

| 路径 | 内容 |
|---|---|
| `/input/task.md` | 任务说明、目标文体、特殊要求 |
| `/input/case.json` | 待处理文本、`output_contract`、可能的术语表/风格要求 |
| `/app/work/` | 中间产物（intake、句子清单、edits、terms、audit） |
| `/app/output/` | 最终交付（`result.json` 必需，另有可编辑稿与修改记录） |

本文件所在目录记为 `SKILL_DIR`（评测环境通常为 `/skills/weekly-skill`）。
脚本只用 Python 标准库；若环境无 `python3`，用 `python`，仍不可用则按
`references/workflow.md` 手工执行同样步骤并手写 `result.json`。

## 2. 强制流程（按顺序，不可跳步）

### 第 0 步：读任务与原文
先读 `/input/task.md` 和 `/input/case.json`，确认：目标文体、语言方向、要处理哪一段、
`output_contract` 要求哪些字段、材料是否不足以判断。**先读后改**，不要凭标签猜内容。

### 第 1 步：切分与冻结
```bash
python3 "$SKILL_DIR/scripts/intake.py" --case /input/case.json --task /input/task.md --work /app/work
```
产出：
- `work/intake.json`：case_id、文体、语言、contract 字段、来源与哈希
- `work/sentences.jsonl`：逐句原文、偏移、受保护片段（数字/单位/引用/图表/公式）、
  限定等级、因果方向、否定与量词
- `work/terms_candidates.json`：术语候选与 case 自带术语表

然后**通读** `sentences.jsonl`。句号编号 `p{段}s{句}` 是后面一切记录的定位键。
若正文是 PDF/DOCX 或散落在单独文件里，`--text /path/to/file` 可直接读取（PDF 需 `pypdf`
或 `pdftotext`；DOCX 用标准库解析），也可先用平台 PDF 工具抽取成文本再传入。

### 第 2 步：建立术语表（`work/terms.json`）
抽取领域术语、缩写全称、同义混用、大小写/连字符/中英写法，按
`references/terminology-governance.md` 冻结为一张表：
```json
{"terms":[{"term":"卷积神经网络","final":"卷积神经网络","en":"convolutional neural network (CNN)",
  "zh":"卷积神经网络","first_at":"p2s3","variants":["卷积网","CNN模型"],"unified":true,
  "abbr":"CNN","expansion":"convolutional neural network"}]}
```
规则：
- 以**原文多数派**为最终写法；原文本身不一致时不要擅自判断哪个"对"。
- 缩写首现写全称；后续统一用缩写。
- 与 case 自带的术语表冲突时，优先 case 的术语表，并在 `uncertainties` 记录冲突。
- 同一概念在引言/方法/结果中来回漂移，必须全篇统一，不能只改一段。

### 第 3 步：逐句最小编辑（第一通道）
**推荐**：先生成全量骨架，再只改有缺陷的行（长文尤其省时、且不会漏句）：
```bash
python3 "$SKILL_DIR/scripts/seed_edits.py" --work /app/work
```
它把每一句写成 `no-change` 行；你只需改动确有缺陷的行。

对**每一句**写一行到 `work/edits.jsonl`：

```json
{"id":"p3s2","revised":"……","type":"grammar","reason":"主谓一致：results→suggest；数值未动"}
```

- `type` 只能取：`grammar`（语法/句法）、`usage`（用词/搭配）、`register`（语域/语气）、
  `terminology`（术语统一）、`clarity`（长句/冗余）、`translationese`（直译腔）、
  `format`（标点/格式）、`no-change`（保留原句）。常见同义词（syntax/wording/style 等）
  会被自动归一，但请直接用标准值。
- 没有缺陷就 `no-change`，**不要为了"更地道"整句重写**。
- 一次只改一个可说明的缺陷；保留原句的信息结构、主语、语序，除非确有歧义。
- 句号编号可写 `p3s2`，也接受 `3-2`、`3.2`、`P3_S2`（自动归一）。
- 长文本**每批 15–25 句**（避免单条回复超 token），写 `edits_part1.jsonl`、`edits_part2.jsonl`…，
  最后
  ```bash
  python3 "$SKILL_DIR/scripts/merge_edits.py" --work /app/work
  ```
  合并为 `edits.jsonl`（自动查重、查漏）。
- 也可把全部改动写成 `work/edits.json`（数组，或 `{"edits":[...]}`），脚本同样接受。

### 第 4 步：守恒审校（第二通道，确定性）
```bash
python3 "$SKILL_DIR/scripts/audit.py" --work /app/work
```
逐句比较原文/改文，检查：数字、单位、引用、图表/章节指向、公式、限定强度、
因果方向、方向反转、否定范围、量词、完成态 vs 计划态、术语漂移、编辑覆盖与理由质量。
`blocking` 必须为 0 才算通过；每条违例都给出句号与修法。
审计还会提示"原句带风格缺陷但改后仍在"（`style-not-fixed`），按 `assets/style-rules.json` 处理。

**若确属有意改变主张**（例如作者要求把"可能"改成"将"），必须在 edit 里声明：
```json
{"id":"p5s1","revised":"...","type":"register","reason":"...",
 "hedge_change":{"from_level":2,"to_level":0,"note":"作者确认改为承诺表述"},
 "semantic_changes":[{"aspect":"tense","note":"已完成→将开展，作者确认"}]}
```
声明会进入 `result.json` 的 `hedge_changes`/`semantic_changes`，供人复核；不声明则判为违规。

### 第 5 步：编辑质量复审（第三通道，建议）
```bash
python3 "$SKILL_DIR/scripts/review.py" --work /app/work
```
查"技术上没违规、但不该这么改"的问题：空泛理由（"更地道/更流畅"）、无意义重写、
全篇改动比例过高、未处理的风格缺陷、术语表缺失。`medium` 项应逐条解决或在
`uncertainties` 说明理由；它不是守恒审计，不阻断交付。

### 第 6 步：回读与文体复核
按 `references/register-guide.md` 通读改后全文：
- 目标文体的时态、人称、句长、礼貌语是否一致；
- 术语是否与第 2 步的表一致；
- 公式、引用编号、图表编号、段落顺序是否未变；
- 改后句是否还表达原句的**全部约束条件**（条件、范围、限定、否定）。

### 第 7 步：生成交付
```bash
python3 "$SKILL_DIR/scripts/assemble.py" --work /app/work --output /app/output
```
改写后的正文由 `edits.jsonl` **机械拼装**，保证"改文 = 所有逐句改动的和"。产出：
`result.json`、`polished_text.md`、`change-log.md`、`terminology.md`、`changes.diff`、`audit.json`。

### 第 8 步：自检（不通过不要交）
```bash
python3 "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output
```
退出码 0 才可交付。若失败，按提示修 `edits.jsonl` 或 `terms.json` 后重跑第 4–8 步。

## 3. 输出契约（`/app/output/result.json`）

必须包含 case 的 `output_contract` 全部字段 + `case_id`。默认字段：

| 字段 | 要求 |
|---|---|
| `case_id` | 原样回填，不改写 |
| `status` | `success` / `partial` / `unable`，与审计结果一致 |
| `status_reason` | 一句话说明完成到哪、为什么 partial/unable |
| `register` / `language` | 目标文体、语言（`en`/`zh`/`bilingual`/`mixed`） |
| `polished_text` | 润色后的完整文本，结构与 LaTeX/Markdown 保持 |
| `edits[]` | **逐句**：`location`（p3s2）、`source_span`、`original`、`revised`、`type`、`reason` |
| `terminology[]` | 冻结术语表：term、final、en、zh、first_at、variants、unified |
| `hedge_changes[]` | 声明过的强度变化；无则空数组 |
| `uncertainties[]` | 需人工确认的冲突、材料缺口、术语疑点；无则写"None identified" |

硬性要求：
- 没改的句子也必须有 `no-change` 条目；否则无法证明"没改坏"。
- 每个 `edit` 的 `original` 必须与 `sentences.jsonl` 一字不差（脚本会校验）。
- 数值/单位/引用被改时，`reason` 必须说明；但**最好的做法是不改**。
- `status=success` 只在覆盖全部句子且 `audit.blocking=0` 时使用。

完整字段说明见 `references/output-contract.md`。

## 4. 异常与边界（必须显式处理）

| 情况 | 处置 |
|---|---|
| 找不到正文 / 材料不足 | `status=unable`，写清缺什么，不臆造文本 |
| 编码混乱/乱码 | 标出区段，不猜测改写；能读的部分照常处理 |
| 公式、代码、`\begin{}` 块 | 原样保留，只改外围叙述；块被改会被审计拦下 |
| LaTeX 命令（`\cite{}`、`\ref{}`） | 视为引用/指向，原样保留 |
| 术语表内部冲突 | 以 case 表 > 原文多数派；冲突写入 `uncertainties` |
| 目标文体不明 | 按期刊论文处理，`register=unknown`，在 `uncertainties` 说明 |
| 中英混排 | 分语言块处理；术语表同时登记中英写法 |
| 超长文本（>200 句） | 按章节分批写 edits，合并后再统一审计；不要牺牲覆盖 |

## 5. 明确禁止

1. 整段/整篇重写替换（不得用"参考改写"代替逐句最小编辑）。
2. 把 `may / suggest / associated with` 升级成 `will / demonstrate / cause`，或反向削弱。
3. 改数字、单位、百分比、置信区间、p 值、引用编号、图表编号。
4. 把"已完成"改成"将开展"，或把"拟开展"写成"已完成"。
5. 添加原文没有的数据、文献、结论、样本量或机制解释。
6. 对纯内容提问擅自改写原文。
7. 提交事先写好的答案；本 Skill 只处理运行时输入。

## 6. 资源索引

| 文件 | 内容 |
|---|---|
| `references/workflow.md` | 完整操作流程、分批策略、质量门、手工降级方案 |
| `references/minimal-edit-policy.md` | 什么算错误、什么算偏好；允许/禁止的改动清单 |
| `references/hedge-strength.md` | 限定强度 5 级表、检测规则、因果/否定/量词/时态守恒 |
| `references/terminology-governance.md` | 术语抽取、冻结、缩写、跨节漂移、`terms.json` 格式 |
| `references/register-guide.md` | 期刊/学位论文/基金/审稿回复/摘要/会议论文 语域速查 |
| `references/translationese-catalog.md` | 中译英直译腔 20+ 模式与改法 |
| `references/output-contract.md` | `result.json` 全字段、别名、状态判定、证据定位 |
| `references/case-intake.md` | 未知 `case.json` 结构、编码、LaTeX/Markdown/PDF、缺失字段 |
| `references/quality-rubric.md` | 100 分自评表与基础 Agent 常见失败点 |
| `assets/glossary-seed.json` | 通用双语术语种子与短语替换表 |
| `assets/style-rules.json` | 机器可读的风格 lint 规则（口语/宣传/名物化/元话语） |
| `examples/demo-case/` | 标注为示例的最小输入/输出（合成文本，非正式案例） |
| `tests/run_tests.py` | 53 项回归：3 合成案例全流程 + 对抗种子缺陷 + 确定性 + 空输入诚实失败 |
| `tests/comparison.md` | 技能 vs 模拟基线对照（对应题目命名的失败模式） |

## 7. 最小调用示例（示意，非正式案例）

输入 `case.json`：
```json
{"case_id":"demo-001","text":"The results suggests that the drug may reduce pain.","output_contract":["polished_text","edits"]}
```
执行：
```bash
python3 "$SKILL_DIR/scripts/intake.py" --case case.json --work /app/work
# 写 edits.jsonl: {"id":"p1s1","revised":"The results suggest that the drug may reduce pain.","type":"grammar","reason":"主谓一致：results→suggest；may 保留"}
python3 "$SKILL_DIR/scripts/audit.py" --work /app/work
python3 "$SKILL_DIR/scripts/assemble.py" --work /app/work --output /app/output
python3 "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output
```
输出 `result.json` 中 `edits[0]` 保留原文、改文、类型与理由；完整示例见
`examples/demo-case/output/`（result.json 等，明确标注为示例）。

## 8. 版本与维护

- 版本：2.2.0（术语表 + 守恒审计 + 编辑复审 + 机械拼装 + 自检门 + 53 项回归）。
- 规则唯一来源：`references/hedge-strength.md`（强度）、`references/terminology-governance.md`（术语）、
  `assets/style-rules.json`（风格 lint）。改规则即全局生效。
- 新增学科术语：追加 `assets/glossary-seed.json` 的 `terms`，不要改脚本。
- 回归：`python3 tests/run_tests.py` 必须全绿后再交付。
