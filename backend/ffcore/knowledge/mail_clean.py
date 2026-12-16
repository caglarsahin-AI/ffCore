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
  A signature is known by the form of its lines and needs a proof (contact line, the sender's
  name, a company): a signature that stays costs less than a finding that goes (r1).
- A quote that stays loses its To/Cc lines, like the mail's own header, when its header holds an
  address or stands under a separator. Without that proof a block in a record is a form, not a mail.
- A copy goes only for one that is searched, judged by the chunks of the text that keeps it.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone

# The converters whose text is one e-mail (convert/text_formats.py).
MAIL_METHODS = frozenset({"extract-msg", "email-stdlib"})
# Below this a text may be two people's own words ("Onaylıyorum."), not one message twice.
MIN_WORDS = 8
MAX_POSITIONS = 16  # places tried for one repeated phrase; keeps the search linear
MAX_SIGNATURE_LINES = 15
MAX_NOTICE_LINES = 40
MIN_NOTICE_WORDS = 12
MAX_SEPARATOR = 200  # characters; the pattern is slow on one long run of spaces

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
# `## Comment 1 (2026-12-14)`
_DATED_HEADING = re.compile(r"^#{1,6}\s.*\((\d{4}-\d{2}-\d{2}[^()]*)\)$")
_ADDRESS = re.compile(r"@|;|\[(?:EMAIL_ADDRESS|PERSON)\]")
_MAILBOX = re.compile(r"@|\[EMAIL_ADDRESS\]")

