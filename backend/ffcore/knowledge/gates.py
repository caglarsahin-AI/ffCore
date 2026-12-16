"""Quality gates 1 and 2 and the data dump detector (brief 04 D1). Pure rules: no model, no I/O.

Adapted from PayCore `ingest/gates.py`, thresholds as measured there (`config.py` gate_*):
  min document 30 tokens · min chunk 20 tokens · min stopword ratio 0,05 · no_prose flag from
  2000 characters · code lines > 0,5 · link lines > 0,6 (boilerplate) · data dump from 20 lines
  with a 0,6 line share · structure character density 0,15.
Changes for FFCore: the Atlassian rules (Confluence `status`, Jira `unresolved`, label templates)
stay with the source connectors (16); the language rule takes ALLOWED_LANGUAGES (tr, en)
instead of "Turkish or nothing" (brief 04: Turkish-only had dropped 25 % of PayCore's technical
pages).

Each gate returns (status, reason); nothing is deleted. `skipped` = not indexed, `flagged` =
indexed but reported. Kapı 1 rejecting is final; Kapı 2 never undoes it (`combine`).
"""

import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from ffcore.knowledge.chunking import approx_tokens
from ffcore.knowledge.normalize import fix_unicode

OK, FLAGGED, SKIPPED = "ok", "flagged", "skipped"
Verdict = tuple[str, str | None]


@dataclass(frozen=True)
class GateThresholds:
    min_doc_tokens: int = 30
    min_chunk_tokens: int = 20
    min_stopword_ratio: float = 0.05
    no_prose_flag_chars: int = 2000
    max_code_ratio: float = 0.5
    max_link_ratio: float = 0.6
    # A table in words is kept from this size: rows with its header, different words (04-9).
    table_min_rows: int = 3
    table_min_words: int = 10
    data_min_lines: int = 20
    data_line_ratio: float = 0.6
    # Texts shorter than this have no measurable language (PayCore: 40 words).
    language_min_words: int = 40


DEFAULT = GateThresholds()

# Short, high-frequency function words: their density separates prose from tables, link lists,
# logs and code (PayCore list, tuned there by hand).
TR_STOPWORDS = frozenset(
    """
    acaba ama ancak artık asla aslında az bana bazı belki ben beni benim bile bir biraz birçok biri
    birkaç birşey biz bize bizi bizim bu buna bunda bundan bunlar bunu bunun burada çok çünkü da
    daha de defa değil diğer diye dolayı eğer en fakat gibi hangi hangisi hani hem hep hepsi her
    herkes hiç hiçbir için ile ise işte kadar karşın kendi kez ki kim kime kimi mi mu mü nasıl ne
    neden nerede nereye niçin niye o olan olarak oldu olduğu olmak olsa olsun olur ona onda ondan
    onlar onu onun orada öyle sanki sen senin siz sizin sonra şey şöyle şu şuna şunu tarafından tüm
    üzere var ve veya ya yani yine yoksa
    """.split()  # noqa: SIM905 - a hand-tuned word list reads as text
)
EN_STOPWORDS = frozenset(
    """
    a an and are as at be been but by can for from has have if in is it its of on or that the
    their there they this to was were will with would you your
    """.split()  # noqa: SIM905
)
STOPWORDS = {"tr": TR_STOPWORDS, "en": EN_STOPWORDS}

