"""Named text filters for ingest (19, C6 additive `text_filter`).

A filter runs on the converted text before silver is written, so silver, gold and everything the
model sees are masked; raw stays byte for byte (plan/19 şart 1, K-M3S-0003). Filters are named,
never callables: the document records `<name>@<version>` and a reindex can tell which rule made
its text.

`pii_regex` reuses 08-lite's checksummed recognizers and redacts each finding to its `[CODE]`
label; person names are not caught by it. `pii_ner` (08 tam 1b) adds person names from the NER
model, asked over HTTP (`POST /api/v1/internal/guardrails/ner`: ingest runs in the worker or the
ingest-raw CLI, never in the API process that holds the model); a regex finding always wins
over an overlapping name. NER unreachable fails the text, it is never written unmasked. What the
model found is kept (04-10, `ner_store`), so the same text is not asked twice.
"""

from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from ffcore.guardrails.masking import redact_label
from ffcore.guardrails.recognizers.regex import recognize

if TYPE_CHECKING:
    from ffcore.core.config import Settings

TextFilterName = Literal["pii_regex", "pii_ner"]
# 325: the filter a document's source or ingest asked, kept when another one was applied
# (`INGEST_NAME_MASKING=false`); the label `text_filter` says what was applied.
REQUESTED = "text_filter_requested"

# Bump when the categories or recognizers change: the label changes, so does text_hash.
# 2: a card number beside other digits (FOLLOWUP-316); `pii_ner` holds the same recognizers.
PII_REGEX_VERSION = 2
PII_REGEX_CATEGORIES = ("EMAIL_ADDRESS", "TR_PHONE", "TR_NATIONAL_ID", "TR_IBAN", "CREDIT_CARD")
PII_NER_VERSION = 2
PII_NER_CATEGORIES = ("PERSON",)


def _redact(text: str, findings) -> tuple[str, Counter]:
    counts: Counter = Counter()
    parts, at = [], 0
    for f in sorted(findings, key=lambda f: f.start):
        parts.append(text[at : f.start])
        parts.append(redact_label(f.category))
        counts[f.category] += 1
        at = f.end
    parts.append(text[at:])
    return "".join(parts), counts


def ner_client():
    """The workers' NER: the API process holds the model (08 tam 1b S2). Asks it every time (the
    readiness check needs that); `PiiNerFilter` goes through `ner_store`."""
    from ffcore.core.config import get_settings
    from ffcore.guardrails.recognizers.ner import HttpNer

    return HttpNer(get_settings())


@dataclass(frozen=True)
class PiiRegexFilter:
    name: str = "pii_regex"
    version: int = PII_REGEX_VERSION

    @property
    def label(self) -> str:
        return f"{self.name}@{self.version}"

    def apply(self, text: str) -> tuple[str, Counter]:
        """(masked text, findings per category). Counts only: no value leaves this function."""
        return _redact(text, recognize(text, PII_REGEX_CATEGORIES))

    async def mask(self, text: str) -> tuple[str, Counter]:
        return self.apply(text)


@dataclass(frozen=True)
class PiiNerFilter:
    name: str = "pii_ner"
    version: int = PII_NER_VERSION

    @property
    def label(self) -> str:
        return f"{self.name}@{self.version}"

    async def mask(self, text: str) -> tuple[str, Counter]:
        """`pii_regex` plus person names; a name is cut to the parts outside the regex findings
        (r1 MINOR-5), never dropped whole and never over a regex finding."""
        base = recognize(text, PII_REGEX_CATEGORIES)
        from ffcore.core.config import get_settings
        from ffcore.guardrails.recognizers.ner import trim_names
        from ffcore.knowledge import ner_store

        names = []
        if text.strip():
            names = await ner_store.find(ner_client(), text, PII_NER_CATEGORIES, get_settings())

        # Cut to the parts outside the regex findings (r1 MINOR-5), never dropped whole.
        return _redact(text, [*base, *trim_names(text, names, base)])


