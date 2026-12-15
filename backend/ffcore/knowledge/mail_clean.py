"""Noise in e-mail text (04-7, FOLLOWUP-295): repeated quotes, signatures, legal notices.

Works on text that is already converted, cleaned and masked, so it can only take masked text
away; the raw file is never touched. One `MailCleaner` serves one record (its body and its
attachments, in that order), because a message counts as repeated only when the record keeps
another copy of it. The rule everywhere: what is not certain stays.

- A mail is read as pieces: a new piece starts at a header block (Outlook, Gmail, Apple; Turkish
  and English), at an "On ... wrote:" line and where the `>` depth changes.
- A piece goes when its whole text stands in a text the record already keeps and the dates do not
  contradict (the same alarm mailed twice is two events). Of a quoted piece also single paragraphs
  go. Runs under `MIN_WORDS` words never go on their text alone.
- A signature or a notice goes only at the end of a piece, when every line of it is recognized.
- A quote that stays loses its To/Cc lines, like the mail's own header.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

# The converters whose text is one e-mail (convert/text_formats.py).
MAIL_METHODS = frozenset({"extract-msg", "email-stdlib"})
# Below this a text may be two people's own words ("Onaylıyorum."), not one message twice.
MIN_WORDS = 8
MAX_POSITIONS = 16  # places tried for one repeated phrase; keeps the search linear
MAX_SIGNATURE_LINES = 15
MIN_NOTICE_WORDS = 12

_QUOTE = re.compile(r"^[ \t]*((?:>[ \t]?)+)")
_LABELS = {
    "from": r"from|kimden|gönderen",
    "date": r"sent|date|gönderildi|tarih|(?:gönderme|gönderim|gönderilme) tarihi",
    "to": r"to|kime|alıcı|cc|bcc|bilgi|gizli",
    "subject": r"subject|konu",
    "other": r"importance|önem|öncelik|priority|attachments|ekler|reply-to",
}
# `*From:*` and `**From:**` are Outlook's bold labels pasted into Jira.
_LABEL = {
    kind: re.compile(rf"^[*_]{{0,2}}(?:{names})[ \t]*:[*_]{{0,2}}(?:[ \t]+(.*))?$", re.I)
    for kind, names in _LABELS.items()
}
_SEPARATOR = re.compile(
    r"^[-_ ]{3,}\s*(?:original message|forwarded message|orijinal (?:mesaj|ileti)|özgün ileti|"
    r"(?:yönlendirilen|yönlendirilmiş|iletilen|iletilmiş) (?:mesaj|ileti|posta))\s*[-_ ]{3,}$",
    re.I,
)
_WROTE = re.compile(
    r"^(?:on\b(?=.*\d).{5,400}\bwrote|(?=.*\d).{5,400}\btarihinde\b.{1,300}\byazdı)\s*:$", re.I
)
_WROTE_LINES = 4  # mail programs wrap this line
_REPLY = re.compile(r"^(?:(?:re|fw|fwd|ynt|yan|ilt|i̇lt)\s*:\s*)+", re.I)
_HEADING = re.compile(r"^#{1,6}\s+\S")
_ADDRESS = re.compile(r"@|;|\[(?:EMAIL_ADDRESS|PERSON)\]")

_CLOSING = re.compile(
    r"^(?:saygılar(?:ım(?:ız)?la)?|en iyi dileklerim(?:iz)?le|sevgiler(?:imle)?|selamlar|"
    r"(?:teşekkürler|teşekkür ederim|teşekkür ederiz)(?:[,.]? (?:iyi çalışmalar|saygılarımla))?|"
    r"(?:iyi|kolay) (?:çalışmalar|günler|akşamlar|gelsin)(?: dilerim| dileriz)?|"
    r"(?:best|kind|warm)(?: (?:regards|wishes))|regards|sincerely|yours (?:sincerely|faithfully)|"
    r"(?:many )?thanks(?: and regards)?|thank you|--|"
    r"sent from my \w+|(?:iphone|android|ipad)\S{0,12} gönderildi)[ ,.!]*$",
    re.I,
)
_CONTACT = re.compile(
    r"\b(?:tel|telefon|gsm|mobile|mobil|phone|fax|faks|cep|dahili|ext|e-?mail|e-?posta|web|adres|"
    r"address|mah|mahallesi|cad|caddesi|sok|sokak|sk|cd|bulvarı|plaza)\b[.: ]|\bwww\."
    r"|https?://|\S@\S|\[(?:EMAIL_ADDRESS|TR_PHONE)\]",
    re.I,
)
_PHONE = re.compile(r"^(?:[MTFGP][:.][ \t]*)?[^\w+(]*(?:\+|\(?0)[\d ()./-]{9,22}$")
_COMPANY = re.compile(r"\b(?:A\.\s?Ş|Ltd\. ?Şti|Ltd|Inc|Corp|Co)\.$")
_NAME_WORD = re.compile(r"^(?:\[PERSON\]|[A-ZÇĞİÖŞÜ][\w.’'-]*|ve|and|of|&|[-|/,]+)[,;|]*$")
# A line that may be the matter itself: numbers of things, steps, findings. Never a signature.
_MATTER = re.compile(
    r"\b(?:hata|error|sorun|arıza|problem|talep|ticket|kayıt|issue|case|versiyon|sürüm|version|"
    r"kod|kodu|code|not|note|ek|seri|serial|terminal|adım|step)\b|"
    r"^\s*(?:\d+[.)]|[-*•])\s|^\s*\||[`{}=]",
    re.I,
)
_VERB_END = re.compile(
    r"(?:[dt][ıiuü]|yor|m[ıiuü]ş|[ae]c[ae]k|m[ae]l[ıi]|(?<!mü)[dt][ıiuü]r|[ae]r[ıi][mz]|"
    r"[ıiuü]n[ıiuü]z|"
    r"\b(?:edin|yapın|verin|bakın|açın|silin|iletin|deneyin))"
    r"[.!?]?$",
    re.I,
)

_NOTICE_START = re.compile(
    r"^(?:yasal uyarı|gizlilik (?:bildirimi|uyarısı|notu)|uyarı\s*:|disclaimer|"
    r"confidentiality(?: notice)?|legal notice|"
    r"bu (?:e-?posta|elektronik posta|ileti|mesaj|e-?mail)\b|"
    r"this (?:e-?mail|message|communication|transmission)\b|"
    r"the (?:information|contents?) (?:contained )?(?:in|of) this\b)",
    re.I,
)
_STRONG = re.compile(
    r"gizli|yetkisiz|hukuk|yasal|yasak|sorumlu|ifşa|imha|virüs|kopyalan|dağıtıl|muhatab|muhatap|"
    r"confidential|intended|recipient|unauthori|liab|disclos|legally|privileged|virus|"
    r"disseminat|prohibited|notify the sender",
    re.I,
)
_WEAK = re.compile(
    r"e-?posta|elektronik|ileti|mesaj|gönderen|gönderici|alıcı|silin|siliniz|sender|e-?mail|"
    r"message|delete|destroy|received",
    re.I,
)
_PRINTING = re.compile(
    r"^(?=.*(?:çevre(?:yi|mizi|ye)|doğa(?:yı|mızı|ya)|ağaç))"
    r".{0,80}(?:yazdırmadan|yazdırmayın|çıktı(?:sını)? almadan).{0,120}$|"
    r"^.{0,40}consider the environment before printing.{0,60}$",
    re.I,
)
_RULE_LINE = re.compile(r"^[-_*=]{3,}$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")

_MONTHS = {
    name: n
    for n, names in enumerate(
        (
            "oca jan", "şub feb", "mar", "nis apr", "may", "haz jun", "tem jul", "ağu aug",
            "eyl sep", "eki oct", "kas nov", "ara dec",
        ),
        1,
    )
    for name in names.split()
}  # fmt: skip
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})")
_NUMERIC = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b")
_DAY_MONTH = re.compile(r"\b(\d{1,2})\s+([^\W\d_]{3,9})\.?,?\s+(\d{4})\b")
_MONTH_DAY = re.compile(r"\b([^\W\d_]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b")
_TIME = re.compile(r"(?<![\d.])(\d{1,2}):(\d{2})(?::\d{2})?\s*([ap]m|öö|ös)?", re.I)
_OFFSET = re.compile(r"\d\s*(?:([+-])(\d{2}):?(\d{2})\b|(Z|GMT|UTC)\b)")


@dataclass(frozen=True)
class When:
    """What a header's date says. `days` has both readings of 03.04.2026."""

    days: frozenset[date]
    minute: int | None = None  # of the day
    offset: int | None = None  # minutes from UTC; only a mail's own header has it

    def contradicts(self, other: "When") -> bool:
        if self.minute is None or other.minute is None:
            return not self.days & other.days
        if (self.offset is None) != (other.offset is None):
            # A quote writes the reader's local time: whole hours may differ, minutes not.
            near = any(abs(a - b) <= timedelta(days=1) for a in self.days for b in other.days)
            return not near or (self.minute - other.minute) % 60 != 0
        return not self._instants() & other._instants()

    def _instants(self) -> set[datetime]:
        zone = timezone(timedelta(minutes=self.offset or 0))
        start = timedelta(minutes=self.minute or 0)
        return {datetime(d.year, d.month, d.day, tzinfo=zone) + start for d in self.days}