_LETTERS = re.compile(r"[^\W\d_]+")
_CODE_LINE = re.compile(
    r"^\s*(?:[{}\[\]();]|//|#|--|<\w|import |from \w|def |class |select |insert |update |"
    r"at [\w.$]+\(|Caused by:|Exception|Traceback|\w+Error\b|\d{4}-\d{2}-\d{2}[ T]\d{2}:)",
    re.I,
)
# A Markdown heading: `#`…`######`, space, text. `#include`, `#!/bin/sh` and a bare `#` are not.
_HEADING_LINE = re.compile(r"^\s*#{1,6}\s+\S")
_LINK_LINE = re.compile(r"^\s*[-*]?\s*(?:\[[^\]]*\]|https?://\S+)")
# Markdown tables (04-9). In a cell `[PERSON]` is a mask token, not a link.
_LINK_CELL = re.compile(r"!?\[[^\]]*\]\(|https?://")
_CELL_BORDER = re.compile(r"(?<!\\)\|")
_RULE_CELL = re.compile(r":?-+:?")
_QUOTE = re.compile(r"^\s*(?:>\s*)*")  # a table in a Confluence panel stands in a quote
_CELL_LINES = 10  # a cell with line breaks spans fewer lines than this
_ADDRESS = re.compile(r"\]\([^)\s]{0,2000}\)|https?://\S+")
_TIME_CELL = re.compile(r"\[?(?:\d{4}-\d{2}-\d{2}|\d{2}[./-]\d{2}[./-]\d{4})?[ T]?\d{2}:\d{2}")
_LEVEL_CELL = re.compile(r"\[?(?:INFO|WARN|WARNING|ERROR|DEBUG|TRACE|FATAL)\]?", re.I)
# Lines that are not running text, the mask tokens of the text filter (`[PERSON]`) and bare
# addresses: they carry no function words and diluted the ratio of a short record (04-6,
# FOLLOWUP-286).
_FIELD_LINE = re.compile(r"^\s*[-*+]\s+(?:\*\*)?[^\W\d_][\w /()-]{0,38}(?:\*\*)?:(?:\*\*)?(?:\s|$)")
_NOT_WORDS = re.compile(r"\[[A-Z][A-Z0-9_]+\](?!\()|https?://\S+")
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
# The endings of a Turkish finite verb, the last word of a Turkish sentence: past (`-dı`, with
# its consonant harmony, so that `fiyatı` is not one), `-yor`, `-mış`, `-acak`, `-malı`, `-maz`,
# `-dır`, passive and ability aorist, the polite requests, and the request written as a noun
# (`yetki tanımlanması.`; the long stem keeps `firması` out).
_TR_VERB = re.compile(
    r"(?:\w(?:[fstkçşhp]t|[^\W\d_fstkçşhp]d)[ıiuü](?:m|k|n[ıiuü]z|l[ae]r)?"
    r"|\wyor(?:um|uz|sun|sunuz|lar|du|dum|duk|lardı)?"
    r"|\wm[ıiuü]ş(?:t[ıiuü]r?|l[ae]r)?"
    r"|\w[ae]c[ae](?:k(?:t[ıi]r?|l[ae]r)?|ğ[ıi][mz])"
    r"|\wm[ae]l[ıi](?:d[ıi]r|y[ıi]z)?|\wm[ae]z(?:l[ae]r)?|\w\w[dt][ıiuü]r"
    r"|\wl[ıiuü]r|\wbilir|gerekir|\w{4}m[ae]s[ıi]|\w[ae]r[ıi][mz]|edin(?:iz)?|yok)$"
)
_TR_LETTERS = frozenset("çğıöşüÇĞİÖŞÜ")
# Letters of everyday Turkish that the other languages of support mail do not have (`ö` and `ü`
# are German too); about every third Turkish word holds one.
_TR_ONLY_LETTERS = frozenset("ğışĞİŞ")
_TR_ONLY_MIN_SHARE = 0.1
_TR_MIN_DIFFERENT_WORDS = 3
# A Turkish case ending after an apostrophe (`ATM'in`, `POS'a`) is not the English word (BUG-294).
_SUFFIX = re.compile(r"(?<=[^\W_])['’][^\W\d_]+")
_TR_ALPHABET = frozenset("abcdefghijklmnopqrstuvwxyzâîûçğıöşü")
_TEMPLATE_TITLE = re.compile(r"^\s*(şablon|template|form örneği|örnek form)\b", re.I)