TextFilter = PiiRegexFilter | PiiNerFilter
_FILTERS = {"pii_regex": PiiRegexFilter(), "pii_ner": PiiNerFilter()}

# Metadata keys that are identifiers or bookkeeping, not text a person wrote: left as given.
# `kb_id` is the knowledge base's random UUID: about 1 in 430 has hex groups that read as a
# Luhn-valid card number, which stopped the ingest and rewrote the id (FOLLOWUP-248);
# `data_source_id` is one too (R-316-0001 NOTE 2).
UNMASKED_KEYS = frozenset(
    {"kb_id", "source", "source_item_id", "data_source_id", "text_filter", REQUESTED}
)


def refresh_metadata(metadata: dict) -> dict:
    """The metadata of a document masked by an older version of its filter, masked by today's
    (FOLLOWUP-316): it is masked when the document is registered, and a silver rebuild does not
    register it again. Regex only: person names were masked then, and that has not changed."""
    current = resolve(str(metadata["text_filter"]).split("@", 1)[0]).label
    if metadata["text_filter"] == current:
        return metadata
    counts = Counter(metadata.get("text_filter_meta_counts") or {})

    def one(value):
        if isinstance(value, str):
            masked, found = _FILTERS["pii_regex"].apply(value)
            counts.update(found)
            return masked
        return [one(v) for v in value] if isinstance(value, list) else value

    fresh = {k: (v if k in UNMASKED_KEYS else one(v)) for k, v in metadata.items()}
    return {**fresh, "text_filter": current, "text_filter_meta_counts": dict(counts)}


async def mask_metadata(f: TextFilter, metadata: dict) -> tuple[dict, Counter]:
    """Every string value (and string in a list) of a C6 metadata mapping through the filter,
    except UNMASKED_KEYS (r1 MAJOR-2: titles, breadcrumbs and links carry e-mail addresses too)."""
    counts: Counter = Counter()

    async def one(value):
        if isinstance(value, str):
            masked, found = await f.mask(value)
            counts.update(found)
            return masked
        if isinstance(value, list):
            return [await one(v) for v in value]
        return value

    return {k: (v if k in UNMASKED_KEYS else await one(v)) for k, v in metadata.items()}, counts


def applied_filter(asked: str | None, settings: "Settings") -> str | None:
    """The filter applied for `asked` (325): `pii_ner` is applied as `pii_regex` when
    `INGEST_NAME_MASKING=false`; anything else as asked. Never less than asked otherwise."""
    if asked == "pii_ner" and not settings.ingest_name_masking:
        return "pii_regex"
    return asked


def asked_filter(metadata: dict) -> str | None:
    label = metadata.get("text_filter")
    return metadata.get(REQUESTED) or (None if label is None else str(label).split("@", 1)[0])


async def apply_setting(metadata: dict, settings: "Settings") -> dict:
    """A registered document's metadata under today's `INGEST_NAME_MASKING` (325), before it is
    converted again: the label becomes the applied filter's and the asked one is kept. Back to
    `pii_ner`, the metadata registered without names masked is masked by it now; to
    `pii_regex`, metadata masked with names stays masked."""
    label = metadata.get("text_filter")
    if label is None:
        return metadata
    asked = asked_filter(metadata)
    applied = resolve(applied_filter(asked, settings))
    if label == applied.label:
        return metadata
    out = {**metadata, REQUESTED: asked, "text_filter": applied.label}
    if applied.name == "pii_ner" and not str(label).startswith("pii_ner@"):
        out, found = await mask_metadata(applied, out)
        counts = Counter(metadata.get("text_filter_meta_counts") or {})
        counts.update(found)
        out["text_filter_meta_counts"] = dict(counts)
    return out


def resolve(name: str) -> TextFilter:
    """The filter registered under `name`; an unknown name is an error, never a pass-through."""
    try:
        return _FILTERS[name]
    except KeyError:
        raise ValueError(f"unknown text filter {name!r} (known: {', '.join(_FILTERS)})") from None
