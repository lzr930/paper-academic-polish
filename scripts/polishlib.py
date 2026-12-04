# -*- coding: utf-8 -*-
"""Shared library for the academic-language-polish skill.

Pure standard library. Python 3.8+.
All paths are resolved relative to the call site; nothing outside the
explicitly passed work/output directories is written.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone

SKILL_NAME = "academic-language-polish"
VERSION = "2.2.0"

# --------------------------------------------------------------------------
# I/O helpers
# --------------------------------------------------------------------------


def read_text(path):
    """Read a text file, trying common encodings. Returns (text, encoding)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            return text.replace("\r\n", "\n").replace("\r", "\n"), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace").replace("\r\n", "\n"), "utf-8(replace)"


def read_docx(path):
    """Extract paragraph text from a .docx using only the standard library."""
    import zipfile
    import xml.etree.ElementTree as ET

    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    paragraphs = []
    for para in root.iter(ns + "p"):
        parts = [node.text or "" for node in para.iter(ns + "t")]
        line = "".join(parts).strip()
        if line:
            paragraphs.append(line)
    return "\n\n".join(paragraphs), "docx"


def read_pdf(path):
    """Extract text from a PDF: pypdf if installed, else the pdftotext binary."""
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        try:
            from PyPDF2 import PdfReader  # type: ignore
        except ImportError:
            PdfReader = None
    if PdfReader is not None:
        reader = PdfReader(path)
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        return "\n\n".join(p for p in pages if p), "pdf(pypdf)"
    import shutil
    import subprocess
    binary = shutil.which("pdftotext")
    if binary:
        proc = subprocess.run([binary, "-layout", path, "-"], capture_output=True,
                              text=True, timeout=180)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout, "pdf(pdftotext)"
    raise RuntimeError("no PDF parser available: install pypdf or provide a text file")


def read_any_file(path):
    """Dispatch by extension; returns (text, kind)."""
    lower = path.lower()
    if lower.endswith(".docx"):
        return read_docx(path)
    if lower.endswith(".pdf"):
        return read_pdf(path)
    if lower.endswith((".doc", ".ppt", ".pptx", ".xlsx")):
        raise RuntimeError("unsupported binary format for text intake: %s" % path)
    return read_text(path)


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(path, obj, indent=2):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent)
        fh.write("\n")


def read_jsonl(path):
    rows = []
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rows.append(json.loads(line))
    except OSError:
        return []
    return rows


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def utc_now():
    # POLISH_FIXED_TIME pins generated_at so committed artifacts and two
    # consecutive pipeline runs are byte-identical (reproducibility).
    fixed = os.environ.get("POLISH_FIXED_TIME")
    if fixed:
        return fixed
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def norm_ws(text):
    text = unicodedata.normalize("NFKC", text or "")
    return re.sub(r"\s+", " ", text).strip()


def display_ws(text):
    """Collapse whitespace for display without changing punctuation."""
    return re.sub(r"\s+", " ", text or "").strip()


def same_text(a, b):
    """Compare two sentences while ignoring only whitespace width/runs.

    NFC keeps full-width punctuation distinct, so a punctuation fix counts as a
    real change rather than disappearing into NFKC equivalence.
    """
    a = re.sub(r"[ \t\u3000]+", " ", unicodedata.normalize("NFC", a or "")).strip()
    b = re.sub(r"[ \t\u3000]+", " ", unicodedata.normalize("NFC", b or "")).strip()
    return a == b


# --------------------------------------------------------------------------
# Document model: paragraphs -> sentences, with offsets and separators
# --------------------------------------------------------------------------

_ABBREV = re.compile(
    r"\b(?:Fig|Figs|Fig\.|Equ|Eq|Eqs|Tab|Tabs|Ref|Refs|No|Nos|vs|etc|al|e\.g|i\.e|"
    r"cf|approx|ca|Dr|Mr|Mrs|Ms|Prof|St|Univ|Dept|Inc|Ltd|Co|Corp|Vol|Vols|Ch|Chap|"
    r"Sec|Sect|Suppl|Supp|et\s+al)\.",
    re.IGNORECASE,
)
_DECIMAL = re.compile(r"(?<![\d.])\d+\.\d+")
_URL = re.compile(r"https?://[^\s)]+|www\.[^\s)]+")


