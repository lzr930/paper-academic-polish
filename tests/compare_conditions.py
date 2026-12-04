#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Controlled comparison: minimal-edit skill vs a simulated fluent rewrite.

For each synthetic fixture, this script takes the correct skill edits and applies
the failure modes that fluent base-agent rewrites typically introduce:

  * drop or upgrade hedges ("may suggest" -> "demonstrates")
  * turn association into causation
  * change a number or citation
  * let terminology drift back to a variant
  * turn completed work into a future plan

It then audits both conditions with the same checker and prints the difference.
This is a *simulated baseline* for checking that the audit discriminates; it is
not a model run, not an official score, and not a claim about any specific agent.

Run:
    python3 tests/compare_conditions.py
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
PY = sys.executable

sys.path.insert(0, SCRIPTS)
import polishlib as pl  # noqa: E402

# fixture -> list of (sentence_id, [(old, new), ...], human label)
BASELINE_MUTATIONS = {
    "case-a-abstract": [
        ("p1s5", [("may improve", "demonstrates"), ("[12]", "[13]")],
         "hedge upgrade + causal claim + citation drift"),
        ("p1s6", [("1.0", "1")], "number normalisation without note"),
        ("p1s8", [("be associated with", "cause"), ("suggest that", "demonstrate that")],
         "association -> causation"),
    ],
    "case-b-terminology": [
        ("p4s2", [("该卷积神经网络", "该卷积网")], "terminology drift"),
        ("p6s2", [("强化学习", "增强学习")], "terminology drift"),
    ],
    "case-c-translationese": [
        ("p1s3", [("have been completed", "will be completed")], "completed -> future"),
        ("p1s4", [("is expected to provide", "will provide")], "hedge upgrade"),
    ],
}


def run(script, *args):
    return subprocess.run([PY, os.path.join(SCRIPTS, script)] + list(args),
                          capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def prepare(fixture, tmp, mutate):
    base = os.path.join(FIXTURES, fixture)
    work = os.path.join(tmp, fixture + ("-baseline" if mutate else "-skill"))
    os.makedirs(work)
    proc = run("intake.py", "--case", os.path.join(base, "case.json"),
               "--task", os.path.join(base, "task.md"), "--work", work)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)
    rows = pl.read_jsonl(os.path.join(base, "good.edits.txt"))
    if mutate:
        by_id = {row["id"]: row for row in rows}
        for sid, replacements, _ in BASELINE_MUTATIONS[fixture]:
            row = by_id.get(sid)
            if not row:
                continue
            for old, new in replacements:
                row["revised"] = row["revised"].replace(old, new)
    pl.write_jsonl(os.path.join(work, "edits.jsonl"), rows)
    case = pl.read_json(os.path.join(base, "case.json"), {}) or {}
    pl.write_json(os.path.join(work, "terms.json"), case.get("glossary") or {"terms": []})
    run("audit.py", "--work", work)
    audit = pl.read_json(os.path.join(work, "audit.json"), {}) or {}
    return work, audit


def summarize(audit):
    violations = audit.get("violations") or []
    types = {}
    for item in violations:
        types[item.get("type", "?")] = types.get(item.get("type", "?"), 0) + 1
    return {
        "blocking": audit.get("blocking", 0),
        "warnings": audit.get("warning_count", 0),
        "by_type": dict(sorted(types.items())),
        "coverage": (audit.get("counts") or {}).get("sentences", 0),
    }


def main():
    tmp = tempfile.mkdtemp(prefix="polish-compare-")
    table = []
    try:
        for fixture, mutations in BASELINE_MUTATIONS.items():
            _, skill_audit = prepare(fixture, tmp, mutate=False)
            _, base_audit = prepare(fixture, tmp, mutate=True)
            table.append({
                "fixture": fixture,
                "skill": summarize(skill_audit),
                "baseline": summarize(base_audit),
                "seed_failures": [label for _, _, label in mutations],
            })
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    payload = {
        "note": ("Simulated fluent baseline (seeded failure modes), not a model run. "
                 "Both conditions use the same checker and the same synthetic text."),
        "results": table,
    }
    # machine-readable payload goes to stdout only; comparison.md is the
    # committed evidence (keeps the package under the 50-file resource cap)
    lines = [
        "# Controlled comparison (SIMULATED BASELINE)",
        "",
        "> Not a model run and not an official score. The baseline reproduces the failure",
        "> modes named in the challenge: lost hedges, association turned into causation,",
        "> changed numbers/citations, terminology drift, completed work turned into a plan.",
        "",
        "| fixture | condition | blocking | warnings | findings |",
        "|---|---|---|---|---|",
    ]
    for row in table:
        for name in ("skill", "baseline"):
            item = row[name]
            findings = ", ".join("%s x%d" % (k, v) for k, v in item["by_type"].items()) or "none"
            lines.append("| %s | %s | %d | %d | %s |" % (
                row["fixture"], name, item["blocking"], item["warnings"], findings))
    lines += ["", "Seeded failure modes: " + "; ".join(
        "%s -> %s" % (row["fixture"], ", ".join(row["seed_failures"])) for row in table), ""]
    pl.write_text(os.path.join(ROOT, "tests", "comparison.md"), "\n".join(lines))

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
