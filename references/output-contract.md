# 输出契约（result.json）

`/app/output/result.json` 是唯一必需的机器可读交付。本文件说明字段、状态判定、
证据定位、contract 别名与常见错误。

## 1. 顶层结构（默认契约）

```json
{
  "case_id": "case-xxx",
  "input_id": "文本哈希前16位",
  "status": "success",
  "status_reason": "all 42 sentences covered (17 changed); conservation audit passed ...",
  "register": "journal",
  "language": "en",
  "source": {
    "file": "/input/case.json",
    "sources": [{"path": "text", "chars": 2140, "sha256": "..."}],
    "chars": 2140,
    "sha256": "..."
  },
  "polished_text": "……完整正文……",
  "edits": [
    {
      "location": "p3s2",
      "source_span": [412, 468],
      "original": "原文句子。",
      "revised": "改后句子。",
      "type": "grammar",
      "reason": "主谓一致：results→suggest；数值未动",
      "hedge_change": {"from_level": 2, "to_level": 2, "note": "..."},
      "semantic_changes": [{"aspect": "tense", "note": "..."}]
    }
  ],
  "terminology": [
    {"term": "…", "final": "…", "en": "…", "zh": "…", "first_at": "p2s1",
     "variants": ["…"], "unified": true, "note": ""}
  ],
  "hedge_changes": [
    {"location": "p5s1", "from_level": 2, "to_level": 0, "note": "作者确认"}
  ],
  "semantic_changes": [
    {"location": "p5s1", "aspect": "tense", "note": "已完成→将开展，作者确认"}
  ],
  "uncertainties": ["…需要人工确认的事项…"],
  "audit": {
    "pass": true,
    "blocking": 0,
    "warnings": 3,
    "counts": {"sentences": 42, "edits": 42, "changed": 17, "no_change": 25},
    "violations": []
  },
  "runtime": {"skill": "academic-language-polish", "version": "2.1.0",
              "generated_at": "2026-01-01T00:00:00Z", "work_dir": "/app/work"},
  "contract": {"required": ["case_id", "polished_text", "edits", "..."],
               "present": ["..."], "missing": [], "raw": {}}
}
```

## 2. 字段语义

| 字段 | 语义 | 常见错误 |
|---|---|---|
| `case_id` | 原样回填输入标识 | 自己编一个、改写大小写 |
| `status` | `success` / `partial` / `unable` | 有 blocking 还写 success |
| `status_reason` | 一句话交代完成度与缺口 | 空泛的"已完成" |
| `register` | `journal/thesis/grant/referee-response/abstract/conference/unknown` | 猜成 journal |
| `language` | `en/zh/bilingual/mixed` | 中文文本写 en |
| `polished_text` | 完整正文，结构（标题/段落/公式）保持 | 只给改动句子、重排段落 |
| `edits[]` | 逐句记录，**包括没改的句子** | 只列改了的句子 |
| `source_span` | 原句在源文本中的 `[start, end)` 偏移 | 手写偏移、与源句不匹配 |
| `terminology[]` | 冻结术语表 | 只列缩写、缺 variants |
| `hedge_changes[]` | 声明过的强度变化 | 把未声明的升级也写进来 |
| `semantic_changes[]` | 声明过的因果/否定/量词/时态变化 | 用它掩盖数字改动 |
| `uncertainties[]` | 材料缺口、术语冲突、需作者确认处 | 空数组冒充"全确定" |
| `audit` | 确定性审计摘要 | 手改 `pass` 或删掉违例 |

## 3. 状态判定

| 条件 | status |
|---|---|
| 找不到正文 / 无法读取 / 没有 edit | `unable` |
| 有 blocking 审计项（数字、引用、强度、术语、覆盖等） | `partial` |
| contract 必填字段缺失 | `partial` |
| 全部句子已覆盖、`audit.blocking=0`、contract 齐全、至少改过一句 | `success` |
| 一句都没改（>2 句文档） | `partial`（除非原文确实干净，需在 uncertainties 说明） |

**不允许**为了让状态变好看而删违例、改 `audit`、或把未改的句子从 `edits` 里去掉。
审计是确定性脚本产出的，审阅者可以复算。

## 4. contract 字段与别名

`case.json` 的 `output_contract` 可能是：

- 字符串数组：`["polished_text","edits"]`
- 对象：`{"polished_text":"...", "edits":"..."}`（取 key）
- 嵌套：`{"required_fields":["..."]}` / `{"fields":[...]}` / `{"required":[...]}`

`assemble.py` 会把每个必填字段放到顶层；若字段名与默认字段不同，按别名映射：

| 核心字段 | 接受的别名 |
|---|---|
| `polished_text` | revised_text, final_text, edited_text, output_text, polished, text, result_text, final_version, output_document, revised_manuscript |
| `edits` | changes, change_log, modifications, revisions, edit_list, sentence_changes, revision_log, change_records |
| `terminology` | terms, glossary, term_table, terminology_table, glossary_table |
| `hedge_changes` | strength_changes, claim_changes, claim_strength_changes |
| `semantic_changes` | meaning_changes |
| `uncertainties` | uncertainty, caveats, notes, warnings, open_questions, open_items, limitations |
| `status_reason` | reason, summary, overview |
| `register` | genre, register_type |
| `language` | lang |

无法映射的字段会置 `null`，进入 `contract.missing`，并把状态降为 `partial`。
这不是失败：宁可显式缺失，也不要伪造一个字段。

## 5. 证据与可复核性

- 每个 `edit.location` 对应 `sentences.jsonl` 的 `id`（`p{段}s{句}`），审阅者可按段号回查。
- `source_span` 是原句在源文本中的偏移，可用脚本校验；错位会被自检拦下。
- `original` 必须与源句一字不差（含标点、全半角）；自检会逐条比对。
- `polished_text` 由 `edits.revised` 机械拼装，不是另写的一份；这是"原文—改文对照"可靠的前提。
- `change-log.md`、`terminology.md`、`changes.diff` 是同一结果的三种可读视图，供人快速复核。

## 6. 常见错误与修复

| 现象 | 原因 | 修复 |
|---|---|---|
| `contract.missing` 非空 | 字段名不在别名表 | 在 `result.json` 手工补该字段，或扩展 `assemble.py` 别名 |
| `polished_text` 与拼接不符 | 手改过正文 | 只改 `edits.jsonl`，重新 assemble |
| `edits` 数量 ≠ 句数 | 漏句/多句 | 补齐缺失 id，删未知 id |
| `audit.blocking>0` | 数字/引用/强度/术语变化 | 按 `audit.violations` 逐条还原或声明 |
| 状态 success 但自检失败 | 绕过了脚本 | 以 `selfcheck.py` 为准，不可手改 |
| 术语表为空 | 没写 `terms.json` | 从 `terms_candidates.json` 建表；缺失会降级为自动候选并标 `unified:false` |

## 7. 部分结果（partial）怎么写

- `status=partial`，`status_reason` 写清：处理到哪、哪些句子未处理、为什么。
- 未处理的句子仍保留 `no-change` 条目并在 `reason` 说明"未处理：材料缺失/超时"。
- `uncertainties` 列出所有阻塞项；不要用"已完成"掩盖。
- 已完成的句子仍要完整、可复核；部分结果也必须能直接用。