def _mask(text):
    """Replace fragile spans with unique placeholders (no sentence punctuation)."""
    store = []

    def sub(m):
        store.append(m.group(0))
        return "\u0001%d\u0001" % (len(store) - 1)

    for pat in (_URL, _DECIMAL, _ABBREV):
        text = pat.sub(sub, text)
    return text, store


def _unmask(text, store):
    if "\u0001" not in text:
        return text

    def sub(m):
        index = int(m.group(1))
        return store[index] if 0 <= index < len(store) else m.group(0)

    return re.sub(r"\u0001(\d+)\u0001", sub, text)


_SENT_BOUND = re.compile(
    r"[。！？]+[”’」』）)]*"
    r"|[!?]+[”’\"')]*"
    r"|\.(?=[ \t]+[A-Z0-9\u4e00-\u9fff\(\"“\[]|[ \t]*$)"
)


def split_sentences(text):
    """Split one paragraph into sentences, keeping terminal punctuation.

    Returns a list of dicts: {"text": sentence without trailing whitespace,
    "sep": whitespace that followed it}.
    """
    masked, store = _mask(text)
    out = []
    start = 0
    for m in _SENT_BOUND.finditer(masked):
        end = m.end()
        if end <= start:
            continue
        piece = masked[start:end]
        if not piece.strip():
            start = end
            continue
        # trailing whitespace belongs to the separator, not the sentence
        sep_match = re.match(r"[ \t]*", masked[end:])
        sep = sep_match.group(0) if sep_match else ""
        out.append({"text": piece, "sep": sep})
        start = end + len(sep)
    if start < len(masked):
        tail = masked[start:]
        if tail.strip():
            out.append({"text": tail, "sep": ""})
    for item in out:
        item["text"] = _unmask(item["text"], store)
        item["sep"] = _unmask(item["sep"], store) if "\u0001" in item["sep"] else item["sep"]
    if not out:
        out = [{"text": text, "sep": ""}]
    return out


_HEADING = re.compile(
    r"^\s*(?:#{1,6}\s+|\d+(?:\.\d+)*[.、)]\s+|"
    r"[一二三四五六七八九十]+[、.]\s*|"
    r"\\(?:part|chapter|section|subsection|subsubsection)\*?\{)"
)
_BLOCK = re.compile(
    r"^\s*(?:```|~~~|\$\$|\\begin\{|\\\[|\\documentclass|\\usepackage|"
    r"\\newcommand|\\def\b|\\bibliography\{|\\end\{)"
)


def classify_paragraph(text):
    if _BLOCK.match(text):
        return "block"
    first = text.strip().splitlines()[0] if text.strip() else ""
    if _HEADING.match(first):
        return "heading"
    return "paragraph"


def parse_document(text):
    """Split a document into paragraphs and sentences with source offsets."""
    parts = re.split(r"(\n[ \t]*\n)", text)
    paragraphs = []
    cursor = 0
    para_no = 0
    for idx, part in enumerate(parts):
        if idx % 2 == 1:  # separator
            cursor += len(part)
            continue
        if part == "":
            continue
        kind = classify_paragraph(part)
        sentences = []
        sent_no = 0
        local = 0
        raw_sentences = ([{"text": part, "sep": ""}] if kind == "heading"
                         else split_sentences(part))
        for sent in raw_sentences:
            sent_no += 1
            start = part.find(sent["text"], local)
            if start < 0:
                start = local
            end = start + len(sent["text"])
            local = end
            sentences.append(
                {
                    "id": "p%ds%d" % (para_no + 1, sent_no),
                    "para": para_no + 1,
                    "kind": kind,
                    "text": sent["text"],
                    "sep": sent["sep"],
                    "start": cursor + start,
                    "end": cursor + end,
                }
            )
        if not sentences:
            continue
        # separator between paragraphs (except at the very end)
        para_sep = ""
        if idx + 1 < len(parts) and parts[idx + 1]:
            para_sep = parts[idx + 1]
        paragraphs.append(
            {
                "index": para_no + 1,
                "kind": kind,
                "text": part,
                "sep": para_sep,
                "sentences": sentences,
            }
        )
        cursor += len(part)
        para_no += 1
    return paragraphs


def all_sentences(paragraphs):
    return [s for p in paragraphs for s in p["sentences"]]


# --------------------------------------------------------------------------
# Protected-span extraction
# --------------------------------------------------------------------------

