#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 0 — intake: read the case, locate the text, split sentences, expose
protected spans and terminology candidates for the polishing pass.

Usage:
    python3 scripts/intake.py [--case /input/case.json] [--task /input/task.md]
                              [--work /app/work] [--text FILE] [--register NAME]
                              [--language en|zh|mixed]

Writes:
    <work>/intake.json          case metadata, contract, language/register
    <work>/sentences.jsonl      one row per sentence (id, offsets, spans)
    <work>/terms_candidates.json terminology seeds for the human/agent pass
    <work>/source.txt           exact source text used (for diffing)

Exit codes: 0 ok, 2 no usable source text.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import polishlib as pl  # noqa: E402


def guess_input_files(args):
    case_path = args.case
    task_path = args.task
    if not os.path.exists(case_path):
        for candidate in ("/input/case.json", os.path.join(os.getcwd(), "case.json")):
            if os.path.exists(candidate):
                case_path = candidate
                break
    if task_path and not os.path.exists(task_path):
        for candidate in ("/input/task.md", os.path.join(os.getcwd(), "task.md")):
            if os.path.exists(candidate):
                task_path = candidate
                break
    return case_path, task_path


def load_case(case_path):
    if not case_path or not os.path.exists(case_path):
        return None, "case.json not found"
    data = pl.read_json(case_path)
    if data is None:
        try:
            text, _ = pl.read_text(case_path)
            data = {"raw_text": text}
        except OSError:
            return None, "case.json unreadable"
    if isinstance(data, list):
        data = {"materials": data}
    return data, ""


