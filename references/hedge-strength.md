# 限定强度与守恒（Hedge Strength Conservation）

润色最常见的"没改坏"事故：整段重写后，`may / suggest / associated with` 不见了，
结论从"可能相关"变成"证明导致"。本文件是判定强度、检测变化的唯一依据。

## 1. 五级强度表

判定取句中**最弱**的限定标记（一个 `may` 就能把整句拉到 2 级）。

| 等级 | 含义 | 中文标记 | English markers |
|---|---|---|---|
| 5 | 强断言/证明 | 证明、证实、确立、必然、总是、从不、不可能、毋庸置疑 | prove(s/d), demonstrate(s/d), establish(es/ed), confirm(s/ed), necessarily, always, never, impossible, rules out |
| 4 | 较强证据 | 表明、显示、揭示、显著、强烈、一致地、明确 | show(s/n/ed), indicate(s/d), reveal(s/ed), significantly, significant, strongly, consistently, clearly, unambiguously, robustly |
| 3 | 中等/相关 | 提示、支持、相关、关联、倾向于、一般、通常、有助于 | suggest(s/ed), support(s/ed), associate(d), correlat(ed/ion), link(ed), tend(s), generally, typically, likely |
| 2 | 较弱/可能 | 可能、或许、也许、似乎、大概、有望、预期、潜在、推测 | may, might, could, can, appear(s), seem(s), possible/possibly, potential(ly), perhaps, presumably, probably, expected, is expected to, be able to |
| 1 | 最弱/未知 | 尚不清楚、尚不明确、有待、初步、需要进一步、尚未、暂无定论 | unclear, unknown, tentative, speculative, preliminary, remains to be, warrants further, further study, not yet, remains an open question |
| 0 | 无显式限定 | —（陈述事实/方法/定义） | — |

**注意**：
- `significant` 有歧义（统计显著 vs 重要）。若原文用它表示统计显著，视为 4 级描述性，
  但**不得**因润色把 `significant` 升级为 `prove`。
- `clearly` 既是 4 级标记，也是语域提示（无证据的"显然"）；改语域时保留其"明确"含义或整句不改。
- 条件句里的 `can`（能力）与 `may`（可能）都算 2 级；把 `can` 改成 `is able to` 仍是 2 级。

## 2. 守恒规则（逐条执行）

1. **同级保持**：改后等级 = 原等级，最安全。
2. **禁止升级**：2→3/4/5、3→4/5 一律禁止，除非原文别处已有更强表述且理由中引用。
3. **降级需记录**：5→4、4→3、3→2 等弱化同样改变主张，必须写 `hedge_change` 并说明理由。
4. **相关 ≠ 因果**：`associated with / correlated with / linked to / 与…相关` 不得改为
   `causes / leads to / results in / 导致 / 引起`。
5. **否定范围等价**：`not all / few / rarely / only if / unless / except / 仅 / 除…外` 的
   作用范围必须保持；`A was not caused by B` 不能改成 `B caused A`。
6. **量词等价**：`all / most / some / few / any / at least / up to / 所有 / 多数 / 部分 /
   少数 / 至少 / 至多` 不得扩大或缩小。
7. **条件与限定保留**：`in vitro / in vivo / under X / for n = 3 / assuming Y / 在…条件下`。
8. **完成态 vs 计划态**：`have completed / 已完成 / 已建立` 不得改成 `will / 拟 / 将`，
   反之亦然（基金申请书最常出的错）。
9. **数值/单位/引用/图表**：一字不改；确需格式修正时理由写"仅格式，未改数值"。

## 3. 双重限定与叠加

- `may suggest`：`may`(2) + `suggest`(3) → 取 2。改写成 `suggest`（3）就是**升级**。
- `may be associated with`：2 + 3 → 2。
- 原句 `These findings may suggest that X is associated with Y`（2）不能改成
  `These findings suggest that X is associated with Y`（3）——升级。
- 也不能改成 `These findings demonstrate that X causes Y`（5 + 因果）——双重违规。

## 4. 因果 vs 相关：判定表

