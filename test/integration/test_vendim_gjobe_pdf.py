"""The fine decision as a PDF (STEP 37: "Shkarko PDF").

The PDF is built from the server's record (never from text a browser sends) with the same blocks as the
page (vendim_gjobe_dokument mirrors tekst.js; test_step37_vendim_ui compares the page with this PDF).
Checked here: every block's words in order, the official layout (Letter, page 2 opening with the
payment-slip note), the stamps of a draft and an annulled decision, and who may download it.
"""

import io
import re

from pypdf import PdfReader

from app.services import vendim_gjobe_dokument as dokument
from test_vendim_gjobe import case, fill_a, generate, issued, procesverbal  # noqa: F401  (case is a fixture)

PAYMENT_NOTE = dokument.TEXTS["paymentCopy"]


def squash(text):
    """The words without the whitespace (a justified line's spacing differs in a PDF's text)."""
    return re.sub(r"\s+", "", text)


def download(client, case, vendim_id, who="first"):  # noqa: F811
    return client.get(f"/vendim-gjobe/{vendim_id}/pdf", headers=case["headers"][who])


def pages(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    return [page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages]


def test_the_issued_decision_prints_every_block_in_order_on_two_letter_pages(client, db, case):  # noqa: F811
    v = issued(client, case, procesverbal(client, db, case))
    response = download(client, case, v["id"])
    assert re.fullmatch(r'attachment; filename="Vendim-gjobe-[A-Za-z0-9-]+\.pdf"', response.headers["content-disposition"])
    reader = PdfReader(io.BytesIO(response.content))
    assert {(round(float(p.mediabox.width)), round(float(p.mediabox.height))) for p in reader.pages} == {(612, 792)}
    text = pages(response)
    assert len(text) == 2
    assert squash(text[1]).startswith(squash(PAYMENT_NOTE))  # the official layout: page 2 opens with (l)
    whole = squash("".join(text))
    blocks = dokument.build_document(client.get(f"/vendim-gjobe/{v['id']}", headers=case["headers"]["first"]).json(),
                                     v["shablloni"])
    position = 0
    for block in blocks:
        if block["kind"] == "emblems":
            continue
        if block["kind"] == "signature":  # two columns: a PDF reads them row by row
            assert all(squash(line) in whole[position:] for line in block["left"] + block["right"]), block
            continue
        words = squash(dokument.block_text(block))
        found = whole.find(words, position)
        assert found >= 0, (block["id"], dokument.block_text(block)[:80])
        position = found + len(words)
    assert v["numri_shfaqur"].replace(" ", "") in whole
    assert squash(f"{v['shuma']} € ({v['shuma_fjale']} euro)") in whole
    assert "DRAFT" not in whole and dokument.MISSING not in whole.replace(dokument.TEXTS["signLine"], "")


def test_a_draft_is_stamped_and_shows_the_empty_fields(client, db, case):  # noqa: F811
    v = generate(client, case, procesverbal(client, db, case)).json()
    response = download(client, case, v["id"])
    assert response.headers["content-disposition"].endswith('-draft.pdf"')
    text = pages(response)
    assert all("DRAFT — jo e lëshuar" in page for page in text)  # on every page: never taken for an issued one
    assert dokument.MISSING in "".join(text)  # the personal number etc. are still empty
    filled = fill_a(client, case, v["id"])
    after = squash("".join(pages(download(client, case, v["id"]))))
    assert squash(filled["pala"]["nr_personal"]) in after  # the PDF follows the saved record


def test_an_annulled_decision_says_so(client, db, case):  # noqa: F811
    v = issued(client, case, procesverbal(client, db, case))
    assert client.post(f"/vendim-gjobe/{v['id']}/anulo", headers=case["headers"]["director"],
                       json={"arsyeja": "Pala e gabuar"}).status_code == 200
    response = download(client, case, v["id"], "director")
    assert response.headers["content-disposition"].endswith('-anuluar.pdf"')
    assert all("I ANULUAR" in page for page in pages(response))


def test_who_may_download_it(client, db, case):  # noqa: F811
    pv_id = procesverbal(client, db, case)
    v = generate(client, case, pv_id).json()
    # STEP 40: a draft is not the director's; once issued it is
    for who, code in (("first", 200), ("second", 200), ("director", 403), ("admin", 200), ("outsider", 403)):
        assert download(client, case, v["id"], who).status_code == code, who
    v = issued(client, case, pv_id)
    for who, code in (("first", 200), ("second", 200), ("director", 200), ("admin", 200), ("outsider", 403)):
        assert download(client, case, v["id"], who).status_code == code, who
    assert client.get(f"/vendim-gjobe/{v['id']}/pdf").status_code == 401
    assert download(client, case, 999999).status_code == 404