MATH_PATTERNS = [
    r"\$\$.+?\$\$",
    r"\$[^$\n]+?\$",
    r"\\\(.+?\\\)",
    r"\\\[.+?\\\]",
    r"\\begin\{[^}]+\}.*?\\end\{[^}]+\}",
]

CITATION_PATTERNS = [
    r"\[\s*\d+(?:\s*[–\-−,;]\s*\d+)*\s*\]",
    r"\(\s*[A-Z][A-Za-z\-']+(?:\s+et\s+al\.?)?"
    r"(?:\s*(?:,|and|&)\s*[A-Z][A-Za-z\-']+)*\s*,\s*\d{4}[a-z]?\s*\)",
    r"[A-Z][A-Za-z\-']+\s+et\s+al\.?\s*\(\s*\d{4}[a-z]?\s*\)",
    r"文献\s*\[\s*\d+\s*\]",
    r"\\(?:cite|citep|citet|parencite|textcite|autocite|footcite)\*?"
    r"(?:\[[^\]]*\])*\{[^}]*\}",
]

REF_PATTERNS = [
    r"\b(?:Fig(?:ure)?s?|Tab(?:le)?s?|Eq(?:uation)?s?|Sect(?:ion)?s?|Secs?|"
    r"Appendix|Appendices|Supplementary\s+(?:Fig(?:ure)?s?|Tables?))"
    r"\.?\s*[A-Z]?\d+[A-Za-z]?(?:\s*[–\-]\s*\d+)?",
    r"\b(?:Eqs?|Equations?)\.?\s*\(\s*\d+\s*\)",
    r"(?:图|表|式|章节)\s*\d+(?:[.\-]\d+)*[A-Za-z]?",
    r"式\s*[（(]\s*\d+\s*[）)]",
    r"\\(?:ref|eqref|autoref|cref|Cref|pageref)\{[^}]*\}",
]

NUMBER_RE = re.compile(
    r"(?<![\w.])[-−–]?\d+(?:,\d{3})*(?:\.\d+)?"
    r"(?:\s*[×x]\s*10\s*\^?\s*[-−]?\d+)?\s*%?"
)

UNIT_RE = re.compile(
    r"(?<![A-Za-z])"
    r"(?:mg|kg|μg|µg|ng|g|mL|ml|μL|µL|uL|dL|L|cm|mm|μm|µm|nm|km|m|"
    r"ms|μs|µs|s|min|h|hr|d|Hz|kHz|MHz|GHz|eV|keV|MeV|GeV|"
    r"K|°C|℃|°F|Pa|kPa|MPa|GPa|N|mN|kN|J|kJ|MJ|W|kW|MW|mW|"
    r"V|mV|kV|A|mA|μA|Ω|kΩ|MΩ|dB|rpm|Da|kDa|bp|kb|"
    r"M|mM|μM|µM|nM|pM|mol|mmol|μmol|ppm|ppb|vol%|wt%|at%|"
    r"Torr|bar|atm|psi|Å)"
    r"(?![A-Za-z])"
)

UNIT_ALIASES = {"µ": "μ", "℃": "°C", "ml": "mL", "ul": "uL"}


def _find_all(patterns, text):
    found = []
    for pat in patterns:
        for m in re.finditer(pat, text):
            found.append((m.start(), m.end(), m.group(0)))
    return found


def _mask_spans(text, spans):
    chars = list(text)
    for start, end, _ in spans:
        for i in range(start, end):
            chars[i] = "\u0001"
    return "".join(chars)


def extract_spans(text):
    """Extract protected spans from a sentence.

    Returns dict with lists: math, citations, refs, numbers, units.
    """
    math = _find_all(MATH_PATTERNS, text)
    rest = _mask_spans(text, math)
    cites = _find_all(CITATION_PATTERNS, rest)
    rest2 = _mask_spans(rest, cites)
    refs = _find_all(REF_PATTERNS, rest2)
    rest3 = _mask_spans(rest2, refs)
    numbers = [m.group(0) for m in NUMBER_RE.finditer(rest3)]
    units = []
    for m in UNIT_RE.finditer(rest3):
        unit = m.group(0)
        unit = "".join(UNIT_ALIASES.get(ch, ch) for ch in unit)
        units.append(unit)
    return {
        "math": [s[2] for s in math],
        "citations": [norm_citation(s[2]) for s in cites],
        "refs": [norm_ref(s[2]) for s in refs],
        "numbers": [norm_number(n) for n in numbers if n.strip()],
        "units": units,
    }


