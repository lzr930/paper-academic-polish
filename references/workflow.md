# 工作流详解（Workflow）

本文件是 `SKILL.md` 的展开版：每一步做什么、产出什么、什么算通过、失败时怎么办。
执行顺序不可交换：**先冻结、再逐句改、再确定性审计、最后机械拼装**。

## 0. 读输入（2–5 分钟）

1. 读 `/input/task.md`：目标文体、语言方向、特殊要求（如"只改摘要""保留第一作者口吻"）。
2. 读 `/input/case.json`：待处理文本、`output_contract`、可能的术语表/风格规则。
3. 判断材料是否足够：只有标题、只有半句话、或全是乱码 → 直接 `status=unable`，写清缺什么。
4. 记录任务约束（写进最终 `uncertainties`）：文体、语言、必须保留的表述、禁止改的段落。

**不要**凭字段名猜内容。`text`、`abstract`、`materials[0].text` 都读一遍再决定处理哪段。

## 1. 切分与冻结（intake）

```bash
python3 "$SKILL_DIR/scripts/intake.py" \
  --case /input/case.json --task /input/task.md --work /app/work
```

产物：

| 文件 | 用途 |
|---|---|
| `intake.json` | case_id、文体、语言、contract 字段、来源哈希、统计 |
| `sentences.jsonl` | 逐句：id、段/句、原文、偏移、受保护片段、限定等级、因果方向、否定/量词 |
| `document.json` | 段落结构（用于最后无损拼装） |
| `terms_candidates.json` | 术语候选、缩写、case 自带术语表 |
| `source.txt` | 实际处理文本（用于 diff） |

通过标准：`sentences` 数量与原文肉眼一致；句子没有在缩写、小数点、引用中间被切断；
受保护片段列表里能看到你预期的所有数字与引用。

若切分错误（例如 LaTeX 命令被拆开），用 `--text` 指定纯正文文件，或手工整理一份
`source.txt` 后重跑；不要带着错误切分继续。

## 2. 术语冻结（terms.json）

按 `terminology-governance.md` 建表。最少覆盖：

- 出现 ≥2 次的领域名词；
- 所有缩写（含全称、首现位置）；
- 原文中同义混用的词（一个概念多种写法）；
- 中英双语写法（中译英/英译中任务）。

**冻结**意味着：后面每一句都必须用 `final` 列写法，不能即兴换词。

## 3. 逐句编辑（edits.jsonl）

### 3.1 决策顺序（每句都走一遍）

1. 有硬错误吗？（主谓一致、时态、冠词、介词、单复数、悬垂修饰、标点、残句）
   → 只改错误处。
2. 有搭配/用词错误吗？（`comprises of`、`different from each other`、`进行了研究`）
   → 改成领域惯用搭配。
3. 有语域问题吗？（口语、宣传腔、第一人称滥用、绝对化）→ 按目标文体调整。
4. 有术语不一致吗？→ 按术语表统一。
5. 有长句/冗余导致歧义吗？→ 切分或删冗余，保留全部信息。
6. 以上都没有 → `no-change`，原句不动。

### 3.2 书写格式

```json
{"id":"p4s2","revised":"……","type":"terminology","reason":"“卷积网”统一为冻结写法“卷积神经网络”"}
```

- `id` 必须来自 `sentences.jsonl`，不改、不造。
- `revised` 是**完整句子**（含句末标点），不是片段。
- `reason` 一句话：原文错在哪 + 为什么改后不改变含义。禁止"更地道""更流畅"这类空理由。
- 同一句有多个缺陷时，选主导类型，理由里并列说明；不要为凑类型拆成多行。

### 3.3 分批（长文）

每批 15–25 句，文件名 `edits_part01.jsonl`、`edits_part02.jsonl`……（单条回复有 token 上限，宁可多批）
超过 80 句时，用 `offset/limit` 分段读 `sentences.jsonl`，逐段写 edits，不要一次把全文塞进上下文。
每批写完先自查：编号连续、无重复、`revised` 非空。全书写完后：

```bash
python3 "$SKILL_DIR/scripts/merge_edits.py" --work /app/work
```

合并脚本会列出缺失 id 与重复 id。缺失必须补齐，不能留空。

### 3.4 禁止的编辑

- 为了"更学术"把整句换一种说法（同义替换不解决任何缺陷）。
- 把被动改主动、名词化改动词化，仅当它确实造成歧义/冗长时才可以。
- 合并或拆分段落；调整段落顺序。
- 改标题层级、编号、图注位置。

## 4. 守恒审计（audit.py）

```bash
python3 "$SKILL_DIR/scripts/audit.py" --work /app/work
```

审计是**确定性**的，不依赖模型判断，逐句比较原文与改文：

