"""Built-in regex recognizers (08-lite): TR national ID, TR phone, TR IBAN, e-mail, card.

Numbers with a check digit are accepted only when the check passes (TC algorithm, mod-97, Luhn).
A card number is also looked for among other digits (FOLLOWUP-316), by groups and known prefixes.
A context word in the 30 characters before a hit raises its score (`context_boost`).
"""

import bisect
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace

from ffcore.guardrails.findings import Finding

CONTEXT_WINDOW = 30
CONTEXT_BONUS = 0.1


def tc_valid(value: str) -> bool:
    """11 digits, first not 0; digit 10 and 11 from the official check algorithm."""
    if len(value) != 11 or not value.isdigit() or value[0] == "0":
        return False
    d = [int(c) for c in value]
    tenth = ((d[0] + d[2] + d[4] + d[6] + d[8]) * 7 - (d[1] + d[3] + d[5] + d[7])) % 10
    return d[9] == tenth and d[10] == sum(d[:10]) % 10


def iban_valid(value: str) -> bool:
    compact = re.sub(r"\s", "", value).upper()
    if not re.fullmatch(r"TR\d{24}", compact):
        return False
    rearranged = compact[4:] + compact[:4]
    number = "".join(str(int(c, 36)) for c in rearranged)
    return int(number) % 97 == 1


