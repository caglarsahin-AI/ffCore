"""Rule types of 08-lite: `secrets` (vendor patterns + entropy) and `tool_args` (regex on tool
arguments). `pii` lives in the engine because it combines recognizers with a PII policy."""

import bisect
import fnmatch
import json
import math
import re
from collections import Counter

from ffcore.guardrails.findings import Finding
from ffcore.guardrails.recognizers.regex import resolve_overlaps
from ffcore.guardrails.schemas import ToolArgsParams

ENTROPY_MIN_BITS = 3.5
ENTROPY_MIN_CHARS = 24

_VENDOR = (
    ("API_TOKEN", r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}", "vendor key pattern (sk-)"),
    ("API_TOKEN", r"\bAKIA[0-9A-Z]{16}\b", "vendor key pattern (AWS access key)"),
    ("API_TOKEN", r"\bgh[pousr]_[A-Za-z0-9]{36}\b", "vendor key pattern (GitHub token)"),
    ("API_TOKEN", r"\bxox[abprs]-[A-Za-z0-9-]{10,}", "vendor key pattern (Slack token)"),
    (
        "API_TOKEN",
        r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
        "JSON web token",
    ),
    ("API_TOKEN", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "private key block"),
    # 32+ hex with letters and digits: below the entropy floor (hex tops out near 4 bits/char),
    # so it gets its own pattern (K-SEN-0032).
    (
        "API_TOKEN",
        r"\b(?=[0-9a-fA-F]*[a-fA-F])(?=[0-9a-fA-F]*[0-9])[0-9a-fA-F]{32,}\b",
        "hex secret (32+ characters)",
    ),
    (
        "PASSWORD",
        r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s:@/]+:[^\s@/]+@",
        "connection string with password",
    ),
)
_VENDOR_RE = [(cat, re.compile(pat), ev) for cat, pat, ev in _VENDOR]
# "password: X", "şifre X", "parola=X", "DB_PASSWORD=X": the value after the keyword. The
# keyword may follow `_` (an env variable, K-247-0002) but not run on into a longer name
# (`PASSWORD_MIN_LENGTH`, `password_hash`). With a separator the value is always a finding;
# without one it is a finding only when it is not prose or a name (`_is_prose_value`, BUG-247).
_ASSIGNMENT = re.compile(
    r"(?i)(?<![^\W_])(?P<keyword>password|passwd|pwd|şifre(?:m|si|niz)?|parola(?:m|sı)?)\b"
    r"(?:\s*(?P<sep>[:=]|\bis\b))?\s*"
    r"(?P<value>[^\s,;]{6,})"
)
_PROSE_EDGE = "\"'()[]{}.:!?-"
_PROSE_JOIN = re.compile(r"[-_./]")
_TOKEN = re.compile(r"[A-Za-z0-9_\-+/=]{" + str(ENTROPY_MIN_CHARS) + ",}")
# FOLLOWUP-106: a token shorter than ENTROPY_MIN_CHARS is a finding only when a credential word
# names it ("API_KEY=", "Authorization: Bearer", "token:", "the secret is"); at these lengths
# entropy does not separate keys from codes and names, the word does. Its value is checked like
# the long tokens' (no digits-only, no word, no plain identifier).
SHORT_TOKEN_MIN_CHARS = 13
_CREDENTIAL_WORD = (
    r"api[_-]?key|access[_-]?key|client[_-]?secret|secret[_-]?key|secret|token|authorization"
    # "anahtar" alone is too common ("anahtar teslim"): only its credential compounds count
    # (r1 MAJOR-5).
    r"|bearer|(?:erişim|erisim|api|gizli)\s+anahtar(?:ı|i)?"
)
# Values that are names, not secrets (r1 MAJOR-5): a camelCase or PascalCase name of whole
# humps (`getAccessToken`, `BearerTokenRequired`, `TeslimProjeleri`) and a ticket id (letters
# then digits, `INC0012345678`).
_CODE_NAME = re.compile(r"(?:[a-z]{2,}|[A-Z][a-z]{2,})(?:[A-Z][a-z]{2,})+")
_TICKET_ID = re.compile(r"[A-Z]{2,6}\d{6,}")
_SHORT_TOKEN = re.compile(
    # One `\s*` inside the optional separator group, one after it: whitespace has a single way
    # to match, so a word followed by many spaces is linear (r1 MAJOR-4: two `\s*` around an
    # optional group backtracked quadratically, 20,000 spaces took 43 s).
    r"(?i)\b(?P<word>" + _CREDENTIAL_WORD + r")\b" + "[\"']?" + r"(?:\s*(?:[:=]|\bis\b))?\s*"
    "[\"']?"
    r"(?:(?:bearer|basic)\s+)?"
    r"(?P<value>[A-Za-z0-9_\-+/=]{"
    + str(SHORT_TOKEN_MIN_CHARS)
    + ","
    + str(ENTROPY_MIN_CHARS - 1)
    + r"})(?![A-Za-z0-9_\-+/=])"
)
_UUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
# An absolute path assigned to an upper-case setting named `*_FILE`, `*_PATH` or `*_DIR`
# (`DB_PASSWORD_FILE=/run/secrets/db`, a compose or `.env` line): a path, not a secret
# (FOLLOWUP-253). Only a path whose every segment is shorter than a token; a long random
# segment is still under the entropy check, and so is any path without such a setting name.
_SETTING_PATH = re.compile(
    r"(?<![\w])[A-Z][A-Z0-9_]*_(?:FILE|PATH|DIR)[ \t]*[:=][ \t]*(?P<path>/[\w.\-/]+)"
)