def tr_lower(text: str) -> str:
    """str.lower is wrong for Turkish: İ → i + U+0307 and I → i instead of ı."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def words(text: str) -> list[str]:
    return [tr_lower(w) for w in _LETTERS.findall(fix_unicode(text))]


def stopword_ratio(text: str, vocabulary: frozenset[str] = TR_STOPWORDS) -> float:
    tokens = words(text)
    if not tokens:
        return 0.0
    return sum(w in vocabulary for w in tokens) / len(tokens)


def running_text(text: str) -> str:
    """The text without headings, `- Field: value` lines, mask tokens and addresses. Tables,
    link titles and code stay: they are content the ratio has to see."""
    kept, fenced = [], False
    for line in text.splitlines():
        if _FENCE_LINE.match(line):
            fenced = not fenced
        elif not fenced and (_HEADING_LINE.match(line) or _FIELD_LINE.match(line)):
            line = ""
        kept.append(line)
    return _NOT_WORDS.sub(" ", "\n".join(kept))


def _foreign_letters(tokens: Iterable[str]) -> bool:
    return not set("".join(tokens)) <= _TR_ALPHABET


def _turkish_letters(text: str) -> bool:
    """Read from the text as written: `tr_lower` turns the `I` of any language into `ı`."""
    return bool(set(fix_unicode(text)) & _TR_LETTERS)


def _turkish_though_diluted(text: str) -> bool:
    """BUG-294: too few function words for a ratio, but Turkish by its letters, and either three
    different Turkish function words (a record mixed with technical English) or at most one
    different English one (`on` is ten, `at` is horse: no evidence of another language)."""
    tokens = words(text)
    found = set(tokens)
    if _foreign_letters(tokens) or not set(fix_unicode(text)) & _TR_ONLY_LETTERS:
        return False
    if len(TR_STOPWORDS & found) >= _TR_MIN_DIFFERENT_WORDS:
        return True
    if len(EN_STOPWORDS & found) > 1:
        return False
    marked = sum(bool(set(w) & _TR_ONLY_LETTERS) for w in _LETTERS.findall(fix_unicode(text)))
    return marked >= len(tokens) * _TR_ONLY_MIN_SHARE


def turkish_sentences(text: str, thresholds: GateThresholds = DEFAULT) -> bool:
    """At least half of the running text's words stand in Turkish sentences, though it may hold
    no listed function word ("Yazıcı sürücüsü yüklendi, test sayfası alındı."; 04-6).

    A sentence stands in one line and its last word has a Turkish verb ending. It has three words
    and a full stop, or five words without one; of those without a full stop only the longest
    per verb counts, so a listing (`<store> … tamamlandı`) is not prose. A repeated sentence
    counts once. A noisy text that passes costs less than a record that is lost: there are no
    further cases for menus and logs."""
    prose = fix_unicode(running_text(text))
    if not _turkish_letters(prose):
        return False
    stopped: set[tuple[str, ...]] = set()
    unstopped: dict[str, int] = {}
    for line in prose.splitlines():
        for sentence in _SENTENCE_END.split(line.strip()):
            written = _LETTERS.findall(sentence)
            found = tuple(tr_lower(w) for w in written)
            if len(found) < 3 or _foreign_letters(found) or not _TR_VERB.search(found[-1]):
                continue
            if written[-1].istitle():  # `Yardım`, `Hesap Soyadı`: a label, not a verb
                continue
            if sentence[-1] in ".!?…":
                stopped.add(found)
            elif len(found) >= 5 and sentence[-1].isalpha():
                unstopped[found[-1]] = max(unstopped.get(found[-1], 0), len(found))
    counted = sum(map(len, stopped)) + sum(unstopped.values())
    return counted > 0 and counted * 2 >= len(words(prose))


def language_allowed(
    text: str, allowed: tuple[str, ...], thresholds: GateThresholds = DEFAULT
) -> bool:
    """The text's dominant function-word language is one of `allowed`.

    Technical Turkish is full of English names, so a page counts as Turkish when its Turkish
    ratio matches the English one or reaches the minimum ratio (PayCore rule); otherwise it is
    English when English function words reach the minimum; anything else is another language.
    The whole text decides when it reaches that minimum. Below it, fields and headings may have
    diluted the words: the whole text or its running text being allowed is enough (04-6).
    A Turkish ending after an apostrophe is no English word, and below the minimum neither one
    chance hit nor technical English around Turkish sentences makes a text foreign (BUG-294).
    These rules only add: a text that passes without them passes (04-7 r1).
    """
    if _language_allowed(text, text, allowed, thresholds):
        return True
    english = _SUFFIX.sub("", text)
    if _language_allowed(text, english, allowed, thresholds):
        return True
    highest = max(stopword_ratio(text, TR_STOPWORDS), stopword_ratio(english, EN_STOPWORDS))
    diluted = highest < thresholds.min_stopword_ratio
    return diluted and "tr" in allowed and _turkish_though_diluted(english)


def _language_allowed(
    text: str, english: str, allowed: tuple[str, ...], thresholds: GateThresholds
) -> bool:
    """`english` is the text in which the English function words are counted."""
    tr, en = stopword_ratio(text, TR_STOPWORDS), stopword_ratio(english, EN_STOPWORDS)
    diluted = max(tr, en) < thresholds.min_stopword_ratio
    if diluted and turkish_sentences(text, thresholds):
        # 04-6: Kapı 2 admits these sentences, so the language is judged here, at any length.
        return "tr" in allowed
    if len(words(text)) < thresholds.language_min_words:
        return True
    if _ratios_allowed(tr, en, allowed, thresholds):
        return True
    prose = running_text(text)
    if not diluted or approx_tokens(prose) < thresholds.min_chunk_tokens:
        return False
    tr = stopword_ratio(prose, TR_STOPWORDS)
    en = stopword_ratio(running_text(english), EN_STOPWORDS)
    return _ratios_allowed(tr, en, allowed, thresholds)


def _ratios_allowed(
    tr: float, en: float, allowed: tuple[str, ...], thresholds: GateThresholds
) -> bool:
    if tr == 0 and en == 0:
        # No function words of either language: no measurable language (a link list, a table,
        # or a language without a list here). Kapı 1 does not judge it; Kapı 2 does
        # (boilerplate, no_prose), as in PayCore.
        return True
    if tr >= en or tr >= thresholds.min_stopword_ratio:
        detected = "tr"
    elif en >= thresholds.min_stopword_ratio:
        detected = "en"
    else:
        detected = "other"
    return detected in allowed


def gate1(
    body: str,
    *,
    title: str,
    duplicate_of: str | None = None,
    has_attachment_text: bool = False,
    allowed_languages: tuple[str, ...] = ("tr", "en"),
    thresholds: GateThresholds = DEFAULT,
) -> Verdict:
    """Document acceptance. Cheap structural rules first, language last, so the report names
    the most specific reason. A short body passes when the document's own attachments carry text.
    """
    body = (body or "").strip()
    if not has_attachment_text:
        if not body:
            return SKIPPED, "empty"
        if approx_tokens(body) < thresholds.min_doc_tokens:
            return SKIPPED, "too_short"
    if _TEMPLATE_TITLE.match(title or ""):
        return SKIPPED, "template"
    if duplicate_of:
        return SKIPPED, f"duplicate_of:{duplicate_of}"
    if body and not language_allowed(body, allowed_languages, thresholds):
        return SKIPPED, "language_not_allowed"
    return OK, None


def _is_code_line(line: str, *, fenced: bool) -> bool:
    """Outside a fence a Markdown heading is not code (Docling keeps headings as lines while it
    joins paragraphs, FOLLOWUP-137), so an unfenced `# text` shell comment is not either. Inside
    a ``` or ~~~ fence the pattern alone decides and `# text` is code."""
    return bool(_CODE_LINE.match(line)) and (fenced or not _HEADING_LINE.match(line))