def read_when(text: str) -> When | None:
    """The date in a header value, or None when it cannot be read (then it contradicts nothing)."""
    days: set[date] = set()

    def add(year, month, day) -> None:
        try:
            days.add(date(int(year), int(month), int(day)))
        except ValueError:
            pass

    if match := _ISO.search(text):
        add(*match.groups())
    elif match := _NUMERIC.search(text):
        first, second, year = match.groups()
        add(year, second, first)
        add(year, first, second)
    else:
        for pattern, month_at in ((_DAY_MONTH, 1), (_MONTH_DAY, 0)):
            for match in pattern.finditer(text):
                name = match.group(month_at + 1).replace("İ", "i").replace("I", "ı").lower()
                month = _MONTHS.get(name[:3]) or _MONTHS.get(name[:3].replace("ı", "i"))
                if month:
                    add(match.group(3), month, match.group(2 - month_at))
    if not days:
        return None
    minute = offset = None
    if match := _TIME.search(text):
        hour, half = int(match.group(1)), (match.group(3) or "").lower()
        if half:
            hour = hour % 12 + (12 if half in ("pm", "ös") else 0)
        minute = hour * 60 + int(match.group(2))
        if zone := _OFFSET.search(text, match.start()):
            offset = 0
            if zone.group(1):
                offset = int(zone.group(2)) * 60 + int(zone.group(3))
                offset = -offset if zone.group(1) == "-" else offset
    return When(frozenset(days), minute, offset)


