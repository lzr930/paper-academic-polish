#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-test suite for the academic-language-polish skill.

All fixtures are synthetic texts authored for this test suite; none of them is an
official evaluation case or a prepared answer.

Run:
    python3 tests/run_tests.py

Checks:
  1. every synthetic fixture polishes to status=success with 0 blocking findings
  2. seeded defects are caught (numbers, citations, claim strength, terminology,
     completed-vs-future stance, math)
  3. a declared change with a note is accepted instead of flagged
  4. intake is deterministic
  5. an empty case fails honestly instead of inventing text
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

sys.path.insert(0, SCRIPTS)
import polishlib as pl  # noqa: E402

PY = sys.executable
RESULTS = []


def run(script, *args):
    proc = subprocess.run([PY, os.path.join(SCRIPTS, script)] + list(args),
                          capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return proc


def check(name, condition, detail=""):
    RESULTS.append({"name": name, "ok": bool(condition), "detail": detail})
    mark = "PASS" if condition else "FAIL"
    print("[%s] %s%s" % (mark, name, (" — " + detail) if (detail and not condition) else ""))


def load_case(fixture):
    base = os.path.join(FIXTURES, fixture)
    with open(os.path.join(base, "case.json"), encoding="utf-8") as fh:
        case = json.load(fh)
    return base, case



def write_terms(work, case):
    """Freeze the terminology table from the case's embedded glossary."""
    glossary = case.get("glossary") or {"terms": []}
    pl.write_json(os.path.join(work, "terms.json"), glossary)

def intake(fixture, work):
    base, case = load_case(fixture)
    proc = run("intake.py", "--case", os.path.join(base, "case.json"),
               "--task", os.path.join(base, "task.md"), "--work", work)
    return proc


def load_edits(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_edits(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def audit_types(work):
    proc = run("audit.py", "--work", work)
    data = pl.read_json(os.path.join(work, "audit.json"), {}) or {}
    return data, proc


def mutate(rows, sentence_id, replacements):
    out = []
    hit = False
    for row in rows:
        row = dict(row)
        if row.get("id") == sentence_id:
            for old, new in replacements:
                if old in row.get("revised", ""):
                    row["revised"] = row["revised"].replace(old, new)
                    hit = True
        out.append(row)
    return out, hit


def standard_case(fixture, tmp):
    work = os.path.join(tmp, fixture)
    os.makedirs(work, exist_ok=True)
    proc = intake(fixture, work)
    check("intake:%s" % fixture, proc.returncode == 0, proc.stderr[-300:])
    base, case = load_case(fixture)
    shutil.copyfile(os.path.join(base, "good.edits.txt"), os.path.join(work, "edits.jsonl"))
    write_terms(work, case)
    audit, _ = audit_types(work)
    check("audit-clean:%s" % fixture, audit.get("ok") is True and audit.get("blocking") == 0,
          json.dumps([v["type"] for v in audit.get("violations", [])], ensure_ascii=False))
    assembled = run("assemble.py", "--work", work, "--output", os.path.join(work, "output"))
    check("assemble:%s" % fixture, assembled.returncode == 0, assembled.stderr[-300:])
    result = pl.read_json(os.path.join(work, "output", "result.json"), {}) or {}
    check("status:%s" % fixture, result.get("status") == "success", str(result.get("status_reason")))
    checked = run("selfcheck.py", "--work", work, "--output", os.path.join(work, "output"))
    check("selfcheck:%s" % fixture, checked.returncode == 0, checked.stdout[-400:])
    required = [f for f in (result.get("contract") or {}).get("required") or []]
    check("contract:%s" % fixture, all(f in result for f in required),
          str([f for f in required if f not in result]))
    return work, result


def adversarial():
    tmp = tempfile.mkdtemp(prefix="polish-adv-")

    # A: number + citation + claim strength
    work = os.path.join(tmp, "a")
    os.makedirs(work)
    intake("case-a-abstract", work)
    base, case = load_case("case-a-abstract")
    rows = load_edits(os.path.join(base, "good.edits.txt"))
    bad, hit = mutate(rows, "p1s5", [("4.2", "4.5"), ("[12]", "[13]"),
                                      ("may improve", "demonstrates")])
    check("mutate-a", hit)
    write_edits(os.path.join(work, "edits.jsonl"), bad)
    write_terms(work, case)
    audit, _ = audit_types(work)
    types = {v["type"] for v in audit.get("violations", [])}
    check("catch:number", "number-changed" in types, str(sorted(types)))
    check("catch:citation", "citation-changed" in types, str(sorted(types)))
    check("catch:hedge", "hedge-strength" in types, str(sorted(types)))

    # B: terminology drift
    work = os.path.join(tmp, "b")
    os.makedirs(work)
    intake("case-b-terminology", work)
    base, case = load_case("case-b-terminology")
    rows = load_edits(os.path.join(base, "good.edits.txt"))
    bad, hit = mutate(rows, "p4s2", [("该卷积神经网络", "该卷积网")])
    check("mutate-b", hit)
    write_edits(os.path.join(work, "edits.jsonl"), bad)
    write_terms(work, case)
    audit, _ = audit_types(work)
    types = {v["type"] for v in audit.get("violations", [])}
    check("catch:terminology", "terminology-drift" in types, str(sorted(types)))

    # C: hedge upgrade and completed -> future
    work = os.path.join(tmp, "c")
    os.makedirs(work)
    intake("case-c-translationese", work)
    base, case = load_case("case-c-translationese")
    rows = load_edits(os.path.join(base, "good.edits.txt"))
    bad, hit = mutate(rows, "p1s4", [("is expected to provide", "will provide")])
    check("mutate-c-hedge", hit)
    write_edits(os.path.join(work, "edits.jsonl"), bad)
    write_terms(work, case)
    audit, _ = audit_types(work)
    types = {v["type"] for v in audit.get("violations", [])}
    check("catch:hedge-upgrade", "hedge-strength" in types, str(sorted(types)))

    bad2, hit2 = mutate(rows, "p1s3", [("have been completed", "will be completed")])
    check("mutate-c-tense", hit2)
    write_edits(os.path.join(work, "edits.jsonl"), bad2)
    audit, _ = audit_types(work)
    types = {v["type"] for v in audit.get("violations", [])}
    check("catch:tense", "tense-shift" in types, str(sorted(types)))

    # declared change is accepted
    declared, _ = mutate(rows, "p1s4", [("is expected to provide", "will provide")])
    for row in declared:
        if row["id"] == "p1s4":
            row["hedge_change"] = {"from_level": 2, "to_level": 0,
                                   "note": "申委会要求明确承诺，已人工确认升级为 will"}
    write_edits(os.path.join(work, "edits.jsonl"), declared)
    audit, _ = audit_types(work)
    hedge_for_s4 = [v for v in audit.get("violations", [])
                    if v.get("sentence_id") == "p1s4" and v.get("type") == "hedge-strength"]
    check("declared:hedge-accepted", not hedge_for_s4, str(hedge_for_s4))

    # math block mutation
    work = os.path.join(tmp, "d")
    os.makedirs(work)
    case = {
        "case_id": "synthetic-d-math",
        "text": "We minimize $E = mc^2$ over x. The reported error is 3.5% [4].\n\n"
                "$$\\int_0^1 f(x)\\,dx = 1$$",
        "output_contract": ["polished_text", "edits"],
    }
    case_path = os.path.join(work, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    proc = run("intake.py", "--case", case_path, "--work", work)
    check("intake:math", proc.returncode == 0, proc.stderr[-200:])
    sent = pl.read_jsonl(os.path.join(work, "sentences.jsonl"))
    block = [s for s in sent if s["kind"] == "block"]
    check("math:block-detected", len(block) >= 1, str([s["kind"] for s in sent]))
    edits = [{"id": s["id"], "revised": s["original"], "type": "no-change",
              "reason": "保留公式与数据。"} for s in sent]
    for row in edits:
        if row["id"] == "p1s1":
            row["revised"] = "We minimize $E = mc^3$ over x."
            row["type"] = "clarity"
            row["reason"] = "测试改公式"
        if row["id"] == "p2s1":
            row["revised"] = "$$\\int_0^1 g(x)\\,dx = 1$$"
            row["type"] = "clarity"
            row["reason"] = "测试改块"
    write_edits(os.path.join(work, "edits.jsonl"), edits)
    audit, _ = audit_types(work)
    types = {v["type"] for v in audit.get("violations", [])}
    check("catch:math", "math-changed" in types, str(sorted(types)))
    check("catch:block", "protected-block-modified" in types, str(sorted(types)))

    shutil.rmtree(tmp, ignore_errors=True)


def determinism():
    tmp = tempfile.mkdtemp(prefix="polish-det-")
    base, case = load_case("case-a-abstract")
    outs = []
    for i in range(2):
        work = os.path.join(tmp, "w%d" % i)
        os.makedirs(work)
        proc = run("intake.py", "--case", os.path.join(base, "case.json"),
                   "--task", os.path.join(base, "task.md"), "--work", work)
        check("determinism:run%d" % i, proc.returncode == 0)
        outs.append(pl.read_text(os.path.join(work, "sentences.jsonl"))[0])
        outs.append(pl.read_text(os.path.join(work, "intake.json"))[0])
    check("determinism:sentences", outs[0] == outs[2])

    seeded = run("seed_edits.py", "--work", os.path.join(tmp, "w0"))
    rows = pl.read_jsonl(os.path.join(tmp, "w0", "edits.jsonl"))
    check("seed_edits:rows", seeded.returncode == 0 and len(rows) == 9, str(len(rows)))
    shutil.rmtree(tmp, ignore_errors=True)


def honest_failure():
    tmp = tempfile.mkdtemp(prefix="polish-empty-")
    case_path = os.path.join(tmp, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump({"case_id": "synthetic-empty", "output_contract": ["polished_text"]}, fh)
    proc = run("intake.py", "--case", case_path, "--work", os.path.join(tmp, "work"))
    check("empty:exit2", proc.returncode == 2, str(proc.returncode))
    shutil.rmtree(tmp, ignore_errors=True)


def edge_cases():
    tmp = tempfile.mkdtemp(prefix="polish-edge-")

    # library-level false-positive guards
    check("edge:presentational-verb", pl.hedge_profile("Figure 2 shows the distribution.") == (0, []),
          str(pl.hedge_profile("Figure 2 shows the distribution.")))
    check("edge:negation-synonym",
          pl.negation_count("without runoff") == pl.negation_count("in the absence of runoff"))
    check("edge:quantifier-synonym",
          pl.quantifier_set("some studies") == pl.quantifier_set("a subset of studies"))
    check("edge:id-normalise",
          [pl.normalize_id(x) for x in ("p1s2", "1-2", "1.2", "P3_S4")] == ["p1s2", "p1s2", "p1s2", "p3s4"])
    check("edge:term-boundary", pl.count_term("CNNs and a CNN model", "CNN") == 1)
    check("edge:type-alias", pl.normalize_type("syntax") == "grammar"
          and pl.normalize_type("translation") == "translationese")

    # edits.json array fallback + id variants + style-not-fixed warning
    work = os.path.join(tmp, "pipe")
    os.makedirs(work)
    case = {
        "case_id": "synthetic-edge",
        "text": "Figure 2 shows the spatial distribution of nitrate. "
                "We collected a lot of samples.",
        "output_contract": ["polished_text", "edits"],
    }
    case_path = os.path.join(work, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    proc = run("intake.py", "--case", case_path, "--work", work)
    check("edge:intake", proc.returncode == 0, proc.stderr[-200:])
    rows = [
        {"id": "1-1", "revised": "Figure 2 presents the spatial distribution of nitrate.",
         "type": "clarity", "reason": "避免 shows 的展示性重复，图注指向未变。"},
        {"id": "1-2", "revised": "", "type": "no-change", "reason": ""},
    ]
    with open(os.path.join(work, "edits.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False)
    audit, _ = audit_types(work)
    types = {v["type"] for v in audit.get("violations", [])}
    check("edge:no-hedge-false-positive", "hedge-strength" not in types, str(sorted(types)))
    check("edge:style-not-fixed",
          any(w.get("type") == "style-not-fixed" for w in audit.get("warnings", [])),
          str([w.get("type") for w in audit.get("warnings", [])]))
    assembled = run("assemble.py", "--work", work, "--output", os.path.join(work, "out"))
    result = pl.read_json(os.path.join(work, "out", "result.json"), {}) or {}
    check("edge:edits-json-fallback", assembled.returncode == 0 and result.get("status") == "success",
          str(result.get("status_reason")))
    check("edge:id-in-result", [e["location"] for e in result.get("edits", [])] == ["p1s1", "p1s2"])

    # polarity reversal
    work = os.path.join(tmp, "polarity")
    os.makedirs(work)
    case = {
        "case_id": "synthetic-polarity",
        "text": "The treatment increased pain scores. The drug was effective in 12 patients.",
        "output_contract": ["polished_text", "edits"],
    }
    case_path = os.path.join(work, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    run("intake.py", "--case", case_path, "--work", work)
    rows = [
        {"id": "p1s1", "revised": "The treatment decreased pain scores.",
         "type": "usage", "reason": "测试方向反转"},
        {"id": "p1s2", "revised": "The drug was ineffective in 12 patients.",
         "type": "usage", "reason": "测试反义改写"},
    ]
    write_edits(os.path.join(work, "edits.jsonl"), rows)
    audit, _ = audit_types(work)
    polarity = [v for v in audit.get("violations", []) if v.get("type") == "polarity-reversal"]
    check("edge:polarity-reversal", len(polarity) >= 2, str([v.get("type") for v in audit.get("violations", [])]))
    rows[0]["semantic_changes"] = [{"aspect": "polarity", "note": "author confirmed direction change"}]
    rows[1]["semantic_changes"] = [{"aspect": "polarity", "note": "author confirmed"}]
    write_edits(os.path.join(work, "edits.jsonl"), rows)
    audit, _ = audit_types(work)
    polarity = [v for v in audit.get("violations", []) if v.get("type") == "polarity-reversal"]
    check("edge:polarity-declared", not polarity, str(polarity))

    # alias keys: sentence_id / new_text / explanation / type synonym
    work = os.path.join(tmp, "aliases")
    os.makedirs(work)
    case = {"case_id": "synthetic-alias",
            "text": "The results suggests that the model may improve accuracy.",
            "output_contract": ["polished_text", "edits"]}
    case_path = os.path.join(work, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    run("intake.py", "--case", case_path, "--work", work)
    with open(os.path.join(work, "edits.json"), "w", encoding="utf-8") as fh:
        json.dump({"edits": [{"sentence_id": "1.1",
                              "new_text": "The results suggest that the model may improve accuracy.",
                              "type": "syntax",
                              "explanation": "主谓一致：results 为复数。"}]}, fh, ensure_ascii=False)
    audit, _ = audit_types(work)
    types = {v["type"] for v in audit.get("violations", [])}
    check("edge:alias-keys", not ({"invalid-type", "missing-reason", "coverage-missing"} & types),
          str(sorted(types)))

    # Chinese contract keys
    work = os.path.join(tmp, "zh-contract")
    os.makedirs(work)
    case = {"case_id": "synthetic-zh-contract",
            "text": "该结果可能表明两者相关。",
            "output_contract": {"润色后文本": "完整正文", "修改记录": "逐句记录"}}
    case_path = os.path.join(work, "case.json")
    with open(case_path, "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False)
    run("intake.py", "--case", case_path, "--work", work)
    write_edits(os.path.join(work, "edits.jsonl"), [
        {"id": "p1s1", "revised": "该结果可能表明两者相关。", "type": "no-change",
         "reason": "句子无语言缺陷，保留原句。"}])
    assembled = run("assemble.py", "--work", work, "--output", os.path.join(work, "out"))
    result = pl.read_json(os.path.join(work, "out", "result.json"), {}) or {}
    check("edge:zh-contract", assembled.returncode == 0
          and result.get("润色后文本") and result.get("修改记录") is not None,
          str((result.get("contract") or {}).get("missing")))

    shutil.rmtree(tmp, ignore_errors=True)


def main():
    print("== synthetic fixtures ==")
    tmp = tempfile.mkdtemp(prefix="polish-fixtures-")
    for fixture in ("case-a-abstract", "case-b-terminology", "case-c-translationese"):
        standard_case(fixture, tmp)
    shutil.rmtree(tmp, ignore_errors=True)

    print("== adversarial seeded defects ==")
    adversarial()

    print("== edge cases ==")
    edge_cases()

    print("== determinism ==")
    determinism()

    print("== honest failure ==")
    honest_failure()

    failed = [r for r in RESULTS if not r["ok"]]
    print("\n%d checks, %d failed" % (len(RESULTS), len(failed)))
    if failed:
        for row in failed:
            print("  FAIL %s :: %s" % (row["name"], row["detail"]))
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