def _code_lines(lines: list[str]) -> int:
    """Fence lines are not code: the plain-text converter wraps every .txt in one fence. A fence
    that never closes leaves the rest under the in-fence rule (K-137-0006 A′)."""
    count, fenced = 0, False
    for line in lines:
        if _FENCE_LINE.match(line):
            fenced = not fenced
        elif _is_code_line(line, fenced=fenced):
            count += 1
    return count


def text_quality(
    body: str,
    *,
    title: str | None,
    duplicate_of: str | None = None,
    min_tokens: int | None = None,
    thresholds: GateThresholds = DEFAULT,
) -> Verdict:
    """Kapı 2 for a whole converted document or one chunk body (without the breadcrumb)."""
    body = (body or "").strip()
    min_tokens = thresholds.min_chunk_tokens if min_tokens is None else min_tokens
    if not body:
        return SKIPPED, "empty"
    if body.casefold() == (title or "").strip().casefold():
        return SKIPPED, "title_only"
    if approx_tokens(body) < min_tokens:
        return SKIPPED, "too_short"
    if duplicate_of:
        return SKIPPED, f"duplicate_of:{duplicate_of}"
    lines = [line for line in body.splitlines() if line.strip()]
    if sum(map(_is_link_line, lines)) / len(lines) > thresholds.max_link_ratio:
        return SKIPPED, "boilerplate"
    if _code_lines(lines) / len(lines) > thresholds.max_code_ratio:
        return SKIPPED, "code_heavy"
    # Prose-free content: a large definition table is reference material (flag, keep); a small
    # one is noise (PayCore calibration 2026-09-25).
    # FOLLOWUP-145: English prose counts too (Kapı 1 admits both languages).
    if not _has_prose(body, thresholds):
        if len(body) >= thresholds.no_prose_flag_chars:
            return FLAGGED, "no_prose"
        if not turkish_sentences(body, thresholds):
            # 04-9: a chunk is nearly always below that size, so its table is judged as a table.
            if _is_reference_table(_table_rows(lines), thresholds):
                return FLAGGED, "no_prose"
            return SKIPPED, "no_prose"
    return OK, None