@dataclass
class _Piece:
    """One message's run of lines. `start`..`body` is its header, `body`..`end` its text."""

    start: int
    body: int
    end: int
    quoted: bool
    when: When | None = None
    has_header: bool = False
    sender: str = ""
    drop: set[int] = field(default_factory=set)  # To/Cc lines of the header


@dataclass(frozen=True)
class _Kept:
    words: tuple[str, ...]
    when: When | None = None
    has_header: bool = False
    sender: str = ""


@dataclass
class Cleaned:
    text: str
    counts: Counter
    # The record already holds all of it: nothing of the mail's own is left.
    repeated: bool = False
    kept: list[_Kept] = field(default_factory=list)


def _depth(line: str) -> int:
    match = _QUOTE.match(line)
    return match.group(1).count(">") if match else 0


def _bare(line: str) -> str:
    return _QUOTE.sub("", line).strip()


def _label(line: str) -> tuple[str, str] | None:
    if len(line) > 4000:
        return None
    for kind, pattern in _LABEL.items():
        if match := pattern.match(line):
            return kind, (match.group(1) or "").strip()
    return None


def _addressees(text: str) -> bool:
    """Only names and addresses: a sentence in the place of a recipient stays."""
    return all(_ADDRESS.search(w) or _NAME_WORD.match(w.strip("<>()\"',")) for w in text.split())


