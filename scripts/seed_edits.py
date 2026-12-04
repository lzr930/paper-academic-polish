#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Seed edits.jsonl with one no-change row per sentence.

Recommended for long documents: generate the full-coverage skeleton first, then
rewrite only the rows that contain a real defect. This guarantees every sentence
is accounted for without writing the whole file by hand.

Usage:
    python3 scripts/seed_edits.py --work /app/work [--force]

Refuses to overwrite an existing edits.jsonl unless --force is given.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polishlib as pl  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    sentences = pl.read_jsonl(os.path.join(args.work, "sentences.jsonl"))
    if not sentences:
        sys.stderr.write("seed_edits: sentences.jsonl missing; run intake.py first\n")
        return 2

    target = os.path.join(args.work, "edits.jsonl")
    if os.path.exists(target) and not args.force:
        sys.stderr.write("seed_edits: edits.jsonl already exists (use --force to overwrite)\n")
        return 2

    rows = []
    for row in sentences:
        item = {
            "id": row["id"],
            "revised": row["original"],
            "type": "no-change",
            "reason": "",
        }
        rows.append(item)
    pl.write_jsonl(target, rows)

    print(json.dumps({
        "ok": True,
        "rows": len(rows),
        "path": os.path.abspath(target),
        "next": "replace revised/type/reason only for sentences with a real defect, then run audit.py",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