def _cells(line: str) -> list[str]:
    """The filled cells of a Markdown table row; none for any other line and for `|---|---|`."""
    row = _QUOTE.sub("", line)
    if not row.startswith("|"):
        return []
    cells = [cell.strip() for cell in _CELL_BORDER.split(row)]
    return [cell for cell in cells if cell and not _RULE_CELL.fullmatch(cell)]


def _is_link_line(line: str) -> bool:
    """A link, or a table row of which most cells are links (04-9: not every table row)."""
    if not _QUOTE.sub("", line).startswith("|"):
        return bool(_LINK_LINE.match(line))
    cells = _cells(line)
    return sum(bool(_LINK_CELL.match(cell)) for cell in cells) * 2 > len(cells)


def _whole_rows(lines: list[str]) -> list[str]:
    """The lines, with a table row that a cell breaks over several lines as one line."""
    out: list[str] = []
    n = 0
    while n < len(lines):
        row, last = lines[n], n
        if _QUOTE.sub("", row).startswith("|") and not row.rstrip().endswith("|"):
            for m in range(n + 1, min(n + _CELL_LINES, len(lines))):
                if _QUOTE.sub("", lines[m]).startswith("|"):
                    break
                if lines[m].rstrip().endswith("|"):
                    row, last = " ".join(lines[n : m + 1]), m
                    break
        out.append(row)
        n = last + 1
    return out


def _table_rows(lines: list[str]) -> list[list[str]]:
    """The cells of the rows when most lines are rows of a table, else nothing."""
    lines = _whole_rows(lines)
    rows = [cells for line in lines if (cells := _cells(line))]
    return rows if len(rows) * 2 > len(lines) else []


def _is_reference_table(rows: list[list[str]], thresholds: GateThresholds) -> bool:
    """A table in words: definitions, parameters, the texts of a diagram. A small table, one that
    repeats itself, and one of numbers or of log lines (a time and a level) are not."""
    if len(rows) < thresholds.table_min_rows:
        return False
    text = _ADDRESS.sub(" ", " ".join(cell for cells in rows for cell in cells))
    if sum(map(str.isdigit, text)) >= sum(map(str.isalpha, text)):
        return False
    logged = sum(
        any(map(_TIME_CELL.match, cells)) and any(map(_LEVEL_CELL.fullmatch, cells))
        for cells in rows
    )
    if logged * 2 > len(rows):
        return False
    different = {word for word in words(text) if len(word) >= 3}
    return len(different) >= thresholds.table_min_words


def _has_prose(body: str, thresholds: GateThresholds) -> bool:
    """Enough function words in the whole text or in its running text (04-6): fields and headings
    around a short record do not count against it.

    In a short running text one chance hit reaches the ratio (Uzbek `o'rnatildi` holds `o`,
    French `en` and `de` are Turkish words too). So it needs two different function words of one
    language and the letters of that language."""
    vocabularies = (TR_STOPWORDS, EN_STOPWORDS)
    if any(stopword_ratio(body, v) >= thresholds.min_stopword_ratio for v in vocabularies):
        return True
    prose = running_text(body)
    tokens = words(prose)
    if _foreign_letters(tokens):
        return False
    return any(
        stopword_ratio(prose, vocabulary) >= thresholds.min_stopword_ratio
        and len(vocabulary & set(tokens)) >= 2
        and (vocabulary is EN_STOPWORDS or _turkish_letters(prose))
        for vocabulary in vocabularies
    )


def document_quality(
    body: str,
    *,
    title: str | None,
    has_attachment_text: bool,
    thresholds: GateThresholds = DEFAULT,
) -> Verdict:
    """Kapı 2 for a whole document (04-6). A body it rejects, whatever the reason, does not take
    the document out when an attachment passed its own Kapı 2: the verdict is `flagged` with the
    body's reason, so the record is indexed and still reported. The chunk gate keeps the weak
    body text out of the index; the attachment's chunks are searched."""
    status, reason = text_quality(
        body, title=title, min_tokens=thresholds.min_doc_tokens, thresholds=thresholds
    )
    if status == SKIPPED and has_attachment_text:
        return FLAGGED, reason
    return status, reason