def _header_block(
    bare: list[str], at: int, stop: int
) -> tuple[int, dict[str, str], set[int]] | None:
    """The header block that starts at `at`: (its end, values, its To/Cc lines). It needs a
    sender, a date and a subject or a recipient: two such labels alone stand in ordinary text."""
    values: dict[str, str] = {}
    recipients: set[int] = set()
    i = end = at
    while i < stop:
        found = _label(bare[i])
        if found is None:
            break
        kind, value = found
        lines = [i]
        i += 1
        if not value:
            # HTML mail: the value is the next line, unless that is the next label.
            j = i + 1 if kind != "to" and i < stop and not bare[i] else i
            if j < stop and bare[j] and _label(bare[j]) is None:
                value, lines, i = bare[j], [*lines, *range(i, j + 1)], j + 1
        # A long address list goes on in the next lines.
        while (
            kind == "to"
            and i < stop
            and bare[i]
            and _label(bare[i]) is None
            and _ADDRESS.search(bare[i])
            and _addressees(bare[i])
        ):
            lines.append(i)
            i += 1
        values.setdefault(kind, value)
        if kind == "to" and _addressees(" ".join([value, *(bare[n] for n in lines[1:])])):
            recipients.update(lines)
        end = i
        # HTML mail leaves blank lines between the labels.
        if i + 1 < stop and not bare[i] and _label(bare[i + 1]) is not None:
            i += 1
    if {"from", "date"} <= values.keys() and values.keys() & {"to", "subject"}:
        return end, values, recipients
    return None


def _boundary(bare: list[str], at: int, stop: int):
    """A message header at `at`: (end, date text, sender, To/Cc lines), or None."""
    line = bare[at]
    if not line:
        return None
    if _SEPARATOR.match(line):
        after = at + 1
        while after < stop and not bare[after] and after < at + 3:
            after += 1
        block = _header_block(bare, after, stop) if after < stop else None
        if block is None:
            return at + 1, "", "", set()
        end, values, recipients = block
        return end, values["date"], values["from"], recipients
    if (block := _header_block(bare, at, stop)) is not None:
        end, values, recipients = block
        return end, values["date"], values["from"], recipients
    if not any(c.isdigit() for c in line) and not line.lower().startswith("on "):
        return None
    joined = ""
    for end in range(at, min(at + _WROTE_LINES, stop)):
        if not bare[end] or len(joined) > 800:
            break
        joined = f"{joined} {bare[end]}".strip()
        if joined.endswith(":") and _WROTE.match(joined):
            # The latest line that can start it: a sentence above it is not part of it.
            if any(_WROTE.match(" ".join(bare[n : end + 1])) for n in range(at + 1, end + 1)):
                return None
            return end + 1, joined, joined, set()
    return None


def _pieces(lines: list[str], bare: list[str], start: int, end: int, when, sender) -> list[_Piece]:
    """The messages between two lines. The first one is the mail's own text."""
    own = _Piece(start, start, end, quoted=False, when=when, has_header=True, sender=sender)
    pieces, outer, depth, i = [own], own, 0, start
    while i < end:
        current = pieces[-1]
        if (found := _boundary(bare, i, end)) is not None and i >= current.body:
            body, date_text, who, recipients = found
            after = next((n for n in range(body, end) if bare[n]), None)
            depth = _depth(lines[i]) if after is None else _depth(lines[after])
            current.end = i
            piece = _Piece(i, body, end, True, read_when(date_text), True, who, recipients)
            pieces.append(piece)
            if depth == 0:
                outer = piece
            i = body
            continue
        if bare[i] and (now := _depth(lines[i])) != depth:
            # `>` starts or ends: an answer between quoted lines belongs to the one who quotes.
            depth, current.end = now, i
            if now == 0:
                pieces.append(
                    _Piece(i, i, end, outer.quoted, outer.when, outer.has_header, outer.sender)
                )
            else:
                pieces.append(_Piece(i, i, end, True))
        i += 1
    return pieces


