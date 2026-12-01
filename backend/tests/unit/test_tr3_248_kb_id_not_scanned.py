"""triage-3 FOLLOWUP-248 (`test_08t_30b` flaky): the raw ingest's customer-data stop scanned every
metadata string, the knowledge base's own id (a random UUID) included. A UUID whose hex groups
run to 13+ digits that pass Luhn is a CREDIT_CARD: the ingest stopped with
`customer_data_suspected` (gate 15-1 test-int: `CREDIT_CARD 1` on a body with no digits) and
`mask_metadata` rewrote the id. `kb_id` is a system id, not content: it is not scanned or masked.
"""

import asyncio

from ffcore.guardrails.recognizers.regex import luhn_valid
from ffcore.knowledge import ingest_mask, raw_ingest

# `4111-111111111111` is 4111 1111 1111 1111, a Luhn-valid card number.
CARD_LIKE_UUID = "5d3c2b1a-0f9e-4e8d-4111-111111111111"
assert luhn_valid("4111111111111111")

BODY = "Bu talep raporlama uygulamasına erişim için açıldı ve değerlendirildi.\n"


def _metadata(kb_id):
    return {
        "kb_id": kb_id,
        "filename": "jira/PRSIM/PRSIM-1/PRSIM-1.md",
        "source": "jira:PRSIM",
        "source_item_id": "jira:PRSIM-1",
        "title": "PRSIM-1",
        "attachments": [],
    }


def test_tr3_248_kb_id_is_not_counted_as_customer_data(tmp_path):
    path = tmp_path / "PRSIM-1.md"
    path.write_text(BODY, encoding="utf-8")
    counts = asyncio.run(raw_ingest._text_findings(path, _metadata(CARD_LIKE_UUID)))
    assert not counts.get("CREDIT_CARD"), counts
    raw_ingest._stop_on_customer_data("jira/PRSIM/PRSIM-1/PRSIM-1.md", counts)  # no raise


def test_tr3_248_kb_id_is_not_masked():
    f = ingest_mask.resolve("pii_regex")
    masked, counts = asyncio.run(ingest_mask.mask_metadata(f, _metadata(CARD_LIKE_UUID)))
    assert masked["kb_id"] == CARD_LIKE_UUID and not counts.get("CREDIT_CARD")


def test_tr3_248_a_card_in_the_title_still_stops():
    f = ingest_mask.resolve("pii_regex")
    meta = _metadata(CARD_LIKE_UUID) | {"title": "Kart 4111 1111 1111 1111"}
    masked, counts = asyncio.run(ingest_mask.mask_metadata(f, meta))
    assert counts["CREDIT_CARD"] == 1 and "4111 1111" not in masked["title"]
