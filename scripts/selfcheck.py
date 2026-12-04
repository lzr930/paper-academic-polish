#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 6 — self-check gate.

Verifies that the deliverable is internally consistent before it is handed in:

  * result.json parses and carries every contract field
  * one edit per sentence, ids match, spans match the frozen source
  * polished_text is exactly the concatenation of the logged revised sentences
  * status agrees with the audit (no silent "success" over blocking findings)
  * no placeholders, empty reasons, or unknown edit types

Usage:
    python3 scripts/selfcheck.py [--work /app/work] [--output /app/output]

Exit 0 = ready, 1 = problems (listed on stderr).
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polishlib as pl  # noqa: E402

TYPES = {"grammar", "usage", "register", "terminology", "clarity", "format",
         "translationese", "no-change"}
PLACEHOLDER = re.compile(r"<[^>\n]{2,40}>|\bTODO\b|\bTBD\b|\bFIXME\b")


def fail(problems, message):
    problems.append(message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args()

    problems = []
    result_path = os.path.join(args.output, "result.json")
    if not os.path.exists(result_path):
        fail(problems, "result.json missing at %s" % result_path)
        print("\n".join("FAIL: " + p for p in problems))
        return 1
    try:
        result = pl.read_json(result_path)
    except ValueError as exc:
        fail(problems, "result.json is not valid JSON: %s" % exc)
        result = None

    if result is None:
        print("\n".join("FAIL: " + p for p in problems))
        return 1

    required_core = ["case_id", "status", "polished_text", "edits", "terminology",
                     "hedge_changes", "uncertainties"]
    for key in required_core:
        if key not in result:
            fail(problems, "result.json lacks required key %r" % key)
    if result.get("status") not in ("success", "partial", "unable"):
        fail(problems, "status must be success|partial|unable, got %r" % result.get("status"))
    if not str(result.get("case_id", "")).strip():
        fail(problems, "case_id is empty")

    contract = result.get("contract") or {}
    for field in contract.get("required") or []:
        if field not in result:
            fail(problems, "contract field %r absent from result.json" % field)
        elif result[field] is None and field not in ("status_reason",):
            fail(problems, "contract field %r is null" % field)

    intake = pl.read_json(os.path.join(args.work, "intake.json"), {}) or {}
    if intake.get("case_id") and result.get("case_id") != intake["case_id"]:
        fail(problems, "case_id %r does not match intake %r"
             % (result.get("case_id"), intake["case_id"]))

    sentences = pl.read_jsonl(os.path.join(args.work, "sentences.jsonl"))
    document = pl.read_json(os.path.join(args.work, "document.json"), []) or []
    if not sentences:
        fail(problems, "sentences.jsonl missing; cannot verify coverage")

    edits = result.get("edits") or []
    if sentences and len(edits) != len(sentences):
        fail(problems, "edits count %d != sentences %d" % (len(edits), len(sentences)))

    by_id = {}
    for edit in edits:
        sid = edit.get("location")
        if not sid:
            fail(problems, "an edit has no location")
            continue
        if sid in by_id:
            fail(problems, "duplicate edit location %s" % sid)
        by_id[sid] = edit
        etype = edit.get("type")
        if etype not in TYPES:
            fail(problems, "%s: unknown type %r" % (sid, etype))
        if not str(edit.get("reason", "")).strip():
            fail(problems, "%s: empty reason" % sid)
        if PLACEHOLDER.search(str(edit.get("revised", ""))):
            fail(problems, "%s: placeholder left in revised text" % sid)
        if not str(edit.get("revised", "")).strip():
            fail(problems, "%s: empty revised text" % sid)

    if sentences:
        known = {row["id"] for row in sentences}
        for missing in sorted(known - set(by_id)):
            fail(problems, "no edit for sentence %s" % missing)
        for extra in sorted(set(by_id) - known):
            fail(problems, "edit for unknown sentence %s" % extra)
        for row in sentences:
            edit = by_id.get(row["id"])
            if edit and edit.get("original") != row["original"]:
                fail(problems, "%s: original does not match frozen source" % row["id"])
            if edit and list(edit.get("source_span") or []) != [row.get("start"), row.get("end")]:
                fail(problems, "%s: source_span mismatch" % row["id"])

    # reconstruct polished text exactly
    if sentences and by_id:
        chunks = []
        if document:
            order = [sid for paragraph in document for sid in paragraph.get("sentence_ids") or []]
            sentence_map = {row["id"]: row for row in sentences}
            for paragraph in document:
                for sid in paragraph.get("sentence_ids") or []:
                    row = sentence_map.get(sid)
                    if not row:
                        continue
                    chunks.append(str(by_id.get(sid, {}).get("revised", row["original"])))
                    chunks.append(row.get("sep", ""))
                chunks.append(paragraph.get("sep", ""))
        else:
            for row in sentences:
                chunks.append(str(by_id.get(row["id"], {}).get("revised", row["original"])))
                chunks.append(row.get("sep", ""))
        expected = "".join(chunks)
        if expected != result.get("polished_text"):
            fail(problems, "polished_text is not the exact concatenation of the logged edits")

    # status vs audit
    audit = result.get("audit") or {}
    blocking = int(audit.get("blocking") or 0)
    if result.get("status") == "success" and blocking:
        fail(problems, "status=success but audit reports %d blocking findings" % blocking)
    if result.get("status") == "success" and not audit.get("pass"):
        fail(problems, "status=success but audit.pass is false")
    if result.get("status") == "success" and not result.get("audit", {}).get("counts", {}).get("sentences"):
        fail(problems, "status=success but audit has no sentence counts")
    changed = sum(1 for e in edits if e.get("type") != "no-change")
    if result.get("status") == "success" and changed == 0 and len(edits) > 2:
        fail(problems, "status=success but no sentence was changed")

    for name in ("polished_text.md", "change-log.md", "terminology.md", "changes.diff", "audit.json"):
        if not os.path.exists(os.path.join(args.output, name)):
            fail(problems, "missing deliverable %s" % name)

    if problems:
        print("SELFCHECK FAILED: %d problem(s)" % len(problems))
        for problem in problems:
            print("  - " + problem)
        return 1

    print(json.dumps({
        "ok": True,
        "status": result.get("status"),
        "sentences": len(edits),
        "changed": sum(1 for e in edits if e.get("type") != "no-change"),
        "audit_blocking": blocking,
        "audit_warnings": audit.get("warnings", 0),
        "contract_missing": contract.get("missing", []),
        "output": os.path.abspath(args.output),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