# --- data dumps: judged by content, not by extension ---

_LOG_LINE = re.compile(
    r"^\s*\[?(?:\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}|\d{2}[./-]\d{2}[./-]\d{4}[ T]\d{2}:\d{2}"
    r"|\d{2}:\d{2}:\d{2}[.,]\d+|(?:INFO|WARN|WARNING|ERROR|DEBUG|TRACE|FATAL)\b)",
    re.I,
)
_TRACE_LINE = re.compile(
    r"^\s*(?:at [\w.$<>]+\(.*\)|Caused by:|Traceback \(most recent call last\)"
    r"|File \".*\", line \d+|[\w.$]+(?:Exception|Error)\b|\.\.\. \d+ more)"
)
_STRUCTURE_CHARS = frozenset('{}[]<>":=,')
_DELIMITERS = (";", "|", "\t", ",")
_STRUCTURE_DENSITY = 0.15
_FENCE_LINE = re.compile(r"^\s*(?:```|~~~)")
_ENCODED_LINE = re.compile(r"^(?:[A-Za-z0-9+/]{40,}={0,2}|[0-9A-Fa-f]{40,})$")


def _is_structured(text: str, lines: list[str], ratio: float, thresholds: GateThresholds) -> bool:
    body = text.strip()
    if body[:1] in "{[":
        try:
            json.loads(body)
            return True
        except ValueError:
            pass
    if stopword_ratio(text) >= thresholds.min_stopword_ratio:
        return False
    if sum(ln.lstrip().startswith("<") for ln in lines) / len(lines) >= ratio:
        return True
    visible = [ch for ch in text if not ch.isspace()]
    return bool(visible) and (
        sum(ch in _STRUCTURE_CHARS for ch in visible) / len(visible) >= _STRUCTURE_DENSITY
    )


def _is_tabular(lines: list[str], ratio: float) -> bool:
    """Records, not reference: most lines split into the same number of fields by one delimiter
    and the fields are mostly digits. Markdown table rows are a document's own tables: kept."""
    rows = [ln for ln in lines if not ln.lstrip().startswith("|")]
    if len(rows) < len(lines) * ratio:
        return False
    digits = sum(ch.isdigit() for ln in rows for ch in ln)
    letters = sum(ch.isalpha() for ln in rows for ch in ln)
    if digits <= letters:
        return False
    for delimiter in _DELIMITERS:
        count, n = Counter(ln.count(delimiter) for ln in rows).most_common(1)[0]
        if count >= 2 and n / len(lines) >= ratio:
            return True
    return False


def data_dump(text: str, thresholds: GateThresholds = DEFAULT) -> str | None:
    """`encoded`, `log`, `stack_trace`, `structured`, `tabular` or None. Stored as
    ("skipped", "data_dump:<kind>"); the owning document is still indexed."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not _FENCE_LINE.match(ln)]
    if len(lines) < thresholds.data_min_lines:
        return None
    ratio = thresholds.data_line_ratio
    if sum(bool(_ENCODED_LINE.match(ln.strip())) for ln in lines) / len(lines) >= ratio:
        return "encoded"
    logs = sum(bool(_LOG_LINE.match(ln)) for ln in lines)
    traces = sum(bool(_TRACE_LINE.match(ln)) for ln in lines)
    if (logs + traces) / len(lines) >= ratio:
        return "log" if logs >= traces else "stack_trace"
    if _is_structured(text, lines, ratio, thresholds):
        return "structured"
    if _is_tabular(lines, ratio):
        return "tabular"
    return None


def combine(gate1_verdict: Verdict, gate2_verdict: Verdict | None) -> Verdict:
    """Final document verdict; each gate keeps its own column, this only reads them."""
    if gate1_verdict[0] == SKIPPED or gate2_verdict is None:
        return gate1_verdict
    if gate2_verdict[0] == SKIPPED:
        return gate2_verdict
    for verdict in (gate1_verdict, gate2_verdict):
        if verdict[0] == FLAGGED:
            return verdict
    return OK, None