def extract_provided_glossary(case):
    found = []

    def visit(obj, path=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                key_low = str(key).lower()
                if any(hint in key_low for hint in ("glossary", "terminology", "术语")):
                    found.append({"path": (path + "." + str(key)).lstrip("."), "value": value})
                else:
                    visit(value, (path + "." + str(key)).lstrip("."))
        elif isinstance(obj, list):
            for i, value in enumerate(obj):
                visit(value, "%s[%d]" % (path, i))

    visit(case)
    return found


def collect_source(case, explicit_text, base_dir=""):
    if explicit_text:
        text, kind = pl.read_any_file(explicit_text)
        return text, [{"path": explicit_text, "chars": len(text), "encoding": kind}], []
    # files referenced from the case (pdf/docx/tex/md/txt)
    referenced = []
    for _, value in pl.walk_strings(case):
        candidate = value.strip()
        if len(candidate) > 260 or "\n" in candidate:
            continue
        if candidate.lower().endswith((".pdf", ".docx", ".tex", ".md", ".txt")):
            for root in (base_dir, "/input", "/app/input", os.getcwd()):
                path = candidate if os.path.isabs(candidate) else os.path.join(root, candidate)
                if os.path.exists(path):
                    referenced.append(path)
                    break
    if referenced:
        chunks, meta = [], []
        for path in list(dict.fromkeys(referenced))[:4]:
            body, kind = pl.read_any_file(path)
            if body.strip():
                chunks.append(body.strip())
                meta.append({"path": path, "chars": len(body), "encoding": kind})
        if chunks:
            return "\n\n".join(chunks), meta, []
    sources, ranked = pl.find_source_texts(case)
    # drop instruction-like containers
    filtered = []
    for path, value in sources:
        low = path.lower()
        if any(bad in low for bad in ("output_contract", "instruction", "rubric",
                                      "criteria", "note", "reason", "prompt",
                                      "task", "style_rule", "glossary", "terminology")):
            continue
        filtered.append((path, value))
    if not filtered:
        # fall back: any long string
        for score, path, value in ranked[:3]:
            if len(value) > 200:
                filtered.append((path, value))
    if not filtered:
        return "", [], ranked
    # de-duplicate: exact copies and one text contained in another
    unique = []
    for path, value in filtered:
        key = pl.norm_ws(value)
        if not key:
            continue
        replace_at = None
        for i, (_, existing) in enumerate(unique):
            other = pl.norm_ws(existing)
            if key == other:
                replace_at = -1
                break
            if len(key) > 200 and len(other) > 200 and (key in other or other in key):
                replace_at = i if len(key) > len(other) else -1
                break
        if replace_at == -1:
            continue
        if replace_at is not None:
            unique[replace_at] = (path, value)
        else:
            unique.append((path, value))
    chunks = []
    meta = []
    for path, value in unique:
        chunks.append(value.strip())
        meta.append({"path": path, "chars": len(value), "sha256": pl.sha256_text(value)[:16]})
    text = "\n\n".join(chunks)
    return text, meta, ranked


def term_candidates(text, provided):
    candidates = {}
    seed_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                             "assets", "glossary-seed.json")
    seed = pl.read_json(seed_path, {"terms": []})
    for entry in seed.get("terms", []):
        for surface in [entry.get("en", "")] + list(entry.get("variants", [])):
            surface = surface.strip()
            if not surface:
                continue
            count = len(re.findall(re.escape(surface), text, re.IGNORECASE))
            if count:
                key = surface.lower()
                item = candidates.setdefault(key, {
                    "surface": surface,
                    "count": 0,
                    "source": [],
                    "en": entry.get("en", ""),
                    "zh": entry.get("zh", ""),
                })
                item["count"] += count
                item["source"].append("seed")
        zh = entry.get("zh", "").strip()
        if zh:
            count = text.count(zh)
            if count:
                item = candidates.setdefault(zh, {
                    "surface": zh, "count": 0, "source": [],
                    "en": entry.get("en", ""), "zh": zh,
                })
                item["count"] += count
                item["source"].append("seed")
    for abbr in sorted(set(re.findall(r"\b[A-Z][A-Z0-9]{1,7}\b", text))):
        count = len(re.findall(r"\b" + re.escape(abbr) + r"\b", text))
        if count >= 2:
            candidates.setdefault(abbr, {
                "surface": abbr, "count": count, "source": ["abbreviation"],
            })["count"] = count
            candidates[abbr]["source"].append("abbreviation")
    for match in re.finditer(r"([\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z \-]{1,20}?)"
                             r"[（(]([A-Z][A-Z0-9]{1,7})[）)]", text):
        key = match.group(2)
        item = candidates.setdefault(key, {
            "surface": key, "count": 0, "source": [],
        })
        item["count"] += 1
        item["source"].append("expansion")
        item.setdefault("expansion", match.group(1).strip())
    for match in re.finditer(r"[\u4e00-\u9fa5]{2,10}(?:网络|模型|算法|机制|方法|系统|框架|"
                             r"效应|系数|误差|参数|浓度|温度|压力|强度|结构|样本|指标)", text):
        surface = match.group(0)
        if len(surface) < 3:
            continue
        item = candidates.setdefault(surface, {
            "surface": surface, "count": 0, "source": [],
        })
        item["count"] += 1
        item["source"].append("pattern")
    for key, item in list(candidates.items()):
        item["source"] = sorted(set(item["source"]))
        if item["count"] < 2 and "seed" not in item["source"]:
            del candidates[key]
    ordered = sorted(candidates.values(), key=lambda x: (-x["count"], x["surface"]))[:60]
    return {"provided_glossary": provided, "candidates": ordered}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", default="/input/case.json")
    parser.add_argument("--task", default="/input/task.md")
    parser.add_argument("--work", default="/app/work")
    parser.add_argument("--text", default="")
    parser.add_argument("--register", default="")
    parser.add_argument("--language", default="")
    args = parser.parse_args()

    os.makedirs(args.work, exist_ok=True)
    case_path, task_path = guess_input_files(args)
    case, error = load_case(case_path)
    if case is None and args.text and os.path.exists(args.text):
        case, error = {}, ""
    if case is None:
        pl.write_json(os.path.join(args.work, "intake.json"), {
            "ok": False, "error": error, "skill": pl.SKILL_NAME, "version": pl.VERSION,
        })
        sys.stderr.write("INTAKE FAILED: %s\n" % error)
        return 2

    task_text = ""
    if task_path and os.path.exists(task_path):
        task_text, _ = pl.read_text(task_path)

    text, sources, ranked = collect_source(case, args.text, os.path.dirname(os.path.abspath(case_path)))
    if not text.strip():
        # scan /input for a single document file
        import glob
        for pattern in ("/input/*.pdf", "/input/*.docx", "/input/*.tex", "/input/*.md", "/input/*.txt"):
            found = sorted(glob.glob(pattern))
            if len(found) == 1:
                try:
                    text, kind = pl.read_any_file(found[0])
                except RuntimeError as exc:
                    sys.stderr.write("intake: %s\n" % exc)
                    continue
                sources = [{"path": found[0], "chars": len(text), "encoding": kind,
                            "note": "fallback: single document in /input"}]
                break
    if not text.strip():
        text = task_text
        sources = [{"path": task_path, "chars": len(task_text), "note": "fallback: task.md"}]

    if not text.strip():
        pl.write_json(os.path.join(args.work, "intake.json"), {
            "ok": False, "error": "no text found in case.json or task.md",
            "skill": pl.SKILL_NAME, "version": pl.VERSION,
            "case_path": case_path, "task_path": task_path,
        })
        sys.stderr.write("INTAKE FAILED: no usable text; inspect /input manually.\n")
        return 2

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = pl.parse_document(text)
    sentences = pl.all_sentences(paragraphs)
    language = args.language or pl.detect_language(text)
    register = args.register or pl.detect_register(case, task_text)
    contract_fields, contract_raw = pl.parse_contract(case)
    provided = extract_provided_glossary(case)

    rows = []
    style_rules = pl.load_style_rules()
    for sentence in sentences:
        spans = pl.extract_spans(sentence["text"])
        level, markers = pl.hedge_profile(sentence["text"])
        causal, causal_markers = pl.causal_profile(sentence["text"])
        style_flags = []
        for hit in pl.apply_style_rules(sentence["text"], style_rules, language):
            if hit["rule"] not in style_flags:
                style_flags.append(hit["rule"])
        rows.append({
            "id": sentence["id"],
            "para": sentence["para"],
            "kind": sentence["kind"],
            "start": sentence["start"],
            "end": sentence["end"],
            "original": sentence["text"],
            "sep": sentence["sep"],
            "hedge_level": level,
            "hedge_markers": markers,
            "causal": causal,
            "causal_markers": causal_markers,
            "polarity": {k: v for k, v in pl.polarity_profile(sentence["text"]).items() if v},
            "negations": pl.negation_count(sentence["text"]),
            "quantifiers": sorted(pl.quantifier_set(sentence["text"])),
            "abbreviations": pl.abbreviation_list(sentence["text"]),
            "style_flags": style_flags[:6],
            "spans": spans,
        })

    pl.write_text(os.path.join(args.work, "source.txt"), text)
    pl.write_jsonl(os.path.join(args.work, "sentences.jsonl"), rows)
    pl.write_text(os.path.join(args.work, "task.md"), task_text)
    pl.write_json(os.path.join(args.work, "document.json"), [
        {
            "index": paragraph["index"],
            "kind": paragraph["kind"],
            "sep": paragraph["sep"],
            "sentence_ids": [s["id"] for s in paragraph["sentences"]],
        }
        for paragraph in paragraphs
    ])

    case_id = case.get("case_id") or case.get("id") or case.get("caseId")
    if not case_id and task_text:
        match = re.search(r"case[_ ]?id[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9_.\-]+)", task_text, re.IGNORECASE)
        if match:
            case_id = match.group(1)

    intake = {
        "ok": True,
        "skill": pl.SKILL_NAME,
        "version": pl.VERSION,
        "generated_at": pl.utc_now(),
        "case_id": case_id or "unknown",
        "case_path": case_path,
        "task_path": task_path,
        "sources": sources,
        "text_sha256": pl.sha256_text(text),
        "chars": len(text),
        "language": language,
        "register": register,
        "contract": {
            "fields": contract_fields,
            "raw": contract_raw,
            "note": "Every listed field must exist at the top level of result.json.",
        },
        "provided_glossary": provided,
        "stats": {
            "paragraphs": len(paragraphs),
            "sentences": len(rows),
            "words_en": len(re.findall(r"[A-Za-z][A-Za-z'\-]+", text)),
            "chars_cjk": len(re.findall(r"[\u4e00-\u9fff]", text)),
        },
        "warnings": [],
    }
    if register == "unknown":
        intake["warnings"].append("register not detected; treat as journal and record uncertainty")
    if language == "mixed":
        intake["warnings"].append("mixed language input; polish each language block separately")
    if len(sources) > 1:
        intake["warnings"].append(
            "multiple source texts combined (%d); confirm the task covers all of them" % len(sources))
    if "\ufffd" in text:
        intake["warnings"].append(
            "replacement characters (U+FFFD) detected; verify the source encoding before editing")
    if sources and sources[0].get("note", "").startswith("fallback"):
        intake["warnings"].append(
            "no text field in case.json; source taken from task.md - verify it is the manuscript, "
            "not instructions")
    if not contract_fields:
        intake["warnings"].append("no output_contract found; use the default contract")

    pl.write_json(os.path.join(args.work, "intake.json"), intake)
    pl.write_json(os.path.join(args.work, "terms_candidates.json"), term_candidates(text, provided))

    print(json.dumps({
        "ok": True,
        "case_id": intake["case_id"],
        "language": language,
        "register": register,
        "sentences": len(rows),
        "contract_fields": contract_fields,
        "work": os.path.abspath(args.work),
        "next": "author edits.jsonl (one row per sentence id), then run audit.py",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
