#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 4.5 — edit-quality review (third channel, advisory).

The conservation audit protects the author's claims. This review protects the
*editing discipline*: it flags edits that are technically legal but do not
belong in a minimal-edit polish — vague reasons ("more idiomatic"), needless
rewrites, unfixed style defects, and over-editing.

Usage:
    python3 scripts/review.py --work /app/work

Writes <work>/review.json. Exit 0 always unless inputs are missing; findings are
advisory and never block assembly by themselves.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polishlib as pl  # noqa: E402

GENERIC_REASON = [
    r"更地道", r"更流畅", r"更学术", r"更自然", r"优化表达", r"语句更通顺",
    r"表达更好", r"润色一下", r"提升可读性",
    r"more idiomatic", r"improve readability", r"better flow", r"sounds better",
    r"more natural", r"reads better", r"\bpolish(ed)?\b", r"improve the writing",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", default="/app/work")
    args = parser.parse_args()

    intake = pl.read_json(os.path.join(args.work, "intake.json"))
    sentences = pl.read_jsonl(os.path.join(args.work, "sentences.jsonl"))
    edits = pl.load_edits(args.work)
    terms = pl.read_json(os.path.join(args.work, "terms.json"), None)
    if not intake or not sentences:
        sys.stderr.write("review: run intake.py first\n")
        return 2

    by_id = {}
    for edit in edits:
        by_id[pl.normalize_id(edit.get("id") or edit.get("sentence_id"))] = edit

    warnings = []
    changed = 0
    generic = 0
    ratios = []
    types = {}
    unfixed_flags = []
    empty_reason = 0

    for row in sorted(sentences, key=lambda s: s.get("start", 0)):
        sid = row["id"]
        edit = by_id.get(sid)
        if edit is None:
            warnings.append({"severity": "medium", "type": "coverage-missing",
                             "detail": "no edit row for %s" % sid})
            continue
        original = row["original"]
        revised = edit.get("revised") or original
        etype = pl.normalize_type(edit.get("type"))
        if pl.same_text(revised, original):
            if row.get("style_flags"):
                unfixed_flags.append({"sentence_id": sid, "rules": row["style_flags"]})
            continue
        changed += 1
        types[etype] = types.get(etype, 0) + 1
        reason = str(edit.get("reason") or "").strip()
        if len(reason) < 8:
            empty_reason += 1
        low = reason.lower()
        if any(re.search(pat, low, re.IGNORECASE) for pat in GENERIC_REASON) and not re.search(
                r"因为|由于|：|because|since|instead|rather than|%", reason):
            generic += 1
            warnings.append({"severity": "medium", "type": "generic-reason",
                             "sentence_id": sid,
                             "detail": "reason reads like a preference, not a defect: %r" % reason})
        if len(original) >= 20:
            ratios.append(len(revised) / len(original))
        if etype == "no-change":
            warnings.append({"severity": "medium", "type": "type-mismatch",
                             "sentence_id": sid, "detail": "changed text labelled no-change"})

    total = len(sentences)
    changed_ratio = changed / total if total else 0
    ratios.sort()
    median_ratio = ratios[len(ratios) // 2] if ratios else 1.0

    if total and changed_ratio > 0.6:
        warnings.append({"severity": "medium", "type": "over-editing",
                         "detail": "%.0f%% of sentences were changed; check whether each edit "
                                   "fixes a real defect" % (changed_ratio * 100)})
    if total and changed == 0 and total > 2:
        warnings.append({"severity": "medium", "type": "no-edits",
                         "detail": "no sentence was changed; if the source is clean, say so in uncertainties"})
    if median_ratio < 0.6 and changed:
        warnings.append({"severity": "medium", "type": "over-deletion",
                         "detail": "median revised/original length is %.2f" % median_ratio})
    if median_ratio > 1.6 and changed:
        warnings.append({"severity": "medium", "type": "over-expansion",
                         "detail": "median revised/original length is %.2f" % median_ratio})
    if not terms or not (terms.get("terms") if isinstance(terms, dict) else None):
        warnings.append({"severity": "medium", "type": "terminology-missing",
                         "detail": "no curated terms.json; terminology consistency is unverified"})
    if unfixed_flags:
        warnings.append({"severity": "low", "type": "style-flags-left",
                         "detail": "%d unchanged sentence(s) still carry style flags" % len(unfixed_flags)})
    if empty_reason:
        warnings.append({"severity": "medium", "type": "short-reason",
                         "detail": "%d changed sentence(s) have a reason shorter than 8 characters" % empty_reason})

    medium = sum(1 for w in warnings if w["severity"] == "medium")
    review = {
        "ok": medium == 0,
        "generated_at": pl.utc_now(),
        "counts": {
            "sentences": total,
            "changed": changed,
            "changed_ratio": round(changed_ratio, 3),
            "generic_reasons": generic,
            "short_reasons": empty_reason,
            "unfixed_style_flags": len(unfixed_flags),
            "median_length_ratio": round(median_ratio, 3),
            "types": types,
        },
        "warnings": warnings,
        "unfixed_style_flags": unfixed_flags[:20],
        "note": ("Advisory only. A medium finding means a human should look at the edit, "
                 "not that the edit is wrong. Conservation is enforced by audit.py."),
    }
    pl.write_json(os.path.join(args.work, "review.json"), review)

    print(json.dumps({
        "ok": review["ok"],
        "medium": medium,
        "changed": changed,
        "changed_ratio": review["counts"]["changed_ratio"],
        "median_length_ratio": review["counts"]["median_length_ratio"],
        "warnings": [{"type": w["type"], "sentence_id": w.get("sentence_id", "")}
                     for w in warnings[:12]],
        "next": "resolve medium findings or justify them in uncertainties, then assemble.py",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
