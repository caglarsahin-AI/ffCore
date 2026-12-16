"""FOLLOWUP-316: a card number next to other digits (expiry date, CVV, a date, a line number) was
not found: the digits joined into one number that failed Luhn. Only published test numbers here.
"""

import random
import time

import pytest

from ffcore.guardrails.engine import _pii_findings
from ffcore.guardrails.recognizers.regex import (
    Finding,
    luhn_valid,
    recognize,
    resolve_keeping_rest,
    tc_valid,
)
from ffcore.guardrails.schemas import PiiPolicySpec, Rule
from ffcore.knowledge import ingest_mask

VISA, GROUPED = "4111111111111111", "4111 1111 1111 1111"
PUBLISHED = {
    "visa": VISA,
    "visa 19": "4000000000000000006",
    "mastercard": "5555555555554444",
    "mastercard 2": "2223003122003222",
    "amex": "378282246310005",
    "diners": "30569309025904",
    "discover": "6011111111111117",
    "jcb": "3530111333300000",
    "unionpay": "6200000000000005",
    "troy": "9792000000000003",
}


def cards(text):
    return [f.value for f in recognize(text) if f.category == "CREDIT_CARD"]


def grouped(number):
    sizes = {15: (4, 6, 5), 14: (4, 6, 4)}.get(len(number), (4, 4, 4, 4, 3))
    out, at = [], 0
    for size in sizes:
        out.append(number[at : at + size])
        at += size
    return " ".join(g for g in out if g)


@pytest.mark.parametrize("card", [VISA, GROUPED, GROUPED.replace(" ", "-")])
@pytest.mark.parametrize(
    "text",
    [
        "{} 12/26",
        "{} 12/26 123",
        "{} 12 26 123",
        "{} 123",
        "{}-1226",
        "2026-12-16 {}",
        "2026-12-16 10-30-45 {} 12/26",
        "no 5 {}",
        "05321234567 {}",
        "{} 100 250 4000",
    ],
)
def test_316_a_card_beside_other_digits_is_found(card, text):
    found = cards(text.format(card))
    assert len(found) == 1 and card in found[0]
    # At most one neighbour joins by chance (a 19 digit Visa number is a card as well).
    assert len(found[0]) <= len(card) + 4


@pytest.mark.parametrize("name", PUBLISHED)
@pytest.mark.parametrize("shape", [str, grouped])
def test_316_every_scheme_is_found_beside_an_expiry_date(name, shape):
    number = PUBLISHED[name]
    assert luhn_valid(number), name
    for text in (f"{shape(number)} 12/26", f"16-12-2026 {shape(number)}"):
        assert any(shape(number) in found for found in cards(text)), text


def test_316_two_cards_side_by_side_are_both_covered():
    text = f"{GROUPED} 5555 5555 5555 4444 12/26"
    left = text
    for found in cards(text):
        left = left.replace(found, "#")
    assert "1111" not in left and "4444" not in left


def test_316_what_was_found_alone_is_still_found():
    chance = random.Random(316)
    for _ in range(2000):
        digits = "".join(chance.choices("0123456789", k=chance.randrange(13, 20)))
        cuts = sorted(chance.sample(range(1, len(digits)), chance.randrange(0, 5)))
        parts = [digits[a:b] for a, b in zip([0, *cuts], [*cuts, None], strict=True)]
        text = chance.choice(" -").join(parts)
        if luhn_valid(digits):
            assert cards(f"no: {text}."), text


@pytest.mark.parametrize(
    "text",
    [
        "Sipariş 1234 5678 9012 3456 78",  # no card starts with 1
        f"{VISA}1226",  # one long number
        "2026-12-16 10-30-45 2026-12-17",
        "40 12 88 88 88 88 18 81 12 3",  # 4012888888881881 in pairs: a row of small numbers
        "0532 123 45 67 0533 123 45 68",
    ],
)
def test_316_other_digits_are_not_a_card(text):
    assert cards(text) == []


