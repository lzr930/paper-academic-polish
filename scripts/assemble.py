#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 5 — assemble the deliverable.

Rebuilds the polished text mechanically from edits.jsonl (so the shipped text
is exactly the sum of the logged edits), merges the conservation audit, fills
the case's output_contract, and writes:

    <output>/result.json          contract-shaped structured result
    <output>/polished_text.md     editable polished manuscript
    <output>/change-log.md        sentence-level original/revised log
    <output>/terminology.md       frozen terminology table
    <output>/changes.diff         unified diff of source vs polished text
    <output>/audit.json           full audit record
    <output>/README.md            what is here and what is unresolved

Usage:
    python3 scripts/assemble.py [--work /app/work] [--output /app/output]
"""

import argparse
import difflib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polishlib as pl  # noqa: E402

ALIASES = {
    "polished_text": ["polished_text", "revised_text", "final_text", "edited_text",
                      "output_text", "polished", "text", "result_text", "final_version",
                      "output_document", "revised_manuscript",
                      "润色后文本", "润色文本", "修改后文本", "正文"],
    "edits": ["edits", "changes", "change_log", "modifications", "revisions", "edit_list",
              "sentence_changes", "revision_log", "change_records",
              "修改记录", "修改清单", "逐句修改", "改动记录"],
    "terminology": ["terminology", "terms", "glossary", "term_table", "terminology_table",
                    "glossary_table", "术语表", "术语"],
    "hedge_changes": ["hedge_changes", "strength_changes", "claim_changes",
                      "claim_strength_changes", "限定变化", "强度变化"],
    "semantic_changes": ["semantic_changes", "meaning_changes", "语义变化"],
    "uncertainties": ["uncertainties", "uncertainty", "caveats", "notes", "warnings",
                      "open_questions", "open_items", "limitations",
                      "不确定项", "存疑", "待确认"],
    "status_reason": ["status_reason", "reason", "summary", "overview", "状态说明", "说明"],
    "register": ["register", "genre", "register_type", "文体"],
    "language": ["language", "lang", "语言"],
}


def run_audit(work):
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit.py")
    try:
        proc = subprocess.run([sys.executable, script, "--work", work],
                              capture_output=True, text=True, timeout=120)
        if proc.returncode not in (0, 1):
            sys.stderr.write(proc.stderr[-2000:])
    except (OSError, subprocess.SubprocessError) as exc:
        sys.stderr.write("audit subprocess failed: %s\n" % exc)
    return pl.read_json(os.path.join(work, "audit.json"), None)


def load_inputs(work):
    intake = pl.read_json(os.path.join(work, "intake.json"), {}) or {}
    sentences = pl.read_jsonl(os.path.join(work, "sentences.jsonl"))
    edits = pl.load_edits(work)
    document = pl.read_json(os.path.join(work, "document.json"), []) or []
    terms_raw = pl.read_json(os.path.join(work, "terms.json"), None)
    terms = pl.normalize_terms(terms_raw) if terms_raw is not None else None
    return intake, sentences, edits, document, terms


def auto_terms(work, sentences):
    candidates = pl.read_json(os.path.join(work, "terms_candidates.json"), {}) or {}
    entries = []
    for item in (candidates.get("candidates") or [])[:20]:
        surface = item.get("surface", "").strip()
        if not surface:
            continue
        entries.append({
            "term": surface,
            "final": surface,
            "en": item.get("en", ""),
            "zh": item.get("zh", ""),
            "first_at": "",
            "variants": [],
            "unified": False,
            "auto": True,
            "note": "auto-extracted candidate; not human-confirmed",
        })
    return {"terms": entries, "auto": True,
            "note": "terms.json missing; auto-extracted candidates only, unified=false"}


def build_text(document, revised_by_id, sentences_by_id):
    if document:
        chunks = []
        for paragraph in document:
            for sid in paragraph.get("sentence_ids") or []:
                row = sentences_by_id.get(sid)
                if not row:
                    continue
                revised = revised_by_id.get(sid, row["original"])
                chunks.append(revised)
                chunks.append(row.get("sep", ""))
            chunks.append(paragraph.get("sep", ""))
        return "".join(chunks)
    return "".join(revised_by_id.get(row["id"], row["original"]) + row.get("sep", "")
                   for row in sentences_by_id.values())


def table_cell(text, limit=240):
    text = pl.display_ws(text).replace("|", "\\|")
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def build_change_log(edits):
    lines = [
        "# 修改记录 / Change log",
        "",
        "> 逐句对照。`loc` 为句子编号（段-句），`source_span` 为原文偏移；"
        "完整字段见 `result.json`。",
        "",
        "| loc | type | original | revised | reason |",
        "|---|---|---|---|---|",
    ]
    for edit in edits:
        lines.append("| {loc} | {type} | {orig} | {rev} | {reason} |".format(
            loc=edit["location"],
            type=edit["type"],
            orig=table_cell(edit["original"]),
            rev=table_cell(edit["revised"]),
            reason=table_cell(edit["reason"], 160),
        ))
    return "\n".join(lines) + "\n"


def build_terminology_md(terminology):
    lines = [
        "# 术语表 / Terminology table",
        "",
        "> 冻结写法优先：后续所有句子使用 `final` 列形式。",
        "",
        "| term | final | en | zh | first_at | unified | note |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in terminology:
        lines.append("| {t} | {f} | {en} | {zh} | {at} | {u} | {n} |".format(
            t=table_cell(item.get("term", ""), 60),
            f=table_cell(item.get("final", ""), 60),
            en=table_cell(item.get("en", ""), 40),
            zh=table_cell(item.get("zh", ""), 40),
            at=table_cell(item.get("first_at", ""), 20),
            u="yes" if item.get("unified") else "no",
            n=table_cell(item.get("note", ""), 80),
        ))
    return "\n".join(lines) + "\n"


def contract_fill(result, contract_fields, contract_raw):
    present, missing = [], []
    for field in contract_fields:
        if field in result and result[field] is not None:
            present.append(field)
            continue
        filled = False
        for core, names in ALIASES.items():
            if field in names and core in result:
                result[field] = result[core]
                filled = True
                break
        if filled:
            present.append(field)
        else:
            result[field] = None
            missing.append(field)
    return {
        "required": contract_fields,
        "present": present,
        "missing": missing,
        "raw": contract_raw,
        "note": "every required field is present at the top level of result.json",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--output", default="/app/output")
    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)
    intake, sentences, edits, document, terms = load_inputs(args.work)

    if not intake:
        sys.stderr.write("assemble: intake.json missing; run intake.py first\n")
        return 2
    if not sentences:
        sys.stderr.write("assemble: sentences.jsonl missing; run intake.py first\n")
        return 2

    sentences_by_id = {}
    order = []
    for row in sentences:
        sentences_by_id[row["id"]] = row
        order.append(row["id"])

    edit_by_id = {}
    duplicate = set()
    for edit in edits:
        sid = pl.normalize_id(edit.get("id") or edit.get("sentence_id") or "")
        if sid in edit_by_id:
            duplicate.add(sid)
        edit["id"] = sid
        edit_by_id[sid] = edit

    revised_by_id = {}
    for sid in order:
        row = sentences_by_id[sid]
        edit = edit_by_id.get(sid) or {}
        revised = edit.get("revised")
        if not isinstance(revised, str) or not revised.strip():
            revised = row["original"]
        revised_by_id[sid] = revised

    polished = build_text(document, revised_by_id, sentences_by_id)
    original = pl.read_text(os.path.join(args.work, "source.txt"))[0] if os.path.exists(
        os.path.join(args.work, "source.txt")) else "".join(
            row["original"] + row.get("sep", "") for row in sentences)

    audit = run_audit(args.work) or {
        "ok": False, "blocking": 1, "warning_count": 0,
        "violations": [{"type": "audit-unavailable", "severity": "high",
                        "detail": "audit did not produce audit.json"}],
        "warnings": [], "accepted_changes": [],
        "counts": {"sentences": len(order), "edits": len(edits)},
    }

    if terms is None:
        terms = auto_terms(args.work, sentences)
        terms_auto = True
    else:
        terms_auto = False
    terminology = terms.get("terms", []) if isinstance(terms, dict) else []

    # ---- status ---------------------------------------------------------
    changed_count = sum(
        1 for sid in order
        if not pl.same_text(revised_by_id.get(sid, ""), sentences_by_id[sid]["original"])
    )
    missing_contract = []
    if not intake.get("ok", False):
        status = "unable"
        status_reason = "intake failed: %s" % intake.get("error", "no usable source text")
    elif not edits:
        status = "unable"
        status_reason = "no edits.jsonl: the polishing pass produced no sentence-level edits"
    else:
        blocking = int(audit.get("blocking", 0))
        contract_fields = (intake.get("contract") or {}).get("fields") or []
        # contract is checked after filling; provisional
        if blocking:
            types = sorted({v.get("type", "?") for v in audit.get("violations", [])
                            if v.get("severity") == "high"})
            status = "partial"
            status_reason = "%d blocking conservation finding(s): %s; see audit.violations" % (
                blocking, ", ".join(types[:6]))
        elif changed_count == 0 and len(order) > 2:
            status = "partial"
            status_reason = ("no sentence was changed; if the source was already clean, "
                             "record that judgement in uncertainties")
        else:
            status = "success"
            status_reason = ("all %d sentences covered (%d changed); conservation audit passed "
                             "with 0 blocking findings" % (len(order), changed_count))

    # ---- edits / changes ------------------------------------------------
    edit_rows = []
    hedge_changes = []
    semantic_changes = []
    for sid in order:
        row = sentences_by_id[sid]
        edit = edit_by_id.get(sid) or {}
        revised = revised_by_id[sid]
        unchanged = pl.same_text(revised, row["original"])
        etype = pl.normalize_type(edit.get("type") or ("no-change" if unchanged else ""))
        if unchanged:
            etype = "no-change"
        edit_reason = str(edit.get("reason") or "").strip()
        if not edit_reason and unchanged:
            edit_reason = "No language defect found; kept unchanged under the minimal-edit policy."
        item = {
            "location": sid,
            "source_span": [row.get("start", 0), row.get("end", 0)],
            "original": row["original"],
            "revised": revised,
            "type": etype or "other",
            "reason": edit_reason,
        }
        if isinstance(edit.get("hedge_change"), dict):
            hc = edit["hedge_change"]
            item["hedge_change"] = hc
            hedge_changes.append({
                "location": sid,
                "from_level": hc.get("from_level", hc.get("from")),
                "to_level": hc.get("to_level", hc.get("to")),
                "note": hc.get("note", ""),
            })
        if edit.get("semantic_changes"):
            item["semantic_changes"] = edit["semantic_changes"]
            for change in edit["semantic_changes"]:
                if isinstance(change, dict):
                    semantic_changes.append({
                        "location": sid,
                        "aspect": change.get("aspect", ""),
                        "note": change.get("note", ""),
                    })
        edit_rows.append(item)

    for accepted in audit.get("accepted_changes") or []:
        if accepted.get("aspect") == "hedge":
            if not any(h["location"] == accepted.get("sentence_id") for h in hedge_changes):
                hedge_changes.append({
                    "location": accepted.get("sentence_id", ""),
                    "from_level": accepted.get("from_level"),
                    "to_level": accepted.get("to_level"),
                    "note": accepted.get("note", ""),
                })

    # ---- uncertainties --------------------------------------------------
    uncertainties = []
    for warning in intake.get("warnings") or []:
        uncertainties.append(warning)
    if terms_auto:
        uncertainties.append(
            "terms.json was not authored; the terminology table is auto-extracted and not confirmed.")
    if intake.get("register") == "unknown":
        uncertainties.append("Target register was not stated; treated as a journal manuscript.")
    for term in terminology:
        if isinstance(term, dict) and term.get("unified") is False and term.get("note"):
            uncertainties.append("Terminology conflict: %s" % term.get("note"))
        if isinstance(term, dict) and term.get("auto"):
            uncertainties.append("Unconfirmed term candidate: %s" % term.get("term"))
    for violation in (audit.get("violations") or [])[:8]:
        if violation.get("severity") == "high":
            uncertainties.append("Unresolved %s at %s: %s" % (
                violation.get("type"), violation.get("sentence_id", "?"),
                violation.get("detail", "")))
    for warning in (audit.get("warnings") or [])[:5]:
        uncertainties.append("%s: %s" % (warning.get("type"), warning.get("detail")))
    if not uncertainties:
        uncertainties.append("None identified; the conservation audit reported no blocking findings.")
    # de-duplicate while preserving order
    seen = set()
    uncertainties = [u for u in uncertainties if not (u in seen or seen.add(u))]

    result = {
        "case_id": intake.get("case_id", "unknown"),
        "input_id": (intake.get("text_sha256") or "")[:16],
        "status": status,
        "status_reason": status_reason,
        "register": intake.get("register", "unknown"),
        "language": intake.get("language", "unknown"),
        "source": {
            "file": intake.get("case_path", ""),
            "sources": intake.get("sources", []),
            "chars": intake.get("chars", 0),
            "sha256": intake.get("text_sha256", ""),
        },
        "polished_text": polished,
        "edits": edit_rows,
        "terminology": terminology,
        "hedge_changes": hedge_changes,
        "semantic_changes": semantic_changes,
        "uncertainties": uncertainties,
        "audit": {
            "pass": bool(audit.get("ok")),
            "blocking": audit.get("blocking", 0),
            "warnings": audit.get("warning_count", 0),
            "counts": audit.get("counts", {}),
            "violations": audit.get("violations", []),
        },
        "runtime": {
            "skill": pl.SKILL_NAME,
            "version": pl.VERSION,
            "generated_at": pl.utc_now(),
            "work_dir": args.work,
        },
    }

    contract_fields = (intake.get("contract") or {}).get("fields") or []
    contract_raw = (intake.get("contract") or {}).get("raw")
    if not contract_fields:
        contract_fields = ["case_id", "status", "polished_text", "edits",
                           "terminology", "hedge_changes", "uncertainties"]
    contract = contract_fill(result, contract_fields, contract_raw)
    result["contract"] = contract
    if contract["missing"] and status == "success":
        result["status"] = "partial"
        result["status_reason"] = "contract fields missing: %s" % ", ".join(contract["missing"])
    elif contract["missing"]:
        result["status_reason"] += "; contract fields missing: %s" % ", ".join(contract["missing"])

    # ---- write ----------------------------------------------------------
    pl.write_json(os.path.join(args.output, "result.json"), result)
    pl.write_text(os.path.join(args.output, "polished_text.md"),
                  "# Polished text\n\n" + polished + "\n")
    pl.write_text(os.path.join(args.output, "change-log.md"), build_change_log(edit_rows))
    pl.write_text(os.path.join(args.output, "terminology.md"), build_terminology_md(terminology))
    pl.write_text(os.path.join(args.output, "audit.json"),
                  json.dumps(audit, ensure_ascii=False, indent=2) + "\n")

    diff = difflib.unified_diff(
        original.splitlines(keepends=True),
        polished.splitlines(keepends=True),
        fromfile="source", tofile="polished", n=1)
    pl.write_text(os.path.join(args.output, "changes.diff"), "".join(diff))

    changed = sum(1 for item in edit_rows if item["type"] != "no-change")
    pl.write_text(os.path.join(args.output, "README.md"), "\n".join([
        "# Deliverable — %s" % result["case_id"],
        "",
        "- status: **%s** — %s" % (result["status"], result["status_reason"]),
        "- register: %s · language: %s" % (result["register"], result["language"]),
        "- sentences: %d (changed: %d) · audit blocking: %s · warnings: %s"
        % (len(edit_rows), changed, result["audit"]["blocking"], result["audit"]["warnings"]),
        "- files: result.json (contract), polished_text.md, change-log.md, "
        "terminology.md, changes.diff, audit.json",
        "",
        "Edit `polished_text.md` directly for manual revision; `result.json` remains the "
        "structured record of every sentence.",
        "",
    ]) + "\n")

    print(json.dumps({
        "ok": True,
        "status": result["status"],
        "status_reason": result["status_reason"],
        "output": args.output,
        "files": ["result.json", "polished_text.md", "change-log.md",
                  "terminology.md", "changes.diff", "audit.json", "README.md"],
        "contract_missing": contract["missing"],
        "audit_blocking": result["audit"]["blocking"],
        "next": "run selfcheck.py",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