def _paragraphs(bare: list[str], start: int, end: int) -> list[tuple[int, int]]:
    out, at = [], None
    for i in range(start, end):
        if bare[i] and at is None:
            at = i
        elif not bare[i] and at is not None:
            out.append((at, i))
            at = None
    if at is not None:
        out.append((at, end))
    return out


def _words(bare: list[str], start: int, end: int) -> list[str]:
    return " ".join(bare[start:end]).split()


def _notice_start(bare: list[str], start: int, end: int) -> int | None:
    """Where a legal notice starts that reaches the end of this paragraph. Every sentence of it
    must speak of confidentiality, liability or the mail itself."""
    for at in range(start, end):
        if not _NOTICE_START.match(bare[at]):
            continue
        text = " ".join(bare[at:end])
        sentences = _SENTENCE.split(text)
        if len(text.split()) >= MIN_NOTICE_WORDS and len(set(_STRONG.findall(text.lower()))) >= 2:
            if all(_notice_sentence(s) for s in sentences):
                return at
    return None


def _notice_sentence(sentence: str) -> bool:
    if _NOTICE_START.match(sentence) and len(sentence.split()) <= 3:
        return True  # its title
    if re.search(r"\b(?:hata|error) (?:kodu|no|code)\b|^\s*\d+[.)]\s", sentence, re.I):
        return False
    return bool(_STRONG.search(sentence)) or len(set(_WEAK.findall(sentence.lower()))) >= 2


def _signature_line(line: str) -> bool:
    if _CLOSING.match(line) or _RULE_LINE.match(line) or _PHONE.match(line):
        return True
    if _MATTER.search(line) or len(line) > 160:
        return False
    if _CONTACT.search(line):
        return not (line[-1] in ".!?" and _VERB_END.search(line))
    line = _COMPANY.sub("", line).strip() or line
    words = line.split()
    if len(words) > 8 or line[-1] in ".!?:" or any(c.isdigit() for c in line):
        return False
    if len(words) > 1 and _VERB_END.search(words[-1]):
        return False
    return all(_NAME_WORD.match(word) for word in words)


def _cut_tail(bare: list[str], start: int, end: int, counts: Counter) -> int:
    """The end of a piece's text without the notices and the signature it ends with."""
    while True:
        while end > start and not bare[end - 1]:
            end -= 1
        paragraphs = _paragraphs(bare, start, end)
        if not paragraphs:
            break
        first, last = paragraphs[-1]
        at = _notice_start(bare, first, last)
        if at is None and last - first <= 3 and _PRINTING.match(" ".join(bare[first:last])):
            at = first
        if at is None:
            break
        while at > start and (not bare[at - 1] or _RULE_LINE.match(bare[at - 1])):
            at -= 1
        counts["notices"] += 1
        end = at
    first = end
    for i in range(end - 1, start - 1, -1):
        if not bare[i]:
            continue
        if not _signature_line(bare[i]) or sum(map(bool, bare[i:end])) > MAX_SIGNATURE_LINES:
            break
        if _CLOSING.match(bare[i]):
            first = i
    if first == end or not any(bare[start:first]):
        return end  # a text that is all greeting and names may be the answer itself
    counts["signatures"] += 1
    return first


def _folded(text: str) -> str:
    return " ".join(text.split()).casefold()


def _sections(bare: list[str], start: int, end: int) -> list[_Kept]:
    """A record's own text by heading: a description or a comment is one message's size."""
    starts = [start, *(i for i in range(start + 1, end) if _HEADING.match(bare[i]))]
    parts = []
    for a, b in zip(starts, [*starts[1:], end], strict=True):
        words = _words(bare, a + 1 if _HEADING.match(bare[a]) else a, b)
        parts.append(_Kept(tuple(words)))
    return [part for part in parts if part.words]


