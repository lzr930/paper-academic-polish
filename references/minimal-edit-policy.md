# 最小编辑政策（Minimal Edit Policy）

润色失败的两种典型方式：**该改的没改**（掩盖错误）和**不该改的乱改**（整段重写、
偷换主张）。本文件给出判定边界：什么算错误、什么算偏好、什么绝对不许动。

## 1. 判定顺序：错误 > 语域 > 风格

| 层级 | 例子 | 必须改？ |
|---|---|---|
| 硬错误 | 主谓不一致、时态错、冠词缺失、悬垂修饰、残句、标点误用、搭配错误 | 是 |
| 语域不符 | 口语（`a lot of`、`搞`）、宣传腔（`revolutionary`）、绝对化（`always` 无证据） | 是（按目标文体） |
| 术语不统一 | 同一概念三种写法、缩写未定义、跨节漂移 | 是（按术语表） |
| 冗余/长句 | 一句 60 词以上、嵌套从句导致歧义、重复限定 | 视是否影响理解 |
| 风格偏好 | 主动/被动、名词化/动词化、长短句节奏、"更地道"的同义替换 | **否** |

只有前三层 + 影响理解的冗余才允许改。第四层改了要能说清"改了什么歧义"，否则不改。

## 2. 最小编辑的三个操作

1. **外科式替换**：只替换错误词/短语，句子其余部分不动。
   - 原：`The results of the trial suggests that IF may improve accuracy.`
   - 改：`The results of the trial suggest that IF may improve accuracy.`
   - 只动 `suggests→suggest`；`may` 原样保留。

2. **局部重构**：长句切分或语序调整，但保留全部信息与限定。
   - 原：`Because the sample was small and the follow-up was short, the findings, which were obtained in a single centre, may not be generalizable.`
   - 改：`The sample was small and the follow-up was short. Moreover, the single-centre design limits generalizability.`
   - 注意：原句 `may not be generalizable`（等级 2）不能改成 `are not generalizable`（等级 0/断言）。

3. **删除冗余**：删空话，不删信息。
   - `It is worth noting that the proposed method has the characteristics of high accuracy.`
   - → `The proposed method is highly accurate.`（若"高"有数据支撑）或
     `The proposed method achieved 94.2% accuracy.`（保留具体数值）。

## 3. 明确禁止

| 禁止 | 原因 |
|---|---|
| 整句/整段同义改写 | 无法逐条复核；极易改变限定与因果 |
| 合并/拆分段落 | 破坏结构，图表/引用定位会错 |
| 把 `associated with` 改成 `causes` | 相关≠因果 |
| 把 `may` 改成 `will`、`suggest` 改成 `demonstrate` | 偷换主张强度 |
| 改数字/单位/百分比/CI/p 值 | 数据篡改 |
| 改 `[12]`、`(Smith, 2020)`、`Fig. 2`、`表 3` | 引用/指向错位 |
| 把"已完成"改成"将开展" | 事实性错误 |
| 添加原文没有的样本量、机制、文献、结论 | 编造 |
| 把中文第一人称 `我们` 一律改成 `本文` 而不看学科惯例 | 部分工科/社科接受"我们"；统一即可，不强改 |

## 4. 类型标签（`type`）判定

| type | 用于 | 典型信号 |
|---|---|---|
| `grammar` | 语法/句法 | 主谓一致、时态、单复数、冠词、介词、悬垂修饰、残句 |
| `usage` | 用词/搭配 | `comprises of`、`different from each other`、`provide a way for` |
| `register` | 语域/语气 | 口语、宣传词、第一人称、绝对化、礼貌语 |
| `terminology` | 术语统一 | 同义混用、缩写首现、跨节漂移、中英写法 |
| `clarity` | 长句/冗余 | 一句多主谓、重复限定、空洞元话语 |
| `translationese` | 直译腔 | `in order to`、`carry out the research on`、名物化堆叠 |
| `format` | 标点/格式 | 多余空格、中文标点误用、全半角、数字与单位间距 |
| `no-change` | 保留原句 | 无缺陷，或改动会破坏语义 |

一句有多个缺陷时取主导类型，`reason` 里并列说明，不要拆成多行。

## 5. 保留优先（keep-before-change）

遇到以下内容，默认原样保留；确需改动必须在 `reason` 说明"仅格式，未改内容"：

- 数字、单位、量纲、百分比、区间、p 值、样本量；
- 引用编号、作者-年份、`\cite{}`、`\ref{}`、脚注标记；
- 图表编号与指向（Fig./Table/图/表/式/章节号）；
- 公式、变量名、代码、`\begin{}` 环境；
- 专有名词、基因/蛋白/材料牌号、仪器型号；
- 条件与限定：`in vitro`、`under X`、`for n = 3`、`only if`、`unless`、`except`。

## 6. 三个自问（每句改完问一次）

1. 这句改完后，作者的主张**强度**变了吗？（强了/弱了都要还原或声明）
2. 这句改完后，读者能拿到的**信息量**变了吗？（少了→补回；多了→删掉新增）
3. 如果把改后句回译成原文语言，还是同一句话吗？（不是→改过头了）
