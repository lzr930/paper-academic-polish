#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Package validator / entrypoint for the 写作02 arm-polish submission.

Verifies package structure and SKILL.md frontmatter, runs the 53-check
regression suite, and writes results/run.txt. Exit 0 only when everything
passes. No third-party dependencies; no network access.
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "results", "run.txt")

REQUIRED = [
    "SKILL.md",
    "README.md",
    "environment/resources.yaml",
    "references/workflow.md",
    "references/output-contract.md",
    "references/hedge-strength.md",
    "references/terminology-governance.md",
    "references/minimal-edit-policy.md",
    "references/translationese-catalog.md",
    "references/register-guide.md",
    "references/quality-rubric.md",
    "references/case-intake.md",
    "scripts/intake.py",
    "scripts/seed_edits.py",
    "scripts/merge_edits.py",
    "scripts/audit.py",
    "scripts/review.py",
    "scripts/assemble.py",
    "scripts/selfcheck.py",
    "scripts/polishlib.py",
    "assets/glossary-seed.json",
    "assets/style-rules.json",
    "tests/run_tests.py",
    "tests/comparison.md",
    "tests/fixtures/case-a-abstract/case.json",
    "tests/fixtures/case-b-terminology/case.json",
    "tests/fixtures/case-c-translationese/case.json",
    "examples/demo-case/input/case.json",
    "examples/demo-case/input/task.md",
    "examples/demo-case/output/result.json",
]


def main():
    lines = ["arm-polish package validation", "root=%s" % ROOT]
    problems = []

    for rel in REQUIRED:
        path = os.path.join(ROOT, rel)
        ok = os.path.exists(path)
        lines.append("%-48s %s" % (rel, "ok" if ok else "MISSING"))
        if not ok:
            problems.append(rel)

    skill_md = os.path.join(ROOT, "SKILL.md")
    if os.path.exists(skill_md):
        text = open(skill_md, encoding="utf-8").read()
        if not text.startswith("---"):
            problems.append("SKILL.md frontmatter")
            lines.append("SKILL.md frontmatter: missing")
        else:
            fm = text.split("---", 2)[1]
            for key in ("name:", "description:"):
                if key not in fm:
                    problems.append("SKILL.md " + key)
            lines.append("SKILL.md frontmatter: checked")

    # demo-case committed output must be reproducible from the committed input
    demo_out = os.path.join(ROOT, "examples", "demo-case", "output", "result.json")
    if os.path.exists(demo_out):
        result = json.load(open(demo_out, encoding="utf-8"))
        ok = result.get("status") == "success" and (result.get("audit") or {}).get("pass") is True
        lines.append("demo-case committed result: %s" % ("ok" if ok else "INVALID"))
        if not ok:
            problems.append("demo-case result")

    if not problems:
        lines.append("running regression suite (53 checks) ...")
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "tests", "run_tests.py")],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=600,
            env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        output = (proc.stdout or "") + (proc.stderr or "")
        tail = output.strip().splitlines()
        lines.extend(tail[-4:])
        lines.append("test exit code: %d" % proc.returncode)
        if proc.returncode != 0:
            problems.append("tests")
    else:
        lines.append("skipped tests because the package is incomplete")

    lines.append("RESULT: %s" % ("PASS" if not problems else "FAIL: " + ", ".join(problems)))
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines[-6:]))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
