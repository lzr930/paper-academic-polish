#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 3 — conservation audit (deterministic second channel).

Compares every sentence's revised form against the frozen original and reports
anything that could silently change the author's claim:

  * numbers, units, citations, cross-references, math
  * claim strength (hedge level) and causal direction
  * negation scope and quantifiers
  * terminology drift, abbreviation first use
  * coverage, edit type/reason quality, over-deletion

Declared changes are accepted when the edit carries
``hedge_change`` ({"from_level", "to_level", "note"}) or
``semantic_changes`` ([{"aspect": "causal|negation|quantifier|tense|polarity", "note": "..."}]).

Usage:
    python3 scripts/audit.py --work /app/work [--strict]

Writes <work>/audit.json. Exit 0 normally; with --strict exits 1 on blocking
findings (useful in CI / self-check).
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


def load_work(work):
    intake = pl.read_json(os.path.join(work, "intake.json"))
    sentences = pl.read_jsonl(os.path.join(work, "sentences.jsonl"))
    edits = pl.load_edits(work)
    terms_path = os.path.join(work, "terms.json")
    terms_raw = pl.read_json(terms_path, None)
    terms = pl.normalize_terms(terms_raw) if terms_raw is not None else None
    return intake, sentences, edits, terms


def declared_aspects(edit):
    aspects = set()
    for item in edit.get("semantic_changes") or []:
        if isinstance(item, dict) and item.get("aspect"):
            aspects.add(str(item["aspect"]).strip().lower())
    return aspects