def _squeeze(lines: list[str]) -> list[str]:
    """One blank line where a removal left several."""
    return [line for n, line in enumerate(lines) if line.strip() or not n or lines[n - 1].strip()]


class MailCleaner:
    """One record's mails. `mail` and `record` clean a text; `keep` tells the cleaner that the
    record really uses that text, so that a later copy may go. A text the gates refuse is never
    kept: its messages stay in the next one."""

    def __init__(self) -> None:
        self.counts: Counter = Counter()
        self._kept: list[_Kept] = []
        self._texts: list[str] = []  # the texts in use, to look a mail's subject up
        # Hash of `MIN_WORDS` words → where they stand: (kept message, first word).
        self._index: dict[int, list[tuple[int, int]]] = defaultdict(list)

    def mail(self, text: str) -> Cleaned:
        """The text of one e-mail (`# subject`, From, Date, `## Body`)."""
        lines = text.split("\n")
        bare = [_bare(line) for line in lines]
        start, when, sender, subject = 0, None, "", ""
        for i, line in enumerate(bare[:8]):
            if line == "## Body":
                start = i + 1
                break
            if i == 0 and line.startswith("# "):
                subject = line
            kind, value = _label(line) or ("", "")
            if kind == "date":
                when = read_when(value)
            elif kind == "from":
                sender = value
        pieces = _pieces(lines, bare, start, len(lines), when, sender)
        done = self._clean(lines, bare, pieces, start)
        # A subject the record does not hold yet is content too.
        subject = _folded(_REPLY.sub("", subject.removeprefix("# ")))
        done.repeated = done.repeated and any(subject in text for text in self._texts)
        return done

    def record(self, text: str) -> Cleaned:
        """A record's body: only a mail pasted with its header block, up to the next heading."""
        lines = text.split("\n")
        bare = [_bare(line) for line in lines]
        pieces, plain, i, fenced = [], 0, 0, False
        while i < len(lines):
            if bare[i].startswith(("```", "~~~")):
                fenced = not fenced
            block = None if fenced or not bare[i] else _header_block(bare, i, len(bare))
            if block is None:
                i += 1
                continue
            end = next((n for n in range(block[0], len(lines)) if _HEADING.match(lines[n])), None)
            end = len(lines) if end is None else end
            if i > plain:
                pieces.append(_Piece(plain, plain, i, quoted=False))
            found = _pieces(lines, bare, i, end, None, "")
            pieces += [p for p in found if p.end > p.start]
            i = plain = end
        if not pieces:
            return Cleaned(text, Counter(), kept=_sections(bare, 0, len(lines)))
        if plain < len(lines):
            pieces.append(_Piece(plain, plain, len(lines), quoted=False))
        return self._clean(lines, bare, pieces, 0, record=True)

    def keep(self, cleaned: Cleaned, usable: Callable[[str], bool] = lambda text: True) -> None:
        """`usable` says whether a message would be indexed by itself; one that would not must
        not take a copy away that is."""
        for kept in cleaned.kept:
            if usable(" ".join(kept.words)):
                self._add(kept)
        self._texts.append(_folded(cleaned.text))
        self.counts.update(cleaned.counts)

    def _add(self, kept: _Kept) -> None:
        self._kept.append(kept)
        n = len(self._kept) - 1
        for at in range(len(kept.words) - MIN_WORDS + 1):
            places = self._index[hash(kept.words[at : at + MIN_WORDS])]
            if len(places) < MAX_POSITIONS:
                places.append((n, at))

    def _match(self, words: list[str], when: When | None) -> tuple[int, _Kept | None]:
        """How many of these words, from the first on, stand in a kept message that this one does
        not contradict."""
        best, source = 0, None
        for n, at in self._index.get(hash(tuple(words[:MIN_WORDS])), ()):
            kept = self._kept[n]
            if when and kept.when and when.contradicts(kept.when):
                continue
            length, limit = 0, min(len(words), len(kept.words) - at)
            while length < limit and words[length] == kept.words[at + length]:
                length += 1
            if length > best:
                best, source = length, kept
        return best, source

    def _repeated(self, words: list[str], piece: _Piece) -> _Kept | None:
        """The kept message that holds the whole piece."""
        if len(words) >= MIN_WORDS:
            length, kept = self._match(words, piece.when)
            return kept if length == len(words) else None
        # A short text is the same message only with the same sender and date; a masked sender
        # may be anybody.
        if not (words and piece.sender and piece.when) or "[" in piece.sender:
            return None
        same = (tuple(words), piece.when, piece.sender)
        return next((k for k in self._kept if (k.words, k.when, k.sender) == same), None)

    def _clean(self, lines, bare, pieces: list[_Piece], start: int, record: bool = False):
        counts: Counter = Counter()
        out = lines[:start]
        own_left = False
        kept_at = len(self._kept)
        for piece in pieces:
            is_mail = piece.has_header or piece.quoted
            tail: Counter = Counter()
            end = _cut_tail(bare, piece.body, piece.end, tail) if piece.has_header else piece.end
            words = _words(bare, piece.body, end)
            same = self._repeated(words, piece) if is_mail else None
            header = [lines[i] for i in range(piece.start, piece.body) if i not in piece.drop]
            if same is not None:
                counts["quotes"] += 1
                if piece.body > piece.start and not same.has_header:
                    out += header  # the copy that stays does not say who wrote it and when
                    own_left = own_left or record
                continue
            counts.update(tail)
            body, removed = self._without_paragraphs(lines, bare, piece, end)
            counts["quotes"] += removed
            out += _squeeze(header + body) if is_mail else body
            if end < piece.end and out and out[-1].strip():
                out.append("")
            own_left = own_left or bool(words)
            if not is_mail:
                for kept in _sections(bare, piece.body, end):
                    self._add(kept)
            elif words:
                # Within one text as well: a chain that quotes a message twice keeps one.
                self._add(_Kept(tuple(words), piece.when, piece.has_header, piece.sender))
        # What this text holds becomes known to the record only through `keep`.
        kept = self._forget(kept_at)
        repeated = not own_left and bool(counts)
        return Cleaned("\n".join(out).strip(), +counts, repeated=repeated, kept=kept)

    def _without_paragraphs(self, lines, bare, piece: _Piece, end: int) -> tuple[list[str], int]:
        """A quoted message without the paragraphs the record keeps elsewhere."""
        if not piece.quoted:
            return lines[piece.body : end], 0
        paragraphs = _paragraphs(bare, piece.body, end)
        gone: set[int] = set()
        removed = n = 0
        while n < len(paragraphs):
            rest = _words(bare, *paragraphs[n])
            stop = n + 1
            # Enough words for the longest run that is known so far, paragraph by paragraph.
            while stop < len(paragraphs) and len(rest) < MIN_WORDS:
                rest += _words(bare, *paragraphs[stop])
                stop += 1
            length, _ = self._match(rest, piece.when)
            if length < len(rest) or len(rest) < MIN_WORDS:
                n += 1
                continue
            gone.update(range(paragraphs[n][0], paragraphs[stop - 1][1]))
            removed, n = 1, stop
        return [lines[i] for i in range(piece.body, end) if i not in gone], removed

    def _forget(self, size: int) -> list[_Kept]:
        kept = self._kept[size:]
        for n in range(len(self._kept) - 1, size - 1, -1):
            words = self._kept[n].words
            for at in range(len(words) - MIN_WORDS + 1):
                gram = hash(words[at : at + MIN_WORDS])
                places = self._index.get(gram)
                if places:
                    places[:] = [p for p in places if p[0] != n]
                    if not places:
                        del self._index[gram]
        del self._kept[size:]
        return kept