def norm_citation(text):
    value = norm_ws(text)
    value = value.replace("–", "-").replace("−", "-")
    value = re.sub(r"\[\s*", "[", value)
    value = re.sub(r"\s*\]", "]", value)
    value = re.sub(r"\s*([,;\-])\s*", r"\1", value)
    value = re.sub(r"\(\s*", "(", value)
    value = re.sub(r"\s*\)", ")", value)
    value = re.sub(r"\s*,\s*", ", ", value)
    return value


def norm_ref(text):
    value = norm_ws(text)
    value = value.replace("Figure", "Fig").replace("Figures", "Figs")
    value = value.replace("Table", "Tab").replace("Tables", "Tabs")
    value = value.replace("Equation", "Eq").replace("Equations", "Eqs")
    value = value.replace("Section", "Sec").replace("Sections", "Secs")
    value = value.replace("Fig.", "Fig").replace("Tab.", "Tab").replace("Eq.", "Eq")
    value = re.sub(r"\s+", " ", value)
    return value


def norm_number(text):
    value = text.replace("−", "-").replace("–", "-")
    value = re.sub(r"(?<=\d)\.\s+(?=\d)", ".", value)
    value = re.sub(r"(?<=\d)\s+\.\s*(?=\d)", ".", value)
    value = re.sub(r"\s+", "", value)
    value = re.sub(r"(?<=\d),(?=\d{3}\b)", "", value)
    value = value.replace("x10", "×10").replace("X10", "×10")
    return value


def multiset(values):
    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def diff_multiset(a, b):
    """Return (only_in_a, only_in_b) for two value lists."""
    ca, cb = multiset(a), multiset(b)
    only_a, only_b = [], []
    for key in sorted(set(ca) | set(cb)):
        delta = ca.get(key, 0) - cb.get(key, 0)
        if delta > 0:
            only_a.extend([key] * delta)
        elif delta < 0:
            only_b.extend([key] * (-delta))
    return only_a, only_b


# --------------------------------------------------------------------------
# Claim strength, causality, negation, quantifiers
# --------------------------------------------------------------------------

HEDGE_EN = {
    5: ["prove", "proves", "proved", "proven", "demonstrate", "demonstrates",
        "demonstrated", "establish", "establishes", "established", "confirm",
        "confirms", "confirmed", "necessarily", "always", "never", "impossible",
        "rules out"],
    4: ["show", "shows", "showed", "shown", "indicate", "indicates", "indicated",
        "reveal", "reveals", "revealed", "significantly", "significant",
        "strongly", "consistently", "clearly", "unambiguously", "robustly",
        "substantially"],
    3: ["suggest", "suggests", "suggested", "support", "supports", "supported",
        "associate", "associated", "association", "correlate", "correlated",
        "correlation", "link", "linked", "tend", "tends", "tended", "generally",
        "typically", "likely"],
    2: ["may", "might", "could", "can", "appear", "appears", "appeared", "seem",
        "seems", "seemed", "possible", "possibly", "potential", "potentially",
        "plausibly", "plausible", "perhaps", "presumably", "probably", "be able to",
        "expected", "is expected to", "are expected to", "anticipate",
        "anticipated", "foresee", "foreseen"],
    1: ["unclear", "unknown", "tentative", "speculative", "preliminary",
        "remains to be", "warrants further", "further study", "not yet",
        "has not been established", "remains an open question"],
}

HEDGE_ZH = {
    5: ["证明", "证实", "确立", "必然", "总是", "从不", "不可能", "确定无疑", "毋庸置疑"],
    4: ["表明", "显示", "揭示", "显著", "强烈", "一致地", "明确", "大幅", "充分说明"],
    3: ["提示", "支持", "相关", "关联", "倾向于", "一般", "通常", "可能有助于", "有助于"],
    2: ["可能", "或许", "也许", "似乎", "大概", "有望", "预期", "潜在", "推测", "初步判断"],
    1: ["尚不清楚", "尚不明确", "有待", "初步", "需要进一步", "尚未", "暂无定论", "有待验证"],
}