| 原文 | 允许的改法 | 禁止的改法 |
|---|---|---|
| `associated with` | 保留；改语序/时态 | `causes`, `leads to`, `drives`, `results in` |
| `correlated with` | 保留；补"statistically" | `is responsible for` |
| `suggests a link between A and B` | 保留 link；改句法 | `proves A causes B` |
| `A was reduced by B`（有干预/机制证据） | 保留因果 | 降级为 `A was associated with B`（除非作者确认） |
| `X may contribute to Y` | 保留 contribute/may | `X determines Y` |

中文同理：`与…相关`、`可能影响`、`有助于`、`伴随` 都不得改成 `导致`、`决定`、`引起`。

## 4b. 方向反转（polarity）

除了因果，**方向**也会被静默改反：

| 原文 | 错误改法 | 检测名 |
|---|---|---|
| `increased`、`higher`、`提高` | `decreased`、`lower`、`降低` | polarity-reversal |
| `improved`、`effective` | `worsened`、`ineffective` | polarity-reversal |
| `significant` | `insignificant` | polarity-reversal |
| `more`（更多） | `less`（更少） | polarity-reversal |

审计按句比较方向词；同一句同时出现两个方向（如"提高 A、降低 B"）时跳过，避免误报。
若作者确实要反转方向，声明 `semantic_changes: [{"aspect":"polarity","note":"..."}]`。

## 5. 否定与量词：常见的静默反转

| 原文 | 错误改法 | 为什么错 |
|---|---|---|
| `not all patients responded` | `all patients responded` | 否定范围丢失 |
| `few studies addressed X` | `several studies addressed X` | 量级改变 |
| `no significant difference` | `a difference` | 结论反转 |
| `only in the high-dose group` | `in the high-dose group` | 限定条件丢失 |
| `did not increase adverse events` | `decreased adverse events` | 从"无增加"变成"减少" |
| `it remains unclear whether X` | `X is likely` | 1 级→2/3 级 |

中文：`未见明显差异` 不能改成 `差异不明显`（可接受）或 `无差异`（绝对化）；
`部分样本` 不能改成 `样本`（隐含全部）。

## 6. 时态/立场（grant、thesis 高危）

| 原文 | 含义 | 禁止 |
|---|---|---|
| `We have completed the preliminary experiments` | 已完成 | 改成 `We will complete` |
| `This project is expected to provide ...` | 预期 | 改成 `This project provides ...` |
| `We will establish ...` | 计划 | 改成 `We established ...` |
| `拟开展`、`计划`、`将` | 未来 | 改成 `已完成`、`已建立` |
| `已建立`、`已验证` | 完成 | 改成 `拟建立`、`将验证` |

## 7. 有意改变时的声明协议

只有**作者明确要求/确认**才能改变强度或立场，并在 edit 中写：

```json
{
  "id": "p5s1",
  "revised": "……",
  "type": "register",
  "reason": "作者确认将预期表述改为承诺表述",
  "hedge_change": {"from_level": 2, "to_level": 0, "note": "作者邮件确认"},
  "semantic_changes": [
    {"aspect": "tense", "note": "已完成→将开展，作者确认"},
    {"aspect": "causal", "note": "相关→因果，作者提供了干预实验证据"}
  ]
}
```

`audit.py` 会把它记入 `hedge_changes` / `semantic_changes`，最终进入 `result.json`，
供第三方判断"这处该不该改"。未声明 = 违规。

## 8. 边界情况

- **引用句**：`As shown by Smith [12], X causes Y` —— `causes` 属于被引作者，不是本文主张；
  仍不得改，但强度判定以原句为准，不因"引用"而放宽。
- **方法句**：`Samples were incubated at 37 °C` 无强度问题，但数字/单位必须保住。
- **定义句**：`X is defined as ...` 属 0 级，不要加 `may`。
- **否定+限定叠加**：`may not significantly reduce`（2 + 否定 + 显著）——任何一个成分都不能丢。
- **比较句**：`higher than control` 不能改成 `higher than all other groups`（扩大比较范围）。
- **回译检查**：把改后句回译成原文语言，若出现原文没有的"导致/证明/所有/从未"，说明改坏了。