def _setting_path_spans(text: str) -> list[tuple[int, int]]:
    return [
        m.span()
        for m in _SETTING_PATH.finditer(text)
        if all(len(part) < ENTROPY_MIN_CHARS for part in m.group("path").split("/"))
    ]


# `/` too: a data-source document name is `<source_key>/<folder>/<file>` (BUG-246).
_SEGMENTS = re.compile(r"[-_/]")
_VOWELS = set("aeiouy")
_CONSONANT_RUN = re.compile(r"[^aeiouy]{3,}")
_TAG = re.compile(r"[a-z]{1,3}[0-9]*|[a-z]{1,3}[0-9]+[a-z]?")  # v2, q3, p4, kdv, b, el
_CODE = re.compile(r"[A-Z]{2,6}")  # PRSIM, SZL, HBYS: plain only before a number segment
# Words have about a third or more vowels (Turkish and English); random letters about a fifth.
# Measured: words 0.36-0.57, random lowercase 0.00-0.17 (08 review r1). Entropy does not
# separate them at these lengths (both 2.5-3.4 bits/char). Case is normalized first, so the
# same test applies to upper-case segments, and a run of 3 consonants already ends a word
# (08 review r2: random 2-segment exemption 2 % -> 0.1 %).
WORD_MIN_VOWEL_SHARE = 0.3
# Letters that passed only as a tag or a code are unverified; this many of them, in three or
# more segments, make the value token-like whatever its shape (08 review r2, K-SEN-0043).
MAX_UNVERIFIED_LETTERS = 15


def _is_word(part: str) -> bool:
    low = part.lower()
    if not low.isalpha() or len(low) < 4 or not (part.islower() or part.isupper()):
        return False
    vowels = sum(ch in _VOWELS for ch in low) / len(low)
    return vowels >= WORD_MIN_VOWEL_SHARE and not _CONSONANT_RUN.search(low)


def is_plain_identifier(value: str) -> bool:
    """A name built from plain words and numbers (`SZL-2025-003_temizlik-hizmet`, a document
    name in every SOURCES block; `ik-paylasim/politikalar/izin`, a data-source path). Every
    `-`/`_`/`/` segment must be digits, a word (case-normalized: at least WORD_MIN_VOWEL_SHARE
    vowels, no run of 3 consonants), a short tag (`v2`, `q3`, `kdv`), or an upper-case code of
    2-6 letters directly before a number segment (`PRSIM-1234`). With three or more segments,
    more than MAX_UNVERIFIED_LETTERS letters in tags and codes also end the exemption. Anything
    else (random letters of either case, letters and digits mixed) stays under the entropy
    check (plan/18 F4 finding; 08 review r1, r2; BUG-246 for `/`)."""
    parts = [p for p in _SEGMENTS.split(value) if p]
    if len(parts) < 2:
        return False
    unverified = 0
    for index, part in enumerate(parts):
        following = parts[index + 1] if index + 1 < len(parts) else ""
        if part.isdigit() or _is_word(part):
            continue
        if _TAG.fullmatch(part.lower()) and (
            part.islower() or part.isupper() or not part.isalpha()
        ):
            unverified += sum(ch.isalpha() for ch in part)
        elif _CODE.fullmatch(part) and following.isdigit():
            unverified += len(part)
        else:
            return False
    return not (len(parts) >= 3 and unverified > MAX_UNVERIFIED_LETTERS)