def test_316_a_long_run_of_digits_stays_fast():
    cards_and_ids = f"kimlik 10000000146 {GROUPED} 12/26, " * 5_000
    for text in ("4" * 200_000, "4111 " * 40_000, "1-" * 100_000, "12 " * 70_000, cards_and_ids):
        started = time.perf_counter()
        recognize(text)
        assert time.perf_counter() - started < 5


def test_316_the_filter_version_tells_the_texts_apart():
    regex, ner = ingest_mask.resolve("pii_regex"), ingest_mask.resolve("pii_ner")
    assert (regex.label, ner.label) == ("pii_regex@2", "pii_ner@2")
    masked, counts = regex.apply(f"Kart {GROUPED} 12/26")
    assert masked == "Kart [CREDIT_CARD] 12/26" and counts == {"CREDIT_CARD": 1}


def test_316_metadata_of_an_older_filter_is_masked_again():
    old = {
        "title": f"Kart {GROUPED} 12/26",
        "kb_id": "5d3c2b1a-0f9e-4e8d-4111-111111111111",
        "text_filter": "pii_ner@1",
        "text_filter_meta_counts": {"PERSON": 1},
    }
    new = ingest_mask.refresh_metadata(old)
    assert new["title"] == "Kart [CREDIT_CARD] 12/26" and new["kb_id"] == old["kb_id"]
    assert new["text_filter"] == "pii_ner@2"
    assert new["text_filter_meta_counts"] == {"PERSON": 1, "CREDIT_CARD": 1}
    assert ingest_mask.refresh_metadata(new) is new


def luhn_number(chance, prefix, length):
    body = prefix + "".join(chance.choices("0123456789", k=length - len(prefix) - 1))
    return next(body + c for c in "0123456789" if luhn_valid(body + c))


def tc_number(chance):
    while True:
        value = str(chance.randrange(10**10, 10**11))
        d = [int(c) for c in value[:9]]
        tenth = (sum(d[::2]) * 7 - sum(d[1::2])) % 10
        value = value[:9] + str(tenth) + str((sum(d) + tenth) % 10)
        if tc_valid(value):
            return value


def open_digits(text, secret):
    """The digits of `secret` (it stands once in `text`) outside every finding."""
    at = text.index(secret)
    covered = {n for f in recognize(text) for n in range(f.start, f.end)}
    return "".join(c for n, c in enumerate(secret, at) if c.isdigit() and n not in covered)


@pytest.mark.parametrize(
    "shape", ["Kimlik {tc} {card}", "Kimlik {card} {tc}", "Kimlik {tc}-{card}"]
)
def test_316_r1_a_national_id_beside_a_card_leaves_no_digit_open(shape):
    """The id scores higher: a card that joined its digits by chance was dropped whole."""
    chance = random.Random(49)
    for _ in range(3000):
        card = grouped(luhn_number(chance, "4", 16))
        text = shape.format(tc=tc_number(chance), card=card)
        assert open_digits(text, card) == "", text


@pytest.mark.parametrize(("prefix", "length"), [("62", 19), ("67", 18), ("67", 19), ("9", 16)])
def test_316_r1_a_long_card_alone_is_covered_to_its_last_digit(prefix, length):
    """16 of its digits can be a card by chance; the others stayed open."""
    chance = random.Random(50)
    for _ in range(2000):
        number = luhn_number(chance, prefix, length)
        card = " ".join(number[n : n + 4] for n in range(0, length, 4))
        assert open_digits(f"no: {card}.", card) == "", card


@pytest.mark.parametrize("space", ["\u00a0", "\u202f"])
def test_316_r1_a_no_break_space_is_a_space(space):
    card = GROUPED.replace(" ", space)
    iban = "TR33 0006 1005 1978 6457 8413 26".replace(" ", space)
    for text in (f"Kart {card}", f"Kart {card}{space}12/26"):
        assert cards(text) == [card]
    assert [(f.category, f.value) for f in recognize(f"IBAN {iban}")] == [("TR_IBAN", iban)]