_CLOSING = re.compile(
    r"^(?:saygılar(?:ım(?:ız)?la)?|en iyi dileklerim(?:iz)?le|sevgiler(?:imle)?|selamlar|"
    r"(?:teşekkürler|teşekkür ederim|teşekkür ederiz)(?:[,.]? (?:iyi çalışmalar|saygılarımla))?|"
    r"(?:iyi|kolay) (?:çalışmalar|günler|akşamlar|gelsin)(?: dilerim| dileriz)?|"
    r"(?:best|kind|warm)(?: (?:regards|wishes))|regards|sincerely|yours (?:sincerely|faithfully)|"
    r"(?:many )?thanks(?: and regards)?|thank you|--|"
    r"sent from my \w+|(?:iphone|android|ipad)\S{0,12} gönderildi)[ ,.!]*$",
    re.I,
)
# A greeting is no content, so a closing word below nothing else is a greeting too (r1).
_GREETING = re.compile(
    r"^(?:merhaba(?:lar)?|selam(?:lar)?|günaydın|sayın|değerli|sevgili|hi|hello|dear|"
    r"good (?:morning|afternoon|day))\b(?:\s+\S+){0,4}$",
    re.I,
)
# The parts of a signature by their form, never by one word in a line: label and value, or a bare
# value, from the first character to the last.
_PHONE = (
    r"(?:\[TR_PHONE\]|[+(]{0,2}\d(?:[ ()./-]{0,3}\d){6,14}\)?)(?:\s*(?:dahili|ext)[.: ]*\d{2,6})?"
)
_MAIL = r"(?:\[EMAIL_ADDRESS\]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
_SITE = r"(?:(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}/?)"
_CONTACT = re.compile(
    rf"^(?:(?:tel(?:efon)?|gsm|mobile?|mobil|phone|fax|faks|cep|[mtfgp])(?: (?:no|numarası))?"
    rf"\s?[.:]+\s*{_PHONE}|(?:e-?mail|e-?posta|mail|e)\s?[.:]+\s*{_MAIL}|"
    r"(?:dahili|ext)\s?[.:]+\s*\d{2,6})$",
    re.I,
)
# Without a label only a number that is written like a phone counts: an IP address, a date or a
# record number is the matter (r2).
_BARE_PHONE = (
    r"(?!\(?\d{1,3}(?:\.\d{1,3}){3}\)?$)"
    r"(?!.*(?<!\d)(?:\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d{2}|(?:19|20)\d{2}[./-]\d{1,2}[./-]\d{1,2})"
    rf"(?!\d))(?=[+(0\[]){_PHONE}"
)
_BARE_ADDRESS = re.compile(rf"^(?:{_BARE_PHONE}|{_MAIL}|(?:web|www|w)\s?[.:]+\s*{_SITE})$", re.I)
_BARE_SITE = re.compile(rf"^(?:https?://|www\.){_SITE}$", re.I)
_STREET = re.compile(
    r"\b(?:mah|mahallesi|cad|caddesi|sok|sokak|sokağı|bulvarı|blv|plaza|cd|sk)\b", re.I
)
_STREET_WORD = re.compile(r"^(?:[A-ZÇĞİÖŞÜ(][\w.:/()-]*|\d[\w/-]*|no[:.]?\d*|[/,-]+)[,;.]*$")
_COMPANY = re.compile(r"\b(?:A\.\s?Ş|Ltd\. ?Şti|Ltd|Inc|Corp|Co)\.$")
_TITLE = re.compile(
    r"\b(?:uzman[ıi]?|müdürü?|müdürlüğü|yöneticisi|mühendisi?|sorumlusu|direktörü?|koordinatörü?|"
    r"danışmanı?|analisti?|temsilcisi|asistanı?|şefi|lideri|teknisyeni?|geliştiricisi|departmanı|"
    r"manager|engineer|specialist|director|developer|analyst|consultant|assistant|coordinator|"
    r"administrator|officer|department)$",
    re.I,
)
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
# What only a notice says: for whom the mail is, what is forbidden, who is not liable.
_LEGAL = re.compile(
    r"(?:yalnız(?:ca)?|sadece)\b.{0,80}\b(?:alıcı|muhata[bp]|gönderil|hitap|adres)|"
    r"(?:kopyalan|dağıtıl|ifşa|çoğaltıl|kullanıl|paylaşıl)\w*.{0,80}(?:yasak|hukuka aykırı)|"
    r"yanlışlıkla (?:\w+ )?(?:al|ulaş|gel)|"
    r"sorumlu(?:luk|luğ\w*)?\b.{0,60}(?:kabul etme|değil|tutulamaz|üstlenme)|"
    r"intended (?:solely|only|exclusively)|solely for|(?:not|are) the intended recipient|"
    r"received .{0,40}\bin error|strictly prohibited|(?:no|any) (?:liability|responsibility)|"
    r"not (?:be )?(?:liable|responsible)",
    re.I,
)
# A sentence that tells what happened is a report, whatever words of a notice it holds.
_REPORTS = re.compile(
    r"(?:[dt][ıiuü]|yor|m[ıiuü]ş)(?:l[ae]r)?[.!?]?$|"
    r"\b(?:was|were|has|have|had|is|are) (?:been |being )?(?:rejected|blocked|bounced|returned|"
    r"quarantined|infected|undeliver\w+)\b|\bfail(?:ed|s|ure)\b",
    re.I,
)
# So is one that tells what goes on (not `düşünüyorsanız`, `içeriyor olabilir`) or asks for
# something (r2).
_GOES_ON = re.compile(r"(?<=\w)(?<!rica edi)yor(?!(?:lar)?sa| olabilir)|\w(?:malı|meli)\b", re.I)
_ASKS = re.compile(
    r"\b(?!için\b)\w+[ıiuü]n(?:[ıiuü]z)?(?=\s*(?:[,;:.!?]|$))|"
    r"\b(?:kapat|aç|bak|düzelt|kaldır|ekle|engelle|değiştir|incele|yap)y?[ıiuü]n(?:[ıiuü]z)?\b|"
    r"\b\w+m[ae]n[ıi]z[ıi]\b|\b\w+(?:malı|meli)d[ıi]r\b|"
    r"\b\w+m[ae]s[ıi](?=\s+(?:gerek|lazım|şart))",
    re.I,
)
# What a notice itself asks for, at the end of the text up to the verb.
_NOTICE_ASKS = re.compile(
    r"(?:\b(?:sil|bildir|bilgilendir|ilet|uyar)|\b(?:imha|yok|iade|haberdar) e[dt]|\bhaber ver|"
    r"\b(?:iletişime|temasa|irtibata) geç|\bkaçın|\bgizli tut|"
    r"\b(?:aç|oku|kullan|paylaş|kopyala|dağıt|çoğalt|yay|yazdır|sakla|açıkla|değerlendir|al|e[dt])"
    r"\w{0,4}m[ae][ym])\w*$",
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
    # Shared by the pieces one person wrote in one message (the text between `>` lines).
    message: object | None = field(default_factory=object)


@dataclass(frozen=True)
class _Kept:
    words: tuple[str, ...]
    when: When | None = None
    has_header: bool = False
    sender: str = ""
    message: object | None = None


@dataclass
class Cleaned:
    text: str
    counts: Counter
    # The record already holds all of it: nothing of the mail's own is left.
    repeated: bool = False
    kept: list[_Kept] = field(default_factory=list)
    # The words of every message that came in, without signature and notice, kept or not.
    messages: list[list[str]] = field(default_factory=list)


def _depth(line: str) -> int:
    match = _QUOTE.match(line)
    return match.group(1).count(">") if match else 0


def _bare(line: str) -> str:
    return _QUOTE.sub("", line).strip()


def _is_separator(line: str) -> bool:
    return len(line) <= MAX_SEPARATOR and bool(_SEPARATOR.match(line))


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


_Header = tuple[int, dict[str, str], set[int]]  # its end, its values, its To/Cc lines


def _label_run(bare: list[str], at: int, stop: int) -> tuple[_Header, bool]:
    """The label lines from `at` on, and whether the sender or a recipient has an address."""
    values: dict[str, str] = {}
    recipients: set[int] = set()
    addressed = False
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
            if j < stop and bare[j] and _label(bare[j]) is None and not _HEADING.match(bare[j]):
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
        text = " ".join([value, *(bare[n] for n in lines[1:])])
        if kind == "to" and _addressees(text):
            recipients.update(lines)
        addressed = addressed or (kind in ("from", "to") and bool(_MAILBOX.search(text)))
        end = i
        # HTML mail leaves blank lines between the labels.
        if i + 1 < stop and not bare[i] and _label(bare[i + 1]) is not None:
            i += 1
    return (end, values, recipients), addressed


def _headers(bare: list[str], start: int, stop: int, *, record: bool = False) -> dict[int, _Header]:
    """The header blocks by their first line. A block needs a sender, a date and a subject or a
    recipient: two such labels alone stand in ordinary text. Forms have these labels too
    (`Gönderen/Alıcı/Tarih`): a block without an address or a separator above it keeps all its
    lines, and in a record's own text it is no mail at all (r1). Label lines that are no header
    are read once, not again from each of them."""
    found, i = {}, start
    while i < stop:
        if _label(bare[i]) is None:
            i += 1
            continue
        (end, values, recipients), proven = _label_run(bare, i, stop)
        if {"from", "date"} <= values.keys() and values.keys() & {"to", "subject"}:
            above = next((n for n in range(i - 1, max(start, i - 3) - 1, -1) if bare[n]), None)
            proven = proven or (above is not None and _is_separator(bare[above]))
            if proven or not record:
                found[i] = end, values, recipients if proven else set()
        i = end
    return found


def _boundary(bare: list[str], at: int, stop: int, headers: dict[int, _Header]):
    """A message header at `at`: (end, date text, sender, To/Cc lines), or None."""
    line = bare[at]
    if not line:
        return None
    block = headers.get(at)
    if _is_separator(line):
        after = at + 1
        while after < stop and not bare[after] and after < at + 3:
            after += 1
        block = headers.get(after)
        if block is None:
            return at + 1, "", "", set()
    if block is not None:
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


def _pieces(
    lines: list[str], bare: list[str], start: int, end: int, when, sender, headers
) -> list[_Piece]:
    """The messages between two lines. The first one is the mail's own text."""
    own = _Piece(start, start, end, quoted=False, when=when, has_header=True, sender=sender)
    pieces, outer, depth, i = [own], own, 0, start
    while i < end:
        current = pieces[-1]
        if (found := _boundary(bare, i, end, headers)) is not None and i >= current.body:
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
                pieces.append(replace(outer, start=i, body=i, end=end, drop=set()))
            else:
                pieces.append(_Piece(i, i, end, True, message=None))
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
    must speak of confidentiality, liability or the mail itself, and one must say what only a
    notice says."""
    for at in range(start, end):
        if not _NOTICE_START.match(bare[at]):
            continue
        text = " ".join(bare[at:end])
        if len(text.split()) < MIN_NOTICE_WORDS or not _LEGAL.search(text):
            continue
        if len(set(_STRONG.findall(text.lower()))) >= 2:
            if all(_notice_sentence(s) for s in _SENTENCE.split(text)):
                return at
    return None


def _notice_sentence(sentence: str) -> bool:
    if _NOTICE_START.match(sentence) and len(sentence.split()) <= 3:
        return True  # its title
    if re.search(r"\b(?:hata|error) (?:kodu|no|code)\b|^\s*\d+[.)]\s", sentence, re.I):
        return False
    if _REPORTS.search(sentence) or _GOES_ON.search(sentence):
        return False
    if any(
        not _NOTICE_ASKS.search(sentence[max(0, asks.end() - 60) : asks.end()])
        for asks in _ASKS.finditer(sentence)
    ):
        return False
    return bool(_STRONG.search(sentence)) or len(set(_WEAK.findall(sentence.lower()))) >= 2


def _name_words(text: str) -> set[str]:
    return {w.casefold() for w in re.findall(r"[^\W\d_]{2,}", text)}


def _signature_part(part: str, sender: set[str]) -> str | None:
    """What a part of a signature is by its form: `contact`, `address`, `site`, `street`,
    `person`, `company`, `title`, `name` (only capital letters speak for it), or None."""
    if len(part) > 160:
        return None
    if _CONTACT.match(part):
        return "contact"
    if _BARE_ADDRESS.match(part):
        return "address"
    if _BARE_SITE.match(part):
        return "site"
    if _MATTER.search(part):
        return None
    words = part.split()
    if _STREET.search(part) and any(c.isdigit() for c in part):
        return "street" if all(_STREET_WORD.match(word) for word in words) else None
    if _COMPANY.search(part):
        rest = _COMPANY.sub("", part).split()
        return "company" if rest and all(_NAME_WORD.match(word) for word in rest) else None
    if len(words) > 8 or part[-1] in ".!?:" or any(c.isdigit() for c in part):
        return None
    if not all(_NAME_WORD.match(word) for word in words):
        return None
    if not part.replace("[PERSON]", "").strip(" ,;") or (
        _name_words(part) and _name_words(part) <= sender
    ):
        return "person"
    if _TITLE.search(part):
        return "title"
    return None if len(words) > 1 and _VERB_END.search(words[-1]) else "name"


def _certain(parts: list[str]) -> bool:
    """The parts below one closing word are a signature: there is a proof, and at most the first
    of them is known by its capital letters alone (`Yazıcı Bozuk` looks like a name too). A bare
    site proves nothing: it is often the page that fails."""
    if not parts:
        return True
    if "name" in parts and (parts.index("name") or parts.count("name") > 1 or "person" in parts):
        return False
    if {"contact", "person", "company"} & set(parts):
        return True
    return "address" in parts and bool({"name", "title"} & set(parts))


def _signature_start(bare: list[str], start: int, end: int, sender: str) -> int | None:
    """The closing word a signature begins with. Read upwards; the part between two closing words
    must be a signature by itself."""
    first, below, count = None, [], 0
    who = _name_words(sender.split("<")[0])
    for i in range(end - 1, start - 1, -1):
        line = bare[i]
        if not line:
            continue
        count += 1
        if count > MAX_SIGNATURE_LINES:
            break
        if _CLOSING.match(line):
            if not _certain(below):
                break
            first, below = i, []
        elif not _RULE_LINE.match(line):
            parts = [_signature_part(part, who) for part in re.split(r"\s+\|\s+", line)]
            if None in parts:
                break
            below = parts + below
    return first


def _cut_tail(bare: list[str], start: int, end: int, counts: Counter, sender: str) -> int:
    """The end of a piece's text without the notices and the signature it ends with."""
    while True:
        while end > start and not bare[end - 1]:
            end -= 1
        first = end
        while first > max(start, end - MAX_NOTICE_LINES) and bare[first - 1]:
            first -= 1
        at = _notice_start(bare, first, end)
        if at is None and 0 < end - first <= 3 and _PRINTING.match(" ".join(bare[first:end])):
            at = first
        if at is None:
            break
        while at > start and (not bare[at - 1] or _RULE_LINE.match(bare[at - 1])):
            at -= 1
        counts["notices"] += 1
        end = at
    first = _signature_start(bare, start, end, sender)
    # Below a greeting alone the closing word is a greeting too, and what follows is the matter.
    if first is None or not any(
        line and not (_GREETING.match(line) or _CLOSING.match(line) or _RULE_LINE.match(line))
        for line in bare[start:first]
    ):
        return end
    counts["signatures"] += 1
    return first


def _folded(text: str) -> str:
    return " ".join(text.split()).casefold()


def _sections(bare: list[str], start: int, end: int) -> list[_Kept]:
    """A record's own text by heading: a description or a comment is one message's size. A
    heading that ends with a date (`## Comment 1 (2026-12-14)`) dates its text."""
    starts = [start, *(i for i in range(start + 1, end) if _HEADING.match(bare[i]))]
    parts = []
    for a, b in zip(starts, [*starts[1:], end], strict=True):
        words = _words(bare, a + 1 if _HEADING.match(bare[a]) else a, b)
        dated = _DATED_HEADING.match(bare[a])
        parts.append(_Kept(tuple(words), read_when(dated.group(1)) if dated else None))
    return [part for part in parts if part.words]


def _squeeze(lines: list[str]) -> list[str]:
    """One blank line where a removal left several."""
    return [line for n, line in enumerate(lines) if line.strip() or not n or lines[n - 1].strip()]


def _plain(text: str) -> list[str]:
    return [w for word in text.split() if (w := word.lstrip(">"))]


def _runs(texts: Iterable[str]) -> set[tuple[str, ...]]:
    """Every run of one to three words in these texts."""
    found = set()
    for text in texts:
        words = _plain(text)
        found.update(tuple(words[i : i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1))
    return found


def _covered(words: list[str], runs: set[tuple[str, ...]]) -> list[bool]:
    """Which words stand in these texts together with their neighbours."""
    size, out = min(3, len(words)), [False] * len(words)
    for i in range(len(words) - size + 1):
        if tuple(words[i : i + size]) in runs:
            out[i : i + size] = [True] * size
    return out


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
        # Texts in use that no mail has followed yet: most records have no mail, and then nobody
        # needs to know what of them is searched.
        self._pending: list[tuple[Cleaned, Callable, Callable | None]] = []
        self._searched: set[tuple[str, ...]] = set()  # word runs of the searched chunks

    def mail(self, text: str) -> Cleaned:
        """The text of one e-mail (`# subject`, From, Date, `## Body`)."""
        self._settle()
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
        headers = _headers(bare, start, len(lines))
        pieces = _pieces(lines, bare, start, len(lines), when, sender, headers)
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
        headers = _headers(bare, 0, len(lines), record=True)
        while i < len(lines):
            if bare[i].startswith(("```", "~~~")):
                fenced = not fenced
            block = None if fenced else headers.get(i)
            if block is None:
                i += 1
                continue
            end = next((n for n in range(block[0], len(lines)) if _HEADING.match(lines[n])), None)
            end = len(lines) if end is None else end
            if i > plain:
                pieces.append(_Piece(plain, plain, i, quoted=False))
            found = _pieces(lines, bare, i, end, None, "", headers)
            pieces += [p for p in found if p.end > p.start]
            i = plain = end
        if not pieces:
            return Cleaned(text, Counter(), kept=_sections(bare, 0, len(lines)))
        if plain < len(lines):
            pieces.append(_Piece(plain, plain, len(lines), quoted=False))
        self._settle()
        return self._clean(lines, bare, pieces, 0, record=True)

    def keep(
        self,
        cleaned: Cleaned,
        usable: Callable[[str], bool] = lambda text: True,
        searched: Callable[[str], list[str]] | None = None,
    ) -> None:
        """Only a copy that is searched may take another one away. `usable` judges a message by
        itself; `searched` gives the searched chunks of a text, and a message counts only when they
        hold all of it: a chunk can be refused for the log that is packed with the message."""
        self._pending.append((cleaned, usable, searched))
        self.counts.update(cleaned.counts)

    def _settle(self) -> None:
        for cleaned, usable, searched in self._pending:
            runs = None if searched is None else _runs(searched(cleaned.text))
            for kept in cleaned.kept:
                text = " ".join(kept.words)
                if usable(text) and (runs is None or all(_covered(_plain(text), runs))):
                    self._add(kept)
            self._searched |= runs or set()
            self._texts.append(_folded(cleaned.text))
        self._pending = []

    def loses(self, cleaned: Cleaned, before: list[str], after: list[str]) -> bool:
        """A message was searched in `before` and is neither in `after` (the searched chunks of the
        text without and with the cleaning) nor in the record: a removal also changes what is
        packed into one chunk."""
        was, now = _runs(before), _runs(after) | self._searched
        for message in cleaned.messages:
            words, run = _plain(" ".join(message)), 0
            for old, new in zip(_covered(words, was), _covered(words, now), strict=True):
                run = run + 1 if old and not new else 0
                if run >= min(3, len(words)):
                    return True
        return False

    def _add(self, kept: _Kept) -> None:
        self._kept.append(kept)
        n = len(self._kept) - 1
        for at in range(len(kept.words) - MIN_WORDS + 1):
            places = self._index[hash(kept.words[at : at + MIN_WORDS])]
            if len(places) < MAX_POSITIONS:
                places.append((n, at))

    @staticmethod
    def _other(kept: _Kept, piece: _Piece) -> bool:
        """Not the same person's words in the same message: who writes one answer to two questions
        means it twice."""
        return piece.message is None or kept.message is not piece.message

    def _match(self, words: list[str], piece: _Piece) -> tuple[int, _Kept | None]:
        """How many of these words, from the first on, stand in a kept message that this one does
        not contradict."""
        best, source = 0, None
        for n, at in self._index.get(hash(tuple(words[:MIN_WORDS])), ()):
            kept = self._kept[n]
            if piece.when and kept.when and piece.when.contradicts(kept.when):
                continue
            if not self._other(kept, piece):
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
            length, kept = self._match(words, piece)
            return kept if length == len(words) else None
        # A short text is the same message only with the same sender and date; a masked sender
        # may be anybody.
        if not (words and piece.sender and piece.when) or "[" in piece.sender:
            return None
        same = (tuple(words), piece.when, piece.sender)
        found = (k for k in self._kept if (k.words, k.when, k.sender) == same)
        return next((k for k in found if self._other(k, piece)), None)

    def _clean(self, lines, bare, pieces: list[_Piece], start: int, record: bool = False):
        counts: Counter = Counter()
        out = lines[:start]
        own_left, messages = False, []
        kept_at = len(self._kept)
        for piece in pieces:
            is_mail = piece.has_header or piece.quoted
            tail: Counter = Counter()
            end = piece.end
            if piece.has_header:
                end = _cut_tail(bare, piece.body, piece.end, tail, piece.sender)
            words = _words(bare, piece.body, end)
            messages.append(words)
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
                self._add(
                    _Kept(tuple(words), piece.when, piece.has_header, piece.sender, piece.message)
                )
        # What this text holds becomes known to the record only through `keep`.
        kept = self._forget(kept_at)
        repeated = not own_left and bool(counts)
        return Cleaned("\n".join(out).strip(), +counts, repeated, kept, messages)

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
            length, _ = self._match(rest, piece)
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