def _is_prose_value(value: str, *, joined: bool) -> bool:
    """A value after a password keyword with no separator that is prose or a name, not a
    password (BUG-247): "Şifre sıfırlama talepleri", `password-reset-guide.md`,
    `password-2025-policy.pdf`. Edge punctuation and quotes are dropped, the rest is split at
    `-`/`_`/`.`/`/`; every part must be letters only (any script, Turkish included) or digits
    only, and one part letters. A digit part is allowed only in a name joined to the keyword
    (`joined`, no space between) with two letter parts (`password-2025-policy.pdf`); a word and
    a number (`Summer.2024`, r1 MAJOR-1) or words and a number after a space (`Blue-Horse-42`,
    r2 MINOR-1) are passwords. A value that opens with a quote (`"letmein!"`), a part mixing
    letters and digits (`hunter2`, `Abc12345`), any other symbol, or digits alone (`123456`)
    keeps the finding. Known limit: letters only in any script (`hunter`, `Güvenli`,
    `correct-horse-battery-staple`) is prose."""
    if value[:1] in "\"'":
        return False
    parts = [p for p in _PROSE_JOIN.split(value.strip(_PROSE_EDGE)) if p]
    if not parts or not all(p.isalpha() or p.isdigit() for p in parts):
        return False
    letters = sum(p.isalpha() for p in parts)
    if letters == len(parts):
        return True
    return joined and letters >= 2


def shannon_bits(value: str) -> float:
    counts = Counter(value)
    return -sum(n / len(value) * math.log2(n / len(value)) for n in counts.values())


def find_secrets(text: str) -> list[Finding]:
    return _resolve_keeping_residue(text, _secret_hits(text, passwords=True))


def find_api_tokens(text: str) -> list[Finding]:
    """API_TOKEN findings alone, with overlaps resolved among them (Kapı 0 document names,
    BUG-246). Without the password rules, so a password keyword before a key (its PASSWORD
    finding outscores the token's) does not hide the key (r1 MAJOR-1)."""
    return _resolve_keeping_residue(text, _secret_hits(text, passwords=False))


def _resolve_keeping_residue(text: str, hits: list[Finding]) -> list[Finding]:
    """`resolve_overlaps`, then the part of each losing hit outside every kept finding becomes a
    finding of its own (same category and score): a token that starts left of a password keyword
    (`Ab…_pwd=<value>`) no longer shows its left part under `redact` or `mask` (FOLLOWUP-251).
    A part that is only a name or a number once its edge separators are dropped (`DB_PASSWORD=`
    before the PASSWORD value) is not a secret and stays as it is. Rounds repeat until no new part
    is found; each round covers at least one more character, and kept findings never overlap."""
    kept = resolve_overlaps(hits)
    while True:
        spans = sorted((f.start, f.end) for f in kept)
        residue = [
            Finding(
                hit.category,
                start,
                end,
                hit.score,
                f"{hit.evidence} (outside an overlapping finding)",
                text[start:end],
            )
            for hit in hits
            for start, end in _outside(hit.start, hit.end, spans)
            if not _is_inert(text[start:end])
        ]
        if not residue:
            return kept
        kept = sorted([*kept, *resolve_overlaps(residue)], key=lambda f: f.start)


_RESIDUE_EDGE = "=:+/-_ "
# An environment variable name (`DB_PASSWORD`, `POSTGRES_PASSWORD`): upper-case letters, digits
# and `_`. Known limit: an upper-case-only fragment of a token reads as a name.
_ENV_NAME = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*")
_KEY_WORD = re.compile(
    r"(?i)password|passwd|pwd|şifre(?:m|si|niz)?|parola(?:m|sı)?"
    r"|api|key|token|secret|access|client|bearer|auth"
)