CAUSAL_EN = ["cause", "causes", "caused", "causing", "lead to", "leads to", "led to",
             "result in", "results in", "resulted in", "due to", "because of",
             "driven by", "drives", "responsible for", "induce", "induces",
             "induced", "trigger", "triggers", "triggered", "produce", "produces",
             "produced", "give rise to", "gives rise to"]
ASSOC_EN = ["associate", "associated", "association", "correlate", "correlated",
            "correlation", "linked", "link", "related", "relationship", "connected",
            "accompanied by", "co-occur"]
CAUSAL_ZH = ["导致", "引起", "造成", "归因于", "由于", "驱动", "决定", "促使", "引发"]
ASSOC_ZH = ["相关", "关联", "伴随", "有关", "联系", "同步变化"]

NEG_EN = re.compile(
    r"\b(?:not|no|never|none|neither|nor|without|cannot|can't|don't|doesn't|"
    r"didn't|isn't|aren't|wasn't|weren't|fail(?:s|ed)?\s+to|"
    r"in\s+the\s+absence\s+of|absence\s+of|lacking|free\s+of)\b",
    re.IGNORECASE,
)
NEG_ZH = re.compile(r"[不未无非没]|尚未|并未|无法|缺乏")

COMPLETION_EN = re.compile(
    r"\b(?:have|has|had)\s+(?:already\s+)?(?:been\s+)?(?:completed|finished|done|achieved|"
    r"established|developed|conducted|performed|built|measured|found)\b|"
    r"\b(?:was|were|is|are)\s+(?:completed|conducted|performed|measured|observed)\b|"
    r"\b(?:we|our\s+group|the\s+team|the\s+authors)\s+(?:have\s+|had\s+)?"
    r"(?:completed|conducted|performed|established|verified)\b",
    re.IGNORECASE,
)
COMPLETION_ZH = re.compile(r"已完成|已实现|已建立|已验证|已获得|已经|已开展|已进行")
FUTURE_EN = re.compile(
    r"\bwill\b|\bshall\b|\bplan(?:s|ned)?\s+to\b|\bintend(?:s|ed)?\s+to\b|"
    r"\baim(?:s)?\s+to\b|\bis\s+expected\s+to\b",
    re.IGNORECASE,
)
FUTURE_ZH = re.compile(r"拟|将|计划|有望|预计|预期")

QUANT_EN = {
    "all", "any", "each", "every", "most", "more", "less", "few", "fewer",
    "several", "many", "some", "only", "at least", "at most", "up to",
    "approximately", "about", "nearly", "almost", "majority", "minority",
    "none", "both", "either", "neither", ">", "<", "≥", "≤", "≈",
    "a subset of", "subset of", "the majority of", "a minority of",
    "a number of", "numerous", "a few",
}
QUANT_ZH = {
    "所有", "全部", "各", "每", "多数", "大多数", "部分", "少量", "若干",
    "一些", "仅", "只", "至少", "至多", "约", "左右", "以上", "以下",
    "大量", "少数", "绝大多数", "极少数",
}
QUANT_CANON = {
    "a subset of": "some", "subset of": "some",
    "the majority of": "most", "majority": "most",
    "a minority of": "few", "minority": "few",
    "a number of": "several", "numerous": "many", "a few": "few",
}

# Opposite-direction pairs: flipping one side to the other reverses the claim.
POLARITY_PAIRS = {
    "increase/decrease": (
        r"\b(?:increase[sd]?|increasing|rise[s]?|rising|rose|grow[s]?|growing|grew|"
        r"higher|greater|larger)\b",
        r"\b(?:decrease[sd]?|decreasing|decline[sd]?|declining|lower|lowered|"
        r"reduce[sd]?|reducing|drop[s]?|dropped|smaller|lesser)\b",
    ),
    "improve/worsen": (
        r"\b(?:improve[sd]?|improving|enhance[sd]?|enhancing|better)\b",
        r"\b(?:worsen[sd]?|worsening|deteriorat(?:e[sd]?|ing)|worse)\b",
    ),
    "effective/ineffective": (r"\beffective\b", r"\bineffective\b"),
    "efficient/inefficient": (r"\befficient\b", r"\binefficient\b"),
    "significant/insignificant": (r"\bsignificant\b", r"\b(?:insignificant|non-significant)\b"),
    "able/unable": (r"\bable\s+to\b", r"\bunable\s+to\b"),
    "consistent/inconsistent": (r"\bconsistent\s+with\b", r"\binconsistent\s+with\b"),
    "more/less": (r"\bmore\b", r"\bless\b"),
    "zh-increase/decrease": (
        r"(?:提高|增加|上升|升高|增大|增强|促进|改善|高于|更多|加快)",
        r"(?:降低|减少|下降|减小|减弱|抑制|恶化|低于|更少|减慢)",
    ),
    "zh-effective/ineffective": (r"有效", r"无效"),
    "zh-significant/insignificant": (r"显著", r"不显著"),
    "zh-consistent/inconsistent": (r"一致", r"不一致"),
}