def check_sentence(row, edit, language, style_rules):
    """Return (violations, style_hits, accepted)."""
    violations = []
    accepted = []
    style_hits = []
    sid = row["id"]
    original = row["original"]
    revised = edit.get("revised", "")
    etype = pl.normalize_type(edit.get("type", ""))
    reason = str(edit.get("reason", "")).strip()
    changed = not pl.same_text(revised, original)
    if not revised.strip():
        if etype == "no-change":
            revised = original
            changed = False
        else:
            add("high", "empty-revised", "revised text is empty",
                "restore the sentence or mark no-change")
            return violations, style_hits, accepted

    def add(severity, vtype, detail, suggestion=""):
        violations.append({
            "sentence_id": sid,
            "severity": severity,
            "type": vtype,
            "detail": detail,
            "original": pl.short(original),
            "revised": pl.short(revised),
            "suggestion": suggestion,
        })

    if not revised.strip():
        add("high", "empty-revised", "revised text is empty", "restore the sentence or mark no-change")
        return violations, style_hits, accepted

    if row.get("kind") == "block" and changed:
        add("high", "protected-block-modified",
            "LaTeX/verbatim block was modified",
            "keep the block byte-identical; edit only surrounding prose")
        return violations, style_hits, accepted

    if not changed:
        if etype and etype != "no-change":
            add("medium", "type-mismatch", "type=%s but text is unchanged" % etype,
                "use type=no-change or actually edit the sentence")
        if not etype:
            edit["type"] = "no-change"
        return violations, style_hits, accepted

    if etype not in TYPES:
        add("high", "invalid-type", "type=%r is not in %s" % (etype, sorted(TYPES)),
            "use grammar|usage|register|terminology|clarity|format|translationese")
    if len(reason) < 4:
        add("high", "missing-reason", "reason is empty or too short",
            "state what was wrong and why the change preserves meaning")

    if PLACEHOLDER.search(revised):
        add("high", "placeholder-left", "template placeholder left in revised text",
            "remove placeholders before assembling")

    # ---- protected spans -------------------------------------------------
    a = row.get("spans") or pl.extract_spans(original)
    b = pl.extract_spans(revised)
    labels = {
        "numbers": ("number-changed", "number/quantity"),
        "units": ("unit-changed", "unit"),
        "citations": ("citation-changed", "citation"),
        "refs": ("reference-changed", "figure/table/section reference"),
        "math": ("math-changed", "math/LaTeX"),
    }
    for key, (vtype, label) in labels.items():
        only_a, only_b = pl.diff_multiset(a.get(key, []), b.get(key, []))
        if only_a or only_b:
            detail = "%s changed: original-only=%s revised-only=%s" % (label, only_a, only_b)
            add("high", vtype, detail, "restore the original %s exactly" % label)

    # ---- claim strength -------------------------------------------------
    orig_level = row.get("hedge_level", 0)
    rev_level, rev_markers = pl.hedge_profile(revised)
    hedge_change = edit.get("hedge_change")
    if orig_level != rev_level:
        ok = False
        if isinstance(hedge_change, dict):
            from_level = hedge_change.get("from_level", hedge_change.get("from"))
            to_level = hedge_change.get("to_level", hedge_change.get("to"))
            if from_level == orig_level and to_level == rev_level and str(hedge_change.get("note", "")).strip():
                ok = True
                accepted.append({
                    "sentence_id": sid,
                    "aspect": "hedge",
                    "from_level": orig_level,
                    "to_level": rev_level,
                    "markers": rev_markers,
                    "note": hedge_change.get("note", ""),
                })
        if not ok:
            direction = "strengthened" if rev_level > orig_level else "weakened"
            add("high", "hedge-strength",
                "claim strength %s: level %d -> %d (revised markers: %s)"
                % (direction, orig_level, rev_level, rev_markers or "none"),
                "keep the original hedge level; if intentional, add hedge_change "
                "with from_level/to_level/note")

    # ---- causal direction ----------------------------------------------
    orig_causal = row.get("causal", "neutral")
    rev_causal, rev_causal_markers = pl.causal_profile(revised)
    aspects = declared_aspects(edit)
    if orig_causal != rev_causal:
        ok = "causal" in aspects or isinstance(hedge_change, dict)
        if ok:
            accepted.append({"sentence_id": sid, "aspect": "causal",
                             "from": orig_causal, "to": rev_causal,
                             "markers": rev_causal_markers})
        else:
            add("high", "causal-direction",
                "causal relation changed: %s -> %s (markers: %s)"
                % (orig_causal, rev_causal, rev_causal_markers),
                "association is not causation; declare semantic_changes aspect=causal if intended")

    # ---- polarity (increase/decrease, effective/ineffective) -----------
    orig_pol = row.get("polarity")
    if orig_pol is None:
        orig_pol = {k: v for k, v in pl.polarity_profile(original).items() if v}
    rev_pol = {k: v for k, v in pl.polarity_profile(revised).items() if v}
    for pair, before in orig_pol.items():
        after = rev_pol.get(pair)
        if before in ("pos", "neg") and after in ("pos", "neg") and before != after:
            if not ({"polarity", "direction"} & aspects):
                add("high", "polarity-reversal",
                    "%s flipped: %s -> %s" % (pair, before, after),
                    "keep the direction of the original claim; declare "
                    "semantic_changes aspect=polarity if intended")

    # ---- negation & quantifiers ----------------------------------------
    orig_neg = row.get("negations", pl.negation_count(original))
    rev_neg = pl.negation_count(revised)
    if orig_neg != rev_neg and "negation" not in aspects:
        add("high", "negation-scope",
            "negation count changed: %d -> %d" % (orig_neg, rev_neg),
            "preserve the negation scope; declare semantic_changes aspect=negation if intended")
    orig_q = set(row.get("quantifiers") or pl.quantifier_set(original))
    rev_q = pl.quantifier_set(revised)
    if orig_q != rev_q and "quantifier" not in aspects:
        add("high", "quantifier",
            "quantifier set changed: original-only=%s revised-only=%s"
            % (sorted(orig_q - rev_q), sorted(rev_q - orig_q)),
            "preserve quantifiers; declare semantic_changes aspect=quantifier if intended")

    # ---- completed work vs future plan (grant / thesis safety) ----------
    orig_time = pl.temporal_profile(original)
    rev_time = pl.temporal_profile(revised)
    if orig_time != rev_time and not ({"tense", "modality"} & aspects):
        add("high", "tense-shift",
            "completed/future stance changed: completion %s -> %s, future %s -> %s"
            % (orig_time["completion"], rev_time["completion"],
               orig_time["future"], rev_time["future"]),
            "never turn a completed task into a plan or vice versa; declare "
            "semantic_changes aspect=tense if intended")

    # ---- minimal-edit discipline ---------------------------------------
    if len(original) >= 20:
        ratio = len(revised) / max(1, len(original))
        if ratio < 0.55:
            add("medium", "over-deletion", "revised text is %.0f%% of the original length" % (ratio * 100),
                "minimal edit: keep the sentence skeleton and only fix the defect")
        elif ratio > 2.0:
            add("medium", "over-expansion", "revised text is %.0f%% of the original length" % (ratio * 100),
                "minimal edit: do not add new content or explanation")

    if re.search(r"[。！？.!?]$", original) and not re.search(r"[。！？.!?][”’\"')]*$", revised):
        add("medium", "punctuation-drop", "terminal punctuation removed", "keep the original sentence punctuation")

    # ---- style lints (net-new only) ------------------------------------
    if style_rules:
        before = {}
        for hit in pl.apply_style_rules(original, style_rules, language):
            before[hit["rule"]] = before.get(hit["rule"], 0) + 1
        after_hits = pl.apply_style_rules(revised, style_rules, language)
        seen = {}
        for hit in after_hits:
            seen[hit["rule"]] = seen.get(hit["rule"], 0) + 1
            if seen[hit["rule"]] > before.get(hit["rule"], 0):
                style_hits.append({
                    "sentence_id": sid,
                    "rule": hit["rule"],
                    "severity": hit["severity"],
                    "match": hit["match"],
                    "message": hit["message"],
                    "suggestion": hit["suggestion"],
                })
    return violations, style_hits, accepted


