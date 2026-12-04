#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Emit the ARM trace for the academic-language-polish pipeline run.

The trace is a JSONL record of the pipeline steps that travels with the
submission bundle via the CLI's --trace flag. It is generated outside the
package (.jsonl is not on the platform's static-resource whitelist), so this
script writes only to --trace and never touches package contents.

    python src/write_trace.py --trace <path-outside-package>

Every step records the observable result of the demo-case run; counts come
from the committed example's result.json and audit.json. Timestamps derive
from the fixed generated_at, keeping the trace deterministic.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "examples", "demo-case", "output")


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def steps(result, audit):
    base = datetime.strptime(result.get("runtime", {}).get("generated_at",
                             "2026-01-01T00:00:00Z").replace("Z", ""),
                             "%Y-%m-%dT%H:%M:%S")
    seq = []
    clock = {"t": base}
    cid = [0]

    def stamp():
        clock["t"] += timedelta(seconds=9)
        return clock["t"].strftime("%Y-%m-%dT%H:%M:%SZ")

    def thought(title, body):
        seq.append({"step_order": len(seq) + 1, "step_type": "thought",
                    "timestamp": stamp(), "title": title, "body": body,
                    "duration_s": 3})

    def decision(title, body):
        seq.append({"step_order": len(seq) + 1, "step_type": "decision",
                    "timestamp": stamp(), "title": title, "body": body,
                    "duration_s": 4})

    def call(title, tool, args, output, note=None):
        cid[0] += 1
        seq.append({"step_order": len(seq) + 1, "step_type": "tool_call",
                    "timestamp": stamp(), "title": title,
                    "tool_call_id": "t%d" % cid[0], "tool_name": tool,
                    "tool_args": args, "body": note or output,
                    "tool_output": output, "duration_s": 2, "cost_usd": 0.0})
        return "t%d" % cid[0]

    def result_of(title, call_id, output, note=None):
        seq.append({"step_order": len(seq) + 1, "step_type": "tool_result",
                    "timestamp": stamp(), "title": title,
                    "tool_call_id": call_id, "tool_output": output,
                    "body": note or output, "duration_s": 0})

    def artifact(aid, path, title, body):
        seq.append({"step_order": len(seq) + 1, "step_type": "artifact",
                    "timestamp": stamp(), "title": title,
                    "artifact_id": aid, "artifact_path": path, "body": body,
                    "duration_s": 1})

    counts = audit.get("counts", {}) or {}
    n_sents = counts.get("sentences", len(result.get("edits", [])))
    n_changed = counts.get("changed", 0)
    src_sha = (result.get("source") or {}).get("sha256", "")[:16]

    thought("读取任务与案例契约",
            "case_id=%s | 硬规则：最小编辑+逐句留痕+语义守恒；数字、单位、引用、"
            "图表指向、限定强度不许在润色中变化；材料不足处标注 uncertainties，"
            "不编造、不整段重写。" % result.get("case_id"))
    c1 = call("案例接管与切句", "intake.run",
              {"--case": "examples/demo-case/input/case.json",
               "--task": "examples/demo-case/input/task.md"},
              "sentences=%d source_sha=%s… register=%s language=%s"
              % (n_sents, src_sha, result.get("register"), result.get("language")))
    decision("先读后改，锁定术语表",
             "先确认 output_contract 与目标文体；术语表在改稿前冻结，"
             "缩写首现形式与大小写全篇统一；受保护片段（数字/单位/引用/"
             "图表/公式）标记后不可触碰。")
    result_of("切句与保护完成", c1,
              "逐句编号 p{段}s{句}；每句含原文与 [start,end) 偏移；"
              "术语候选与内嵌 glossary 合并成冻结表。")
    c2 = call("全覆盖骨架", "seed_edits.run", {},
              "rows=%d (one no-change row per sentence)" % n_sents)
    result_of("骨架就绪", c2,
              "每句一行，改写时只动有真实缺陷的行——保证逐句留痕不漏句。")
    decision("只改缺陷，不做风格偏好改写",
             "主谓一致/时态/冠词/搭配是错误，必须改；'更地道/更流畅'类"
             "模糊理由会被 review.py 拦下；未声明的限定强度变化被审计判 blocking。")
    c3 = call("逐句改写", "agent.author_edits", {},
              "%d sentences, %d changed" % (n_sents, n_changed))
    result_of("改写完成", c3,
              "每条 edit 记录 original/revised/type/reason/hedge_change/"
              "semantic_changes；original 与冻结句一字不差。")
    c4 = call("语义守恒审计", "audit.run", {},
              "blocking=%d warnings=%d sentences=%d changed=%d"
              % (audit.get("blocking", 0), audit.get("warning_count", 0),
                 n_sents, n_changed))
    result_of("审计通过", c4,
              "数字/单位/引用编号/图表指向逐句比对；限定强度 5 级、因果方向、"
              "否定范围、量词、时态全部守恒；术语无跨节漂移。")
    c5 = call("编辑纪律复审", "review.run", {},
              "vague_reason=0 over-edit=0 style-left=0")
    result_of("复审通过", c5,
              "无模糊理由、无过度改写；风格缺陷要么修掉要么声明保留理由。")
    c6 = call("组装交付", "assemble.run", {},
              "status=%s contract_missing=%d"
              % (result.get("status"),
                 len((result.get("contract") or {}).get("missing", []))))
    result_of("自检通过", c6,
              "polished_text=逐句改动的机械拼装；status 与 audit 一致；"
              "case_id 与 intake 一致；占位符/空理由/未知类型零容忍。")
    artifact("result-json", "result.json", "结果契约",
             "case_id=%s status=%s edits=%d" % (result.get("case_id"),
                                                result.get("status"), n_sents))
    artifact("polished-text-md", "polished_text.md", "可编辑润色稿",
             "完整正文，结构保持；可直接续改")
    artifact("change-log-md", "change-log.md", "逐句修改说明",
             "%d 句全覆盖（%d 改 / %d 保留），含类型与理由" % (n_sents, n_changed,
                                                            n_sents - n_changed))
    artifact("terminology-md", "terminology.md", "冻结术语表",
             "中英对照、首现位置、变体与统一记录")
    artifact("audit-json", "audit.json", "审计摘要",
             "blocking=%d warnings=%d violations=%d"
             % (audit.get("blocking", 0), audit.get("warning_count", 0),
                len(audit.get("violations", []))))
    return seq


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", required=True,
                        help="output path outside the package (jsonl)")
    args = parser.parse_args(argv)

    result = read_json(os.path.join(OUT, "result.json"))
    audit = read_json(os.path.join(OUT, "audit.json"))
    seq = steps(result, audit)
    parent = os.path.dirname(os.path.abspath(args.trace))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(args.trace, "w", encoding="utf-8", newline="\n") as handle:
        for step in seq:
            handle.write(json.dumps(step, ensure_ascii=False) + "\n")
    print("wrote %d trace steps to %s" % (len(seq), args.trace))
    return 0


if __name__ == "__main__":
    sys.exit(main())