def polarity_profile(text):
    """Return {pair: 'pos'|'neg'|'both'|None} for opposite-direction pairs."""
    result = {}
    for name, (pos, neg) in POLARITY_PAIRS.items():
        has_pos = re.search(pos, text, re.IGNORECASE) is not None
        has_neg = re.search(neg, text, re.IGNORECASE) is not None
        if has_pos and has_neg:
            result[name] = "both"
        elif has_pos:
            result[name] = "pos"
        elif has_neg:
            result[name] = "neg"
        else:
            result[name] = None
    return result


def _match_terms(text, terms):
    low = text.lower()
    hit = []
    for term in terms:
        if re.search(r"[a-z]", term):
            if re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", low):
                hit.append(term)
        elif term in text:
            hit.append(term)
    return hit


def hedge_profile(text):
    target = strip_presentational(text)
    levels = {}
    markers = []
    for level, terms in HEDGE_EN.items():
        for term in _match_terms(target, terms):
            levels[term] = level
            markers.append(term)
    for level, terms in HEDGE_ZH.items():
        for term in _match_terms(target, terms):
            levels[term] = level
            markers.append(term)
    if not markers:
        return 0, []
    return min(levels.values()), sorted(set(markers))


def causal_profile(text):
    causal = _match_terms(text, CAUSAL_EN) + [t for t in CAUSAL_ZH if t in text]
    assoc = _match_terms(text, ASSOC_EN) + [t for t in ASSOC_ZH if t in text]
    if causal and not assoc:
        return "causal", causal
    if assoc and not causal:
        return "association", assoc
    if causal and assoc:
        return "mixed", causal + assoc
    return "neutral", []


def negation_count(text):
    return len(NEG_EN.findall(text)) + len(NEG_ZH.findall(text))


def temporal_profile(text):
    """Detect completed-work vs forward-looking markers (grant/thesis safety)."""
    return {
        "completion": bool(COMPLETION_EN.search(text) or COMPLETION_ZH.search(text)),
        "future": bool(FUTURE_EN.search(text) or FUTURE_ZH.search(text)),
    }


def quantifier_set(text):
    low = text.lower()
    found = set()
    for token in QUANT_EN:
        if token in {">", "<", "≥", "≤", "≈"}:
            if token in text:
                found.add(token)
        elif " " in token:
            if token in low:
                found.add(token)
        elif re.search(r"(?<![a-z])" + re.escape(token) + r"(?![a-z])", low):
            found.add(token)
    for token in QUANT_ZH:
        if token in text:
            found.add(token)
    return {QUANT_CANON.get(token, token) for token in found}


# --------------------------------------------------------------------------
# Edit-row normalisation (tolerant to common agent output variants)
# --------------------------------------------------------------------------

TYPE_ALIASES = {
    "syntax": "grammar", "grammatical": "grammar", "grammer": "grammar",
    "spelling": "format", "punctuation": "format", "typography": "format",
    "wording": "usage", "collocation": "usage", "word choice": "usage",
    "style": "register", "tone": "register", "formality": "register",
    "term": "terminology", "terms": "terminology", "consistency": "terminology",
    "sentence": "clarity", "conciseness": "clarity", "redundancy": "clarity",
    "translation": "translationese", "chinglish": "translationese",
    "none": "no-change", "keep": "no-change", "unchanged": "no-change",
    "no change": "no-change",
}


def normalize_type(raw):
    value = str(raw or "").strip().lower().replace("_", "-")
    value = TYPE_ALIASES.get(value, value)
    if value in {"grammar", "usage", "register", "terminology", "clarity",
                 "format", "translationese", "no-change"}:
        return value
    return value