def check_terminology(terms, sentences, revised_by_id, original_text, revised_text):
    violations = []
    warnings = []
    stats = {"terms": 0, "variants_remaining": 0, "abbreviations": 0}

    if not terms or not isinstance(terms, dict) or not terms.get("terms"):
        if len(original_text) > 200:
            warnings.append({
                "severity": "medium",
                "type": "terminology-missing",
                "detail": "no terms.json: the terminology table is missing",
                "suggestion": "register domain terms, abbreviations and variant spellings in terms.json",
            })
        return violations, warnings, stats

    entries = terms.get("terms") or []
    stats["terms"] = len(entries)
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        term = str(entry.get("term", "")).strip()
        final = str(entry.get("final", "") or term).strip()
        variants = [str(v).strip() for v in (entry.get("variants") or []) if str(v).strip()]
        unified = bool(entry.get("unified", True))
        if not term and not final:
            continue
        for variant in variants:
            if not variant or variant == final or variant in final:
                continue
            count = pl.count_term(revised_text, variant)
            if count:
                stats["variants_remaining"] += count
                severity = "high" if unified else "medium"
                violations.append({
                    "sentence_id": "document",
                    "severity": severity,
                    "type": "terminology-drift",
                    "detail": "variant %r remains %d time(s); frozen form is %r" % (variant, count, final),
                    "suggestion": "replace every variant with the frozen form %r" % final,
                })
        if term and final != term and term not in final:
            count = pl.count_term(revised_text, term)
            if count:
                stats["variants_remaining"] += count
                violations.append({
                    "sentence_id": "document",
                    "severity": "high" if unified else "medium",
                    "type": "terminology-drift",
                    "detail": "original form %r remains %d time(s); frozen form is %r" % (term, count, final),
                    "suggestion": "replace %r with %r" % (term, final),
                })
        abbr = str(entry.get("abbr", "")).strip()
        expansion = str(entry.get("expansion", "")).strip()
        if abbr:
            stats["abbreviations"] += 1
            first = revised_text.find(abbr)
            if first >= 0 and expansion:
                prefix = revised_text[: first + len(abbr)]
                defined = re.search(re.escape(expansion) + r"\s*[（(]\s*" + re.escape(abbr),
                                    prefix, re.IGNORECASE)
                if not defined:
                    warnings.append({
                        "severity": "medium",
                        "type": "abbreviation-first-use",
                        "detail": "abbreviation %r may not be expanded at first use" % abbr,
                        "suggestion": "write %r at first occurrence" % ("%s (%s)" % (expansion, abbr)),
                    })
    return violations, warnings, stats