def luhn_valid(value: str) -> bool:
    digits = [int(c) for c in value if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, digit in enumerate(reversed(digits)):
        if i % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


# Digits joined by single spaces or hyphens: an expiry date, a CVV or a date beside a card number
# is in the same run as the card. HTML and Word texts hold no-break spaces between the groups.
_DIGIT_RUN = re.compile(r"\d+(?:[ \u00a0\u202f-]\d+)*")
_CARD_ALONE = re.compile(r"(?<!\d)\d(?:[ \u00a0\u202f-]?\d){12,18}(?!\d)")
# Visa, Mastercard and Maestro, Amex, Diners, JCB, Discover and UnionPay, Troy. Luhn alone accepts
# one number in ten, so among other digits the prefix and the length have to fit too.
_CARD_NUMBER = re.compile(
    r"4\d{15}(?:\d{3})?|(?:2[2-7]|35|5\d|6\d)\d{14}|3[47]\d{13}|3[068]\d{12}|9792\d{12}"
)


def _cards_in(run: re.Match) -> Iterator[tuple[int, int]]:
    """The card numbers in a run of digit groups. Every group of a number has at least four
    digits, the last one at least three: smaller ones are a date, a time or a row of amounts."""
    groups = [(m.group(0), run.start() + m.start()) for m in re.finditer(r"\d+", run.group(0))]
    for n, (_, start) in enumerate(groups):
        number = ""
        for digits, at in groups[n : n + 5]:  # 19 digits in groups of four
            number += digits
            if len(number) > 19 or len(digits) < 3:
                break
            if _CARD_NUMBER.fullmatch(number) and luhn_valid(number):
                yield start, at + len(digits)
            if len(digits) < 4:
                break


def _cards(text: str) -> Iterator[tuple[int, int, str]]:
    """Card numbers by their prefix, also among other digits, and digits that stand alone and pass
    Luhn, whatever their prefix. Overlapping ones are one finding: one of them is there by chance,
    and which one cannot be told, so no digit of either stays open (R-316-0001 M2)."""
    spans = [span for run in _DIGIT_RUN.finditer(text) for span in _cards_in(run)]
    spans += [m.span() for m in _CARD_ALONE.finditer(text) if luhn_valid(m.group(0))]
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    for start, end in merged:
        yield start, end, "Luhn valid"


_PHONE = re.compile(
    r"(?<![\d+])(?P<cc>\+90[\s.-]?|0[\s.-]?)?"
    r"(?:\((?P<pa>[2-5]\d{2})\)|(?P<a>[2-5]\d{2}))"
    r"(?P<s1>[\s.-]?)\d{3}(?P<s2>[\s.-]?)\d{2}(?P<s3>[\s.-]?)\d{2}(?!\d)"
)


def _phone_shape(match: re.Match) -> str | None:
    # A bare ten-digit run is too often a tax or order number: a phone needs a prefix (0, +90),
    # a parenthesised area code or separators between the groups.
    separators = sum(1 for name in ("s1", "s2", "s3") if match.group(name))
    if match.group("cc") or match.group("pa") or separators >= 2:
        return "phone pattern"
    return None


@dataclass(frozen=True)
class _Recognizer:
    category: str
    find: Callable[[str], Iterable[tuple[int, int, str]]]  # (start, end, evidence)
    base_score: float
    context: tuple[str, ...]


def _matches(pattern: re.Pattern, check: Callable[[re.Match], str | None]):
    def find(text: str) -> Iterator[tuple[int, int, str]]:
        for match in pattern.finditer(text):
            evidence = check(match)
            if evidence is not None:
                yield match.start(), match.end(), evidence

    return find


def _checked(fn: Callable[[str], bool], evidence: str) -> Callable[[re.Match], str | None]:
    return lambda m: evidence if fn(m.group(0)) else None


RECOGNIZERS = (
    _Recognizer(
        "TR_IBAN",
        _matches(
            re.compile(
                r"(?<![A-Za-z0-9])TR\d{2}(?:[ \u00a0\u202f]?\d{4}){5}[ \u00a0\u202f]?\d{2}(?!\d)",
                re.IGNORECASE,
            ),
            _checked(iban_valid, "mod-97 valid"),
        ),
        0.95,
        ("iban", "hesap", "account"),
    ),
    _Recognizer(
        "EMAIL_ADDRESS",
        _matches(
            re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
            lambda m: "pattern match",
        ),
        0.9,
        ("e-posta", "eposta", "mail", "email"),
    ),
    _Recognizer(
        "TR_NATIONAL_ID",
        _matches(re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)"), _checked(tc_valid, "checksum valid")),
        0.85,
        ("tc", "t.c.", "tckn", "kimlik", "national id", "identity"),
    ),
    _Recognizer(
        "CREDIT_CARD",
        _cards,
        0.85,
        ("kart", "card", "kredi", "ekstre"),
    ),
    _Recognizer(
        "TR_PHONE",
        _matches(_PHONE, _phone_shape),
        0.75,
        ("tel", "telefon", "cep", "gsm", "phone", "ara", "numara", "irtibat"),
    ),
)
_BY_CATEGORY = {r.category: r for r in RECOGNIZERS}


def _fold(text: str) -> str:
    # Turkish dotted capital I lowercases to "i" + combining dot; drop the dot.
    return text.casefold().replace("i̇", "i")


def _context_word(text: str, start: int, words: tuple[str, ...]) -> str | None:
    window = _fold(text[max(0, start - CONTEXT_WINDOW) : start])
    for word in words:
        if re.search(r"(?<![\w])" + re.escape(word), window):
            return word
    return None


def resolve_overlaps(findings: Iterable[Finding]) -> list[Finding]:
    """Keep the strongest of overlapping hits (score, then length); return them by position.

    O(n log n): kept hits stay sorted by start, so a candidate only meets its two neighbours
    (review r2: the old pairwise scan was quadratic on repeated values).
    """
    starts: list[int] = []
    ends: list[int] = []
    kept: list[Finding] = []
    for finding in sorted(findings, key=lambda f: (-f.score, -(f.end - f.start), f.start)):
        i = bisect.bisect_left(starts, finding.start)
        if i > 0 and ends[i - 1] > finding.start:
            continue
        if i < len(starts) and starts[i] < finding.end:
            continue
        starts.insert(i, finding.start)
        ends.insert(i, finding.end)
        kept.insert(i, finding)
    return kept


def resolve_keeping_rest(hits: list[Finding], *, any_card_rest: bool = False) -> list[Finding]:
    """`resolve_overlaps`, then the part of each losing finding outside the kept ones becomes a
    finding of its own: a card can join the digits of a phone, a national id or an IBAN beside it
    by chance, and the one that lost was dropped whole and stayed open (R-316-0001 M1, R-316-0002
    MAJOR-1). The rest of a card counts only when it still holds a card, else it is the date or the
    number beside the id; `any_card_rest` keeps it always, for a winner without a check digit.
    What a stronger finding leaves of a card competes as that card, so that a weaker finding does
    not take the end of it first (R-316-0003 MINOR-1)."""
    kept = resolve_overlaps(hits)
    stronger: dict[float, tuple[list[Finding], list[int]]] = {}
    cut = []
    for hit in hits:
        if hit.category != "CREDIT_CARD":
            continue
        if hit.score not in stronger:
            strong = [k for k in kept if k.score >= hit.score]
            stronger[hit.score] = strong, [k.start for k in strong]
        cut += [p for p in _outside(hit, *stronger[hit.score]) if any(_cards(p.value))]
    if cut:
        hits = [*hits, *cut]
        kept = resolve_overlaps(hits)
    while True:
        starts = [k.start for k in kept]
        rest = [
            part
            for hit in hits
            for part in _outside(hit, kept, starts)
            if any_card_rest or part.category != "CREDIT_CARD" or any(_cards(part.value))
        ]
        if not rest:
            return kept
        kept = sorted([*kept, *resolve_overlaps(rest)], key=lambda f: f.start)


def _outside(hit: Finding, kept: list[Finding], starts: list[int]) -> Iterator[Finding]:
    """The parts of `hit` that no kept finding covers, without the separators at their edges."""
    n, at = max(bisect.bisect_right(starts, hit.start) - 1, 0), hit.start
    gaps = []
    while n < len(kept) and starts[n] < hit.end:
        gaps.append((at, starts[n]))
        at = max(at, kept[n].end)
        n += 1
    for start, end in [*gaps, (at, hit.end)]:
        part = hit.value[start - hit.start : end - hit.start] if start < end else ""
        if core := re.search(r"\w(?:.*\w)?", part, re.DOTALL):
            yield replace(
                hit, start=start + core.start(), end=start + core.end(), value=core.group(0)
            )


def recognize(
    text: str, categories: Iterable[str] | None = None, *, context_boost: bool = True
) -> list[Finding]:
    """Regex findings in `text`, overlaps resolved. `categories` limits the recognizers."""
    selected = (
        RECOGNIZERS
        if categories is None
        else [_BY_CATEGORY[c] for c in categories if c in _BY_CATEGORY]
    )
    hits = []
    for rec in selected:
        for start, end, evidence in rec.find(text):
            score = rec.base_score
            word = _context_word(text, start, rec.context) if context_boost else None
            if word is not None:
                score = min(1.0, score + CONTEXT_BONUS)
                evidence += f" · context word '{word}'"
            hits.append(Finding(rec.category, start, end, score, evidence, text[start:end]))
    return resolve_keeping_rest(hits)