def normalize_id(raw):
    """Map p1s2 / 1-2 / 1.2 / P1_S2 to the canonical p1s2."""
    value = str(raw or "").strip().lower()
    match = re.match(r"^p?\s*(\d+)\s*[-_.: ]?\s*s?\s*(\d+)$", value)
    if match:
        return "p%ds%d" % (int(match.group(1)), int(match.group(2)))
    return value


# --------------------------------------------------------------------------
# Presentational verbs ("Figure 2 shows ...") are not claim hedges
# --------------------------------------------------------------------------

_PRESENT_EN = re.compile(
    r"\b(?:Fig(?:ure)?s?|Tables?|Tab\.?|Eqs?|Equations?|Sections?|Sec\.?|"
    r"Supplementary\s+Fig(?:ure)?s?)\s*[A-Z]?\d*[A-Za-z]?\s*[:\-–]?\s*"
    r"(?:shows?|showed|shown|indicates?|indicated|displays?|displayed|"
    r"illustrates?|illustrated|presents?|presented|reports?|reported)\b",
    re.IGNORECASE,
)
_PRESENT_ZH = re.compile(
    r"(?:图|表|式)\s*\d+[A-Za-z]?\s*(?:显示|表明|给出|展示|说明|可见)"
)


def strip_presentational(text):
    return _PRESENT_ZH.sub(" ", _PRESENT_EN.sub(" ", text))


def abbreviation_list(text):
    return sorted(set(re.findall(r"\b[A-Z][A-Z0-9]{1,7}\b", text)))


def count_term(text, term, ignore_case=True):
    """Count a term without matching inside longer Latin words (CNN vs CNNs)."""
    if not term:
        return 0
    if re.search(r"[A-Za-z]", term):
        flags = re.IGNORECASE if ignore_case else 0
        pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
        return len(re.findall(pattern, text, flags))
    return text.count(term)


def load_edits(work):
    """Read edits.jsonl, falling back to an edits.json array/object.

    Common agent key variants (text/new_text for revised, explanation/why for
    reason, sentence_id/location for id) are normalised here.
    """
    rows = [row for row in read_jsonl(os.path.join(work, "edits.jsonl"))
            if isinstance(row, dict)]
    if not rows:
        data = read_json(os.path.join(work, "edits.json"), None)
        if isinstance(data, dict):
            data = data.get("edits") or data.get("changes")
        if isinstance(data, list):
            rows = [row for row in data if isinstance(row, dict)]
    normalised = []
    for row in rows:
        row = dict(row)
        if not row.get("id"):
            for key in ("sentence_id", "location", "sentence", "index"):
                if row.get(key):
                    row["id"] = row[key]
                    break
        if "revised" not in row:
            for key in ("text", "new_text", "revised_text", "polished", "revision"):
                if isinstance(row.get(key), str):
                    row["revised"] = row[key]
                    break
        if not row.get("reason"):
            for key in ("explanation", "why", "note", "comment"):
                if row.get(key):
                    row["reason"] = row[key]
                    break
        normalised.append(row)
    return normalised


def normalize_terms(data):
    """Accept {"terms":[...]} or a bare array; return {"terms":[...]}."""
    if isinstance(data, list):
        return {"terms": [item for item in data if isinstance(item, dict)]}
    if isinstance(data, dict):
        terms = data.get("terms") or data.get("glossary") or []
        if isinstance(terms, list):
            return {"terms": [item for item in terms if isinstance(item, dict)]}
        return {"terms": []}
    return {"terms": []}


# --------------------------------------------------------------------------
# Glossaries / style rules
# --------------------------------------------------------------------------


def style_rules_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "style-rules.json")


def load_style_rules():
    data = read_json(style_rules_path(), {"rules": []})
    return data.get("rules", [])


def apply_style_rules(text, rules, language="mixed"):
    hits = []
    for rule in rules:
        lang = rule.get("language", "any")
        if lang != "any" and language != "mixed" and lang != language:
            continue
        try:
            for m in re.finditer(rule["pattern"], text, re.IGNORECASE):
                hits.append(
                    {
                        "rule": rule.get("id", "style"),
                        "severity": rule.get("severity", "warn"),
                        "match": m.group(0),
                        "message": rule.get("message", ""),
                        "suggestion": rule.get("suggestion", ""),
                    }
                )
        except re.error:
            continue
    return hits


# --------------------------------------------------------------------------
# Case intake helpers
# --------------------------------------------------------------------------