def terminology_map(terms):
    finals = []
    if isinstance(terms, dict):
        for entry in terms.get("terms") or []:
            if isinstance(entry, dict):
                final = str(entry.get("final", "") or entry.get("term", "")).strip()
                if final:
                    finals.append(final)
    return finals


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    intake, sentences, edits, terms = load_work(args.work)
    if not intake or not sentences:
        sys.stderr.write("audit: run intake.py first (missing intake.json or sentences.jsonl)\n")
        return 2

    language = intake.get("language", "mixed")
    style_rules = pl.load_style_rules()
    by_id = {}
    duplicate_ids = set()
    for edit in edits:
        raw_id = edit.get("id") or edit.get("sentence_id") or ""
        sid = pl.normalize_id(raw_id)
        edit["id"] = sid
        if sid in by_id:
            duplicate_ids.add(sid)
        by_id[sid] = edit

    violations = []
    style_hits = []
    accepted = []
    warnings = []
    changed = 0
    no_change = 0

    ordered = sorted(sentences, key=lambda s: (s.get("para", 0), s.get("start", 0)))
    for row in ordered:
        sid = row["id"]
        edit = by_id.get(sid)
        if edit is None:
            violations.append({
                "sentence_id": sid,
                "severity": "high",
                "type": "coverage-missing",
                "detail": "no edit entry for this sentence",
                "original": pl.short(row["original"]),
                "revised": "",
                "suggestion": "add a row with the same id (revised may equal original, type=no-change)",
            })
            continue
        original = row["original"]
        revised = edit.get("revised", "")
        if not str(revised).strip() and pl.normalize_type(edit.get("type")) == "no-change":
            revised = original
            edit["revised"] = revised
        if pl.same_text(revised, original):
            no_change += 1
        else:
            changed += 1
        if edit.get("original") and not pl.same_text(edit["original"], original):
            violations.append({
                "sentence_id": sid,
                "severity": "high",
                "type": "original-mismatch",
                "detail": "edit.original does not match the frozen source sentence",
                "suggestion": "copy the original verbatim from sentences.jsonl",
            })
        found, hits, ok = check_sentence(row, edit, language, style_rules)
        violations.extend(found)
        style_hits.extend(hits)
        accepted.extend(ok)
        if row.get("style_flags") and revised.strip():
            revised_hits = {h["rule"] for h in pl.apply_style_rules(revised, style_rules, language)}
            still = [rule for rule in row["style_flags"] if rule in revised_hits]
            if still:
                warnings.append({
                    "severity": "low" if pl.same_text(revised, original) else "medium",
                    "type": "style-not-fixed",
                    "sentence_id": sid,
                    "detail": "original style flag(s) still present: %s" % ", ".join(still),
                    "suggestion": "apply the matching rule in assets/style-rules.json or justify keeping it",
                })

    for sid in sorted(duplicate_ids):
        violations.append({
            "sentence_id": sid,
            "severity": "high",
            "type": "coverage-duplicate",
            "detail": "more than one edit entry for this sentence id",
            "suggestion": "keep exactly one row per id",
        })
    known = {row["id"] for row in sentences}
    for sid in sorted(set(by_id) - known):
        violations.append({
            "sentence_id": sid or "(blank)",
            "severity": "medium",
            "type": "coverage-extra",
            "detail": "edit id is not present in sentences.jsonl",
            "suggestion": "delete the row or fix the id",
        })

    original_text = "\n\n".join(row["original"] for row in ordered)
    revised_text = "\n\n".join(by_id.get(row["id"], {}).get("revised", row["original"]) for row in ordered)
    term_violations, term_warnings, term_stats = check_terminology(
        terms, ordered, by_id, original_text, revised_text)
    violations.extend(term_violations)
    warnings.extend(term_warnings)

    medium = sum(1 for v in violations if v["severity"] == "medium")
    high = sum(1 for v in violations if v["severity"] == "high")

    for hit in style_hits:
        warnings.append({
            "severity": "low",
            "type": "style:" + hit["rule"],
            "sentence_id": hit["sentence_id"],
            "detail": "%r: %s" % (hit["match"], hit["message"]),
            "suggestion": hit["suggestion"],
        })
    if len(warnings) > 80:
        warnings = warnings[:80]
    low = sum(1 for w in warnings if w["severity"] == "low")

    audit = {
        "ok": high == 0,
        "blocking": high,
        "warning_count": len(warnings),
        "generated_at": pl.utc_now(),
        "work": args.work,
        "counts": {
            "sentences": len(ordered),
            "edits": len(edits),
            "changed": changed,
            "no_change": no_change,
            "style_hits": len(style_hits),
            "terms": term_stats["terms"],
            "variants_remaining": term_stats["variants_remaining"],
        },
        "violations": violations,
        "warnings": warnings,
        "accepted_changes": accepted,
        "terminology_finals": terminology_map(terms),
    }
    pl.write_json(os.path.join(args.work, "audit.json"), audit)

    print(json.dumps({
        "ok": audit["ok"],
        "blocking": high,
        "medium": medium,
        "low": low,
        "sentences": len(ordered),
        "changed": changed,
        "violations": [{"id": v.get("sentence_id", "-"), "type": v.get("type", "?"), "severity": v.get("severity", "?")}
                       for v in violations[:20]],
        "next": "fix blocking violations, then run assemble.py",
    }, ensure_ascii=False, indent=2))

    if args.strict and high:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
