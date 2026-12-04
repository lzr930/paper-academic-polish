#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Merge batched edit files into work/edits.jsonl.

Long documents are easier to edit in chapters. Write edits_part1.jsonl,
edits_part2.jsonl, ... (any name starting with "edits_" or "edits.part") and run:

    python3 scripts/merge_edits.py --work /app/work

Rules: rows are merged in filename order; a later row with the same id replaces an
earlier one; invalid JSON lines and unknown ids are reported. After merging, the
coverage check lists sentence ids that still have no edit.
"""

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polishlib as pl  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--keep-parts", action="store_true")
    args = parser.parse_args()

    sentences = pl.read_jsonl(os.path.join(args.work, "sentences.jsonl"))
    if not sentences:
        sys.stderr.write("merge_edits: sentences.jsonl missing; run intake.py first\n")
        return 2
    known = [row["id"] for row in sentences]

    parts = sorted(glob.glob(os.path.join(args.work, "edits_*.jsonl")) +
                   glob.glob(os.path.join(args.work, "edits.part*.jsonl")))
    target = os.path.join(args.work, "edits.jsonl")
    if not parts:
        if os.path.exists(target):
            print(json.dumps({"ok": True, "message": "nothing to merge; edits.jsonl untouched",
                              "rows": len(pl.read_jsonl(target))}))
            return 0
        sys.stderr.write("merge_edits: no edit part files found\n")
        return 2

    merged = {}
    order = []
    errors = []
    for path in parts:
        with open(path, "r", encoding="utf-8-sig") as fh:
            for number, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError as exc:
                    errors.append("%s:%d %s" % (os.path.basename(path), number, exc))
                    continue
                sid = str(row.get("id") or row.get("sentence_id") or "").strip()
                if not sid:
                    errors.append("%s:%d missing id" % (os.path.basename(path), number))
                    continue
                row["id"] = sid
                if sid in merged:
                    errors.append("%s: duplicate id %s (later row wins)" % (path, sid))
                else:
                    order.append(sid)
                merged[sid] = row

    rows = [merged[sid] for sid in order]
    pl.write_jsonl(target, rows)

    missing = [sid for sid in known if sid not in merged]
    extra = [sid for sid in merged if sid not in known]
    print(json.dumps({
        "ok": not missing and not extra,
        "parts": [os.path.basename(p) for p in parts],
        "rows": len(rows),
        "sentences": len(known),
        "missing": missing[:20],
        "unknown_ids": extra[:20],
        "notes": errors[:20],
        "next": "fix missing ids, then run audit.py",
    }, ensure_ascii=False, indent=2))

    if not args.keep_parts and not missing and not extra:
        for path in parts:
            try:
                os.remove(path)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