TEXT_KEY_PRIORITY = [
    "source_text", "text", "content", "manuscript", "draft", "document",
    "article", "paper_text", "abstract", "body", "原文", "正文", "稿件",
    "polish_target", "input_text", "target_text",
]
CONTRACT_KEY_HINTS = ("output_contract", "output", "deliverable", "expected_output", "schema")


def walk_strings(obj, path=""):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for key, value in obj.items():
            yield from walk_strings(value, path + "." + str(key) if path else str(key))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from walk_strings(value, "%s[%d]" % (path, i))


def text_score(path, value):
    key = path.split(".")[-1].lower()
    score = 0
    for i, hint in enumerate(TEXT_KEY_PRIORITY):
        if hint in key:
            score = max(score, 100 - i)
            break
    if len(value) > 200:
        score += 20
    if len(value) > 800:
        score += 10
    if re.search(r"[。！？]", value):
        score += 5
    if re.search(r"[A-Za-z]{4,}\s+[A-Za-z]{3,}", value):
        score += 5
    if "{" in value and "}" in value and "output_contract" in key:
        score -= 80
    if "instruction" in key or "reason" in key or "note" in key:
        score -= 40
    return score


def find_source_texts(case):
    candidates = []
    for path, value in walk_strings(case):
        if len(value.strip()) < 8:
            continue
        candidates.append((text_score(path, value), path, value))
    if not candidates:
        return [], []
    candidates.sort(key=lambda item: item[0], reverse=True)
    best = candidates[0][0]
    selected = [(path, value) for score, path, value in candidates if score >= max(60, best - 15)]
    # keep at most 4 distinct top-level sources
    seen = set()
    unique = []
    for path, value in selected:
        root = path.split(".")[0]
        if root in seen:
            continue
        seen.add(root)
        unique.append((path, value))
        if len(unique) >= 4:
            break
    return unique, candidates


def parse_contract(case):
    """Extract required output field names from a case definition."""
    fields = []
    raw = None

    def collect(value):
        if isinstance(value, str):
            if re.match(r"^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff\-]*$", value):
                fields.append(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict) and (item.get("name") or item.get("field") or item.get("key")):
                    collect(item.get("name") or item.get("field") or item.get("key"))
                else:
                    collect(item)
        elif isinstance(value, dict):
            nested = False
            for hint in ("required_fields", "required", "fields", "keys"):
                if hint in value:
                    collect(value[hint])
                    nested = True
            if not nested:
                for key in value:
                    if re.match(r"^[A-Za-z_\u4e00-\u9fff][\w\u4e00-\u9fff\-]*$", str(key)):
                        fields.append(str(key))

    if isinstance(case, dict):
        for key, value in case.items():
            if any(hint in key.lower() for hint in CONTRACT_KEY_HINTS):
                raw = value
                collect(value)
    ordered = []
    for field in fields:
        if field not in ordered:
            ordered.append(field)
    return ordered, raw


def detect_register(case, task_text=""):
    blob = (task_text + " " + json.dumps(case, ensure_ascii=False)).lower()
    table = [
        ("referee-response", ["referee", "审稿回复", "response to reviewer", "rebuttal", "response letter"]),
        ("grant", ["grant", "proposal", "基金", "申请书", "申请书", "funding"]),
        ("abstract", ["abstract", "摘要"]),
        ("thesis", ["thesis", "dissertation", "学位论文", "毕业论文"]),
        ("conference", ["conference", "会议论文", "proceedings"]),
        ("journal", ["journal", "期刊", "manuscript", "论文"]),
    ]
    for name, keys in table:
        if any(key in blob for key in keys):
            return name
    return "unknown"


def detect_language(text):
    cjk = len(re.findall(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cjk and latin:
        if cjk > latin * 0.6:
            return "zh"
        if latin > cjk * 0.6:
            return "en"
        return "mixed"
    return "zh" if cjk else "en"


# --------------------------------------------------------------------------
# Ordering / small utilities
# --------------------------------------------------------------------------


def ordered_sentences(intake_sentences):
    return sorted(intake_sentences, key=lambda s: s.get("start", 0))


def short(text, limit=160):
    text = display_ws(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def main_guard():
    if sys.version_info < (3, 8):
        sys.stderr.write("Python 3.8+ required\n")
        return False
    return True