def test_316_r1_among_other_digits_luhn_and_the_prefix_both_count():
    assert cards("4111 1111 1111 1112 12/26") == []  # not Luhn valid
    other = luhn_number(random.Random(51), "9", 16)
    assert cards(f"{grouped(other)} 12/26") == []  # Luhn valid, no such card
    # Alone it is found, also in a text with a known card.
    assert cards(f"{GROUPED}, {grouped(other)}") == [GROUPED, grouped(other)]


@pytest.mark.parametrize("prefix", ["22", "27", "51", "55", "50", "67", "35", "62"])
def test_316_r1_every_prefix_of_sixteen_digits(prefix):
    card = grouped(luhn_number(random.Random(52), prefix, 16))
    assert open_digits(f"{card} 12/26", card) == ""


@pytest.mark.parametrize("prefix", ["30", "36", "38"])
def test_316_r1_every_prefix_of_diners(prefix):
    card = grouped(luhn_number(random.Random(53), prefix, 14))
    assert open_digits(f"{card} 12/26", card) == ""


def test_316_r1_small_groups_are_not_joined_to_a_card():
    # 4111 111 111 111 111 and 4111 1111 1111 111 1: no card is written like this beside digits.
    assert cards("4111 111 111 111 111 12/26") == []
    assert cards("4111 1111 1111 111 1 12/26") == []


def test_316_r1_metadata_lists_and_ids():
    old = {
        "labels": ["özet", f"{GROUPED} 12/26"],
        "data_source_id": "5d3c2b1a-0f9e-4e8d-4111-111111111111",
        "text_filter": "pii_regex@1",
    }
    new = ingest_mask.refresh_metadata(old)
    assert new["labels"] == ["özet", "[CREDIT_CARD] 12/26"]
    assert new["data_source_id"] == old["data_source_id"]


@pytest.mark.parametrize("shape", ["{card} {phone}", "{phone} {card}", "1234 5678 {phone}"])
def test_316_r2_a_phone_beside_a_card_leaves_no_digit_open(shape):
    """A card that took the first group of the phone by chance left its other seven digits."""
    chance = random.Random(54)
    for _ in range(3000):
        card = grouped(luhn_number(chance, "4", 16))
        phone = f"05{chance.randrange(10, 60)} {chance.randrange(100, 1000)} 45 67"
        text = shape.format(card=card, phone=phone)
        assert open_digits(text, phone) == "", text


def test_316_r2_an_iban_beside_numbers_leaves_no_digit_open():
    iban, chance = "TR33 0006 1005 1978 6457 8413 26", random.Random(55)
    for _ in range(5000):
        numbers = " ".join(str(chance.randrange(1000, 10000)) for _ in range(4))
        text = f"Kart hesabi {iban} {numbers}"
        assert open_digits(text, iban[2:]) == "", text


def test_316_r2_a_date_beside_an_id_is_not_a_card():
    chance = random.Random(56)
    iban = "TR33 0006 1005 1978 6457 8413 26"
    for _ in range(3000):
        day = f"20{chance.randrange(10, 30)}-{chance.randrange(10, 13)}-{chance.randrange(10, 29)}"
        numbers = " ".join(str(chance.randrange(1000, 10000)) for _ in range(3))
        assert cards(f"TC kimlik {tc_number(chance)} {day}") == []
        assert cards(f"IBAN {iban} {numbers}") == []


def test_316_r2_findings_come_in_the_order_of_the_text():
    chance = random.Random(57)
    for _ in range(1000):
        card, phone = grouped(luhn_number(chance, "4", 16)), "0532 123 45 67"
        text = f"Kimlik {card} {tc_number(chance)} a@example.test {card} {phone}"
        found = recognize(text)
        assert all(a.end <= b.start for a, b in zip(found, found[1:], strict=False)), text
        assert all(f.value == text[f.start : f.end] for f in found)


def test_316_r2_shapes_at_the_edge():
    other = luhn_number(random.Random(58), "9", 16)
    for space in (" ", " ", " "):
        alone = grouped(other).replace(" ", space)
        assert cards(f"no: {alone}.") == [alone]
    assert cards("4111 1111 1111 11 11 12/26") == []  # no card ends in such groups