| 检查 | 触发条件 | 处置 |
|---|---|---|
| number-changed | 数字多重集变化（含百分比、区间、p 值） | 还原数字 |
| unit-changed | 单位多重集变化 | 还原单位 |
| citation-changed | `[12]`、`(Smith, 2020)`、`\cite{}` 变化 | 还原引用 |
| reference-changed | Fig./Table/图/表/式 指向变化 | 还原指向 |
| math-changed | `$...$`、`\[...\]`、公式块变化 | 还原公式 |
| hedge-strength | 限定等级变化且未声明 | 还原强度或声明 |
| causal-direction | 相关↔因果互换且未声明 | 还原措辞或声明 |
| polarity-reversal | 增/减、有效/无效、显著/不显著等方向反转 | 还原方向或声明 |
| negation-scope | 否定词数量变化且未声明 | 还原否定范围或声明 |
| quantifier | 量词集合变化且未声明 | 还原量词或声明 |
| tense-shift | 完成态↔计划态变化且未声明 | 还原时态或声明 |
| terminology-drift | 冻结写法之外的变体仍存在 | 统一为 final |
| coverage-missing | 有句子没有 edit | 补 no-change 或实际编辑 |
| missing-reason / invalid-type | 理由空/类型非法 | 补理由/改类型 |
| over-deletion | 改后长度 < 原文 55% | 检查是否删掉了信息 |

**通过标准：`blocking = 0`。** `medium`/`low` 是提示，逐条判断后在 `uncertainties` 交代。

声明格式（只用于作者确认过的有意改动）：

```json
{"id":"p5s1","revised":"...","type":"register","reason":"...",
 "hedge_change":{"from_level":2,"to_level":0,"note":"作者确认改为承诺"},
 "semantic_changes":[{"aspect":"tense","note":"已完成→将开展，作者确认"}]}
```

### 4.1 编辑质量复审（review.py，建议）

```bash
python3 "$SKILL_DIR/scripts/review.py" --work /app/work
```

守恒审计只保护"不改变主张"；复审保护"改动方式本身合理"。它查：

| 类型 | 含义 | 处置 |
|---|---|---|
| generic-reason | 理由是"更地道/更流畅"等偏好 | 写出具体缺陷（语法/搭配/语域） |
| over-editing | 改动句数 > 60% | 逐句确认是否真有缺陷；纯风格偏好改回 no-change |
| over-deletion | 改后长度中位数 < 原文 60% | 检查是否删掉信息 |
| over-expansion | 改后长度中位数 > 原文 160% | 检查是否添加原文没有的内容 |
| style-flags-left | 原句带风格缺陷（如 a lot of）但未改 | 按 `assets/style-rules.json` 修掉或说明保留理由 |
| short-reason | 理由 < 8 字符 | 补一句可复核的理由 |
| terminology-missing | 没有 `terms.json` | 建表；否则术语一致性无法证明 |
| no-edits | 一句都没改 | 若原文确实干净，在 `uncertainties` 说明 |

`review.json` 是建议清单，不阻断交付；但 `medium` 项应在 `uncertainties` 或修改中交代。

## 5. 回读（第二遍人工复核）

审计只查"可机械比较"的东西；下面这些必须人/模型回读：

1. 改后句是否仍表达原句的**全部**约束：条件（under X）、范围（in vitro）、对象（n=48）、
   否定（not all）、比较级（higher than）、例外（except）。
2. 术语是否全篇一致（尤其引言 vs 方法 vs 结论）。
3. 文体是否统一：时态、人称、礼貌语、句长。
4. 段落之间逻辑连接是否因单句修改而断裂（必要时只调连接词，不重写段落）。
5. 读起来是否仍像"同一位作者写的"。

## 6. 拼装与自检

```bash
python3 "$SKILL_DIR/scripts/assemble.py" --work /app/work --output /app/output
python3 "$SKILL_DIR/scripts/selfcheck.py" --work /app/work --output /app/output
```

`assemble.py` 用 `edits.jsonl` 机械重建正文：**交付的 `polished_text` 不是另写的一份，
而是所有逐句改动的拼接**。因此原文—改文对照天然一致，可逐条复核。

自检项：contract 字段齐全、一句一条 edit、`original` 与源句一字不差、`source_span` 对齐、
正文等于改动拼接、`status` 与审计一致、无占位符/空理由。

## 7. 手工降级（脚本不可用时）

1. 用普通文本编辑器按句切分，编号 `p{段}s{句}`。
2. 按第 3 节逐句写 `edits.jsonl`（JSON Lines，一行一条）。
3. 按第 4 节人工核对数字/引用/限定，至少在 `uncertainties` 里注明"未运行确定性审计"。
4. 手工拼装正文，确保与 `edits.revised` 完全一致。
5. `status` 不要写 success，写 `partial` 并说明原因。

## 8. 失败处理

| 失败 | 动作 |
|---|---|
| intake 退出码 2 | 读 `intake.json.error`；检查 case 是否有长文本；必要时用 `--text` |
| audit 大量 coverage-missing | 还没写 edits 或 id 写错；对照 `sentences.jsonl` |
| audit 报术语漂移 | 改 `edits` 或 `terms.json` 的 `final`；不要删术语条目绕过 |
| assemble 报 contract missing | 看 `intake.contract.fields`，补字段或加别名映射 |
| selfcheck 报正文≠拼接 | 有人手改了 `polished_text`；以 edits 为准重新 assemble |
| 时间不够 | 先交 `status=partial` 的完整结果（含已处理部分与缺口），不要交半成品 JSON |