def _is_inert(part: str) -> bool:
    """A leftover part that carries no secret: separators only, a number, an environment variable
    name, or `-`/`_`/`/` segments that are each digits, a word, a short tag or a credential
    keyword (`api_key`, `db-password`)."""
    core = part.strip(_RESIDUE_EDGE)
    if not core or core.isdigit() or _ENV_NAME.fullmatch(core):
        return True
    return all(
        seg.isdigit()
        or _is_word(seg)
        or _KEY_WORD.fullmatch(seg)
        or (_TAG.fullmatch(seg.lower()) and (seg.islower() or seg.isupper()))
        for seg in _SEGMENTS.split(core)
        if seg
    )


def _outside(start: int, end: int, spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The parts of [start, end) outside the sorted, non-overlapping `spans`."""
    parts = []
    i = bisect.bisect_left(spans, (start, start))
    if i > 0 and spans[i - 1][1] > start:
        i -= 1
    cursor = start
    while i < len(spans) and spans[i][0] < end:
        if spans[i][0] > cursor:
            parts.append((cursor, spans[i][0]))
        cursor = max(cursor, spans[i][1])
        i += 1
    if cursor < end:
        parts.append((cursor, end))
    return parts


def _secret_hits(text: str, *, passwords: bool) -> list[Finding]:
    hits = []
    for category, pattern, evidence in _VENDOR_RE:
        if category == "PASSWORD" and not passwords:
            continue
        for m in pattern.finditer(text):
            hits.append(Finding(category, m.start(), m.end(), 0.95, evidence, m.group(0)))
    if passwords:
        for m in _ASSIGNMENT.finditer(text):
            joined = m.start("value") == m.end("keyword")
            if not m.group("sep") and _is_prose_value(m.group("value"), joined=joined):
                continue
            start, end = m.span("value")
            hits.append(Finding("PASSWORD", start, end, 0.9, "password keyword", m.group("value")))
    paths = _setting_path_spans(text)

    def in_path(start: int, end: int) -> bool:
        return any(p_start <= start and end <= p_end for p_start, p_end in paths)

    for m in _TOKEN.finditer(text):
        value = m.group(0)
        if (
            in_path(*m.span())
            or _UUID.fullmatch(value)
            or value.isdigit()
            or value.isalpha()
            or is_plain_identifier(value)
        ):
            continue
        bits = shannon_bits(value)
        if bits >= ENTROPY_MIN_BITS:
            hits.append(
                Finding(
                    "API_TOKEN",
                    m.start(),
                    m.end(),
                    0.8,
                    f"high entropy {bits:.1f} bits/char",
                    value,
                )
            )
    for m in _SHORT_TOKEN.finditer(text):
        value = m.group("value")
        if (
            in_path(*m.span("value"))
            or value.isdigit()
            or _is_word(value)
            or is_plain_identifier(value)
            or _CODE_NAME.fullmatch(value)
            or _TICKET_ID.fullmatch(value)
        ):
            continue
        start, end = m.span("value")
        word = m.group("word").lower()
        hits.append(
            Finding(
                "API_TOKEN", start, end, 0.85, f"credential word '{word}' before the value", value
            )
        )
    return hits


class ToolArgumentsNotObject(ValueError):
    """`args` was configured but the tool arguments are not a JSON object."""


def find_tool_arg_violations(text: str, params: dict, tool: str | None) -> list[Finding]:
    spec = ToolArgsParams.model_validate(params)
    if tool is None or not any(fnmatch.fnmatchcase(tool, name) for name in spec.tools):
        return []
    spans: list[tuple[int, str]] = []
    if spec.args is None:
        spans.append((0, text))
    else:
        try:
            arguments = json.loads(text)
        except json.JSONDecodeError:
            arguments = None
        if not isinstance(arguments, dict):
            raise ToolArgumentsNotObject("tool arguments are not a JSON object")
        # Offsets refer to the argument value, not the JSON text; the event shows which argument.
        spans.extend((0, str(arguments[name])) for name in spec.args if name in arguments)
    hits = []
    for i, pattern in enumerate(spec.patterns):
        compiled = re.compile(pattern)
        for offset, value in spans:
            for m in compiled.finditer(value):
                hits.append(
                    Finding(
                        f"tool_args:{i}",
                        offset + m.start(),
                        offset + m.end(),
                        1.0,
                        f"pattern {i} matched in tool {tool}",
                        m.group(0),
                    )
                )
    return hits