@pytest.mark.parametrize("shape", ["{number} {card}", "{card} {number}"])
def test_316_r2_a_custom_pattern_beside_a_card_leaves_no_digit_open(shape):
    """The engine adds the custom patterns after the recognizers and resolves once more."""
    pii = PiiPolicySpec(
        categories={"CREDIT_CARD": {"enabled": True}, "TR_PLATE": {"enabled": True}},
        custom_patterns=[
            {"name": "no", "category": "TR_PLATE", "pattern": r"\b\d{8}\b", "score": 0.9}
        ],
    )
    chance = random.Random(59)
    for _ in range(2000):
        card = grouped(luhn_number(chance, "4", 16))
        text = shape.format(number=chance.randrange(10**7, 10**8), card=card)
        found = [f for f, _, _ in _pii_findings(text, Rule(type="pii", stages=["input.pre"]), pii)]
        covered = {n for f in found for n in range(f.start, f.end)}
        at = text.index(card)
        assert all(n in covered for n, c in enumerate(card, at) if c.isdigit()), text


@pytest.mark.parametrize(
    "shape", ["TR28 {iban} {n7} {card} 5", "TR28 {iban}-{n8} {card} 2026-12-16"]
)
def test_316_r3_a_card_cut_by_an_iban_is_not_taken_by_a_weaker_phone(shape):
    """The IBAN beat the joined card; a chance phone then took the first group of the real one."""
    chance = random.Random(61)
    for _ in range(6000):
        iban = " ".join(str(chance.randrange(1000, 10000)) for _ in range(5)) + " 43"
        card = grouped(luhn_number(chance, "6011", 16))
        n7, n8 = f"0{chance.randrange(10**5, 10**6)}", chance.randrange(10**7, 10**8)
        text = shape.format(iban=iban, n7=n7, n8=n8, card=card)
        assert open_digits(text, card) == "", text


def test_316_r3_the_rest_of_findings_covers_everything_in_order():
    """By hand, not from text: overlaps in any number of rounds end, sorted and without a gap."""
    chance = random.Random(62)
    for _ in range(5000):
        text = "".join(chance.choice("ab12 -\n") for _ in range(60))
        hits = []
        for _ in range(chance.randrange(1, 12)):
            start = chance.randrange(0, 58)
            end = min(60, start + chance.randrange(1, 30))
            category = chance.choice(["CREDIT_CARD", "EMAIL", "TR_PHONE"])
            score = chance.choice([0.5, 0.75, 0.9])
            hits.append(Finding(category, start, end, score, "t", text[start:end]))
        found = resolve_keeping_rest(hits, any_card_rest=True)
        assert all(a.end <= b.start for a, b in zip(found, found[1:], strict=False))
        assert all(f.value == text[f.start : f.end] for f in found)
        covered = {n for f in found for n in range(f.start, f.end)}
        assert not [
            n for h in hits for n in range(h.start, h.end) if text[n].isalnum() and n not in covered
        ]


@pytest.mark.parametrize("action", ["log", "redact"])
def test_316_r3_the_rest_of_a_logged_pattern_opens_no_name(action):
    """The pattern lost to the phone; what it left was a logged finding that cut the name away."""
    text = "Tel Ayşe Kaya 0532 123 45 67"
    pii = PiiPolicySpec(
        engine="ner",
        categories={
            "PERSON": {"enabled": True},
            "TR_PHONE": {"enabled": True},
            "TR_PLATE": {"enabled": True, "action": action},
        },
        custom_patterns=[
            {"name": "n", "category": "TR_PLATE", "pattern": r"Ayşe Kaya \d+", "score": 0.8}
        ],
    )
    names = [Finding("PERSON", 4, 13, 0.9, "ner", "Ayşe Kaya")]
    found = _pii_findings(text, Rule(type="pii", stages=["input.pre"]), pii, names)
    masked = {n for f, act, _ in found if act == "redact" for n in range(f.start, f.end)}
    assert all(n in masked for n in range(4, 13) if text[n] != " ")
