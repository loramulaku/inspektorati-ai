"""Unit tests (STEP 35): the fine decision without a database — the amount in Albanian words, the
articles as the officials write them (126.3 / 165.1.15 / 166.1.4), the fine of a catalog row (its
ranges, the "duhet verifikuar" flag, an amount outside the range refused), the required fields of each
scenario, the AI guard (invented numbers, dates, names, plates dropped), the template fallback and the
masking of personal numbers / VIN."""

from types import SimpleNamespace

import pytest

from app.ai import vendimi as ai
from app.ai.catalog import load_catalog
from app.core.errors import ApiError
from app.services import vendim_gjobe as service
from app.services import vendim_gjobe_tekst as tekst


# --- the amount in words ---------------------------------------------------------------------------------

@pytest.mark.parametrize("amount, words", [
    (100, "njëqind"), (150, "njëqind e pesëdhjetë"), (200, "dyqind"), (250, "dyqind e pesëdhjetë"),
    (500, "pesëqind"), (1000, "një mijë"), (1250, "një mijë e dyqind e pesëdhjetë"),
    (50, "pesëdhjetë"), (75, "shtatëdhjetë e pesë"), (15, "pesëmbëdhjetë"), (21, "njëzet e një"),
    (750, "shtatëqind e pesëdhjetë"), (2000, "dy mijë"), (12500, "dymbëdhjetë mijë e pesëqind"),
])
def test_the_amount_in_albanian_words(amount, words):
    assert tekst.number_words(amount) == words


def test_words_outside_the_supported_range():
    assert tekst.number_words(0) == "zero"
    with pytest.raises(ValueError):
        tekst.number_words(-1)


# --- the articles -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("number, text", [
    ("165.1.15", "nenit 165 paragrafi 1 lidhur me nënparagrafin 15 (165.1.15)"),
    ("166.1.4", "nenit 166 paragrafi 1 lidhur me nënparagrafin 4 (166.1.4)"),
    ("163.2", "nenit 163 paragrafi 2 (163.2)"),
    ("168", "nenit 168"),
    ("", ""),
])
def test_the_penal_article_as_the_officials_write_it(number, text):
    assert tekst.penal_text(number) == text


def test_the_violated_and_the_penal_article_together():
    assert tekst.violated_text("Neni 126.3") == "nenit 126.3"
    assert tekst.violated_text("Neni 126.3, pika 1") == "nenit 126.3, pika 1"
    assert tekst.basis_text("Neni 126.3", "165.1.15") == (
        "nenit 126.3 të Rregullores për Shërbimet Publike Komunale Nr. 155/13, e që është e ndëshkueshme sipas "
        "nenit 165 paragrafi 1 lidhur me nënparagrafin 15 (165.1.15)")
    assert tekst.basis_text("Neni 4.1 dhe 4.2", None).startswith("nenit 4.1 dhe 4.2 të Rregullores")


# --- the fine of a catalog row --------------------------------------------------------------------------

def test_a_range_per_penal_article_from_the_catalog():
    catalog = load_catalog()
    two = tekst.fine_options(catalog[141])  # 100–500 € under 165.1.7; 150–750 € under 164.1.6
    assert [(o["neni"], o["intervalet"]) for o in two["opsionet"]] == [("165.1.7", [[100, 500]]),
                                                                         ("164.1.6", [[150, 750]])]
    assert two["verifiko"] is False
    mandatory = tekst.fine_options(catalog[241])  # 50 € or 100 € under Neni 168 (a side remark is not paired)
    assert [(o["neni"], o["intervalet"]) for o in mandatory["opsionet"]] == [("168", [[50, 50], [100, 100]])]


@pytest.mark.parametrize("row, expected", [
    # one article "për personin juridik", the other "për personin fizik": each keeps its own subject's range
    (26, [("164.1.2", [[150, 750]]), ("165.1.1", [[100, 500]])]),
    (55, [("163.1.6", [[250, 850]]), ("166.1.1", [[150, 500]])]),
    # "Neni 163.1.7: 250–850 €…. Neni 166.1.2: 150–500 €…"
    (76, [("163.1.7", [[250, 850]]), ("166.1.2", [[150, 500]])]),
    # "…; 150–750 € për subjektet juridike të përfshira në Nenin 164.1.4": the other part is 165.1.3's
    (84, [("165.1.3", [[100, 500]]), ("164.1.4", [[150, 750]])]),
    # "250–850 € për subjektet e përfshira në Nenin 163.1" = the row's 163.1.x article, not a new "163.1"
    (110, [("163.1.9", [[250, 850]]), ("165.1.4", [[100, 500]])]),
    # "50 € për …; 100 € për …, sipas Nenit 168. Neni 165.1.18 parasheh 100–500 € …"
    (290, [("168", [[50, 50], [100, 100]]), ("165.1.18", [[100, 500]])]),
    # "…, kur plotësohen kushtet e Nenit 168": both amounts are 168's
    (244, [("168", [[50, 50], [100, 100]])]),
    # "Neni 168 nuk përmend … 50/100 €": a remark, not a fine — 168 is to be verified
    (324, [("163.2", [[100, 100]]), ("168", [])]),
    # "Për nenin 163.1.6: 250–850 €": 165.1.8 has no amount of its own
    (22, [("163.1.6", [[250, 850]]), ("165.1.8", [])]),
])
def test_each_penal_article_keeps_only_the_range_the_catalog_gives_it(row, expected):
    options = tekst.fine_options(load_catalog()[row])["opsionet"]
    assert [(o["neni"], o["intervalet"]) for o in options] == expected
    assert all(o["verifiko"] for o in options if not o["intervalet"])


def test_a_natural_person_cannot_be_fined_the_legal_persons_amount():
    options = {o["neni"]: o["intervalet"] for o in tekst.fine_options(load_catalog()[26])["opsionet"]}
    assert tekst.amount_allowed(500, options["165.1.1"]) and not tekst.amount_allowed(750, options["165.1.1"])
    assert tekst.amount_allowed(750, options["164.1.2"]) and not tekst.amount_allowed(100, options["164.1.2"])


def test_the_duhet_verifikuar_flag():
    catalog = load_catalog()
    flagged = tekst.fine_options(catalog[101])  # the catalog says "duhet verifikuar"
    assert flagged["verifiko"] is True and flagged["opsionet"][0]["verifiko"] is True
    nothing = tekst.fine_options(catalog[1])  # no penal provision, no amount
    assert nothing == {"opsionet": [], "verifiko": True}
    partial = tekst.fine_options(catalog[281])  # 165.1.17 has no amount of its own
    assert [o["verifiko"] for o in partial["opsionet"]] == [False, True]


@pytest.mark.parametrize("amount, ranges, allowed", [
    (100, [[100, 500]], True), (500, [[100, 500]], True), (99, [[100, 500]], False), (501, [[100, 500]], False),
    (50, [[50, 50], [100, 100]], True), (75, [[50, 50], [100, 100]], False), (300, [], True), (0, [], False),
    (None, [[100, 500]], False),
])
def test_the_amount_must_be_within_the_range(amount, ranges, allowed):
    assert tekst.amount_allowed(amount, ranges) is allowed


def test_an_amount_outside_the_range_is_blocked_with_a_message():
    with pytest.raises(ApiError) as refused:
        service._check_amount(600, [[100, 500]])
    assert refused.value.code == "amount_out_of_range" and "100–500 €" in refused.value.detail
    with pytest.raises(ApiError) as invalid:
        service._check_amount(0, [[100, 500]])
    assert invalid.value.code == "amount_invalid"
    service._check_amount(250, [[100, 500]])  # inside: no error


# --- the required fields per scenario ---------------------------------------------------------------------

def _data(scenario, **extra):
    return {"skenari": scenario, "pala": {}, "automjeti": {}, "nr_katalogut": 241, "neni_ndeshkues": "168",
            "shuma": 50, "data_vendimit": "2026-12-22", "arsyetimi": ["Tekst."], **extra}


def test_required_fields_of_each_scenario():
    assert tekst.missing_fields(_data("A")) == [f"pala.{f}" for f in ("emri", "mbiemri", "nr_personal", "vendbanimi",
                                                                        "rruga")]
    assert tekst.missing_fields(_data("B")) == (
        [f"pala.{f}" for f in ("biznesi", "forma", "nrb", "adresa_selise")]
        + [f"automjeti.{f}" for f in ("lloji", "marka", "ngjyra", "vin", "targat")])
    assert tekst.missing_fields(_data("C")) == (
        [f"pala.{f}" for f in ("emri", "mbiemri", "vendbanimi")]
        + [f"automjeti.{f}" for f in ("lloji", "marka", "ngjyra", "targat", "vin")])
    assert tekst.missing_fields(_data("D")) == (
        [f"pala.{f}" for f in ("forma", "biznesi", "nrb", "rruga", "seli", "pergjegjesi", "nr_personal", "urdhresa")]
        + ["d_veprimi", "d_pershkrimi", "pv_meparshem_nr", "pv_meparshem_data"])


def test_the_common_fields_and_a_complete_scenario_a():
    party = {"emri": "Besnik", "mbiemri": "Hoxha", "nr_personal": "1234567890", "vendbanimi": "Vushtrri",
             "rruga": "Dëshmorët"}
    assert tekst.missing_fields(_data("A", pala=party)) == []
    gaps = tekst.missing_fields(_data("A", pala=party, shuma=None, neni_ndeshkues="", arsyetimi=["  "]))
    assert gaps == ["neni_ndeshkues", "shuma", "arsyetimi"]
    assert tekst.missing_fields({"skenari": "X"}) == ["skenari"]
    # C: the registration date and the personal number are optional
    vehicle = {"lloji": "Veturë", "marka": "VW Golf", "ngjyra": "e zezë", "targat": "01-123-AB", "vin": "WVWZZZ1JZXW000001"}
    assert tekst.missing_fields(_data("C", pala={"emri": "A", "mbiemri": "B", "vendbanimi": "V"}, automjeti=vehicle)) == []


# --- the AI guard and the template fallback ------------------------------------------------------------------

FACTS = {"skenari": "A", "data_procesverbalit": "10.12.2026", "numri_procesverbalit": "PV-2026-0007",
         "gjetjet": "Hedhje e mbeturinave në hapësirë publike.", "masa": "Gjobë", "foto": False,
         "baza_ligjore": tekst.basis_text("Neni 126.3", "165.1.15"), "paragrafet_rendi": ["a", "b"]}
TEMPLATE = ["Paragrafi i shabllonit 1.", "Paragrafi i shabllonit 2."]
GOOD = ("Inspektorati Komunal për shërbime publike, duke vepruar sipas detyrës zyrtare, me datë 10.12.2026 ka hasur "
        "në parregullsi. Një veprim i tillë është në kundërshtim me dispozitat e nenit 126.3 të Rregullores.")


@pytest.mark.parametrize("sentence", [
    "U shqiptua gjobë prej 300 €.",  # a number not in the facts
    "Konstatimi u bë me datë 11.12.2026.",  # a date not in the facts
    "Personi Arben Krasniqi ka hedhur mbeturina.",  # a name not in the facts
    "Krasniqi ka hedhur mbeturina.",  # a name at the start of the sentence
    "Automjeti me targa AB-123-CD ishte parkuar.",  # a plate not in the facts
])
def test_the_guard_drops_invented_facts(sentence):
    assert ai.sentence_ok(sentence, FACTS, " ".join(TEMPLATE)) is False


def test_the_guard_keeps_sentences_made_of_the_facts():
    for sentence in ai.sentences(GOOD):
        assert ai.sentence_ok(sentence, FACTS, " ".join(TEMPLATE)), sentence
    assert ai.sentence_ok("Konstatimi i gjendjes është bërë me procesverbalin e dt. 10.12.2026.", FACTS)


def test_a_paragraph_with_an_invented_sentence_becomes_the_template_paragraph(monkeypatch):
    calls = []

    def fake(request):
        calls.append(request)
        return {"paragrafet": [GOOD, "Me qëllim të evitimit, u shqiptua gjobë prej 300 €."]}

    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "generate", fake)
    paragraphs, source = ai.write(FACTS, "A", TEMPLATE)
    assert paragraphs == [GOOD, TEMPLATE[1]] and source == "ai"
    assert len(calls) == 1  # ONE call
    assert "paragrafet_rendi" not in calls[0].split("Faktet (JSON):")[1]


def test_without_ai_quota_or_a_wrong_answer_the_template_is_used(monkeypatch):
    called = []
    monkeypatch.setattr(ai, "generate", lambda *a: called.append(a) or {})
    monkeypatch.setattr(ai, "enabled", lambda: False)
    assert ai.write(FACTS, "A", TEMPLATE) == (TEMPLATE, "shabllon") and not called

    def quota(request):
        raise RuntimeError("429 quota exceeded")

    monkeypatch.setattr(ai, "enabled", lambda: True)
    monkeypatch.setattr(ai, "generate", quota)
    assert ai.write(FACTS, "A", TEMPLATE) == (TEMPLATE, "shabllon")
    monkeypatch.setattr(ai, "generate", lambda request: {"paragrafet": [GOOD]})  # one paragraph instead of two
    assert ai.write(FACTS, "A", TEMPLATE) == (TEMPLATE, "shabllon")
    monkeypatch.setattr(ai, "generate", lambda request: {"paragrafet": ["Data 01.01.2020.", "Shuma 999 €."]})
    assert ai.write(FACTS, "A", TEMPLATE) == (TEMPLATE, "shabllon")  # every paragraph replaced


def _decision(scenario, **extra):
    fields = dict(skenari=scenario, fillimi=service.START_BY_SCENARIO[scenario], pala={}, automjeti={},
                  foto_bashkangjitur=False, mpb_data=None, neni_shkelur="Neni 126.3", neni_ndeshkues="165.1.15",
                  d_veprimi=None, d_pershkrimi=None, pv_meparshem_nr=None, pv_meparshem_data=None)
    fields.update(extra)
    return SimpleNamespace(**fields)


def test_the_template_reasoning_of_each_scenario():
    base = {**FACTS}
    for scenario, count in (("A", 2), ("B", 3), ("C", 4), ("D", 4)):
        f = {**base, "skenari": scenario,
             "fillimi": {"A": "inspektim në terren sipas detyrës zyrtare", "B": "inspektim në terren sipas detyrës zyrtare",
                         "C": "informacion me dëshmi fotografike", "D": "mosrespektim i një urdhërese të mëparshme"}[scenario],
             "automjeti": {"lloji": "Veturë", "marka": "Golf", "ngjyra": "e zezë"},
             "urdhresa_meparshme": {"procesverbali": "PV-2026-0002", "data": "01.12.2026", "urdhresa": "largimin e mallrave nga trotuari",
                                    "zbatimi": "nuk ka vepruar", "pershkrimi": None}}
        paragraphs = service.template_paragraphs(f)
        assert len(paragraphs) == count, scenario
        assert any("e ndëshkueshme sipas nenit 165 paragrafi 1 lidhur me nënparagrafin 15 (165.1.15)" in p
                   for p in paragraphs)
        assert paragraphs[-1].startswith("Me qëllim të evitimit të kësaj parregullsie")
    a = service.template_paragraphs({**base, "fillimi": "inspektim në terren sipas detyrës zyrtare"})
    assert a[0].startswith("Inspektorati Komunal për shërbime publike, me rastin e ushtrimit të veprimtarisë mbikëqyrëse "
                           "në terren, duke vepruar sipas detyrës zyrtare, me datë 10.12.2026 ka hasur në parregullsi.")
    assert "Konstatimi i gjendjes është bërë me procesverbalin e dt. 10.12.2026." in a[0]
    # D: the order as the form holds it ("Urdhëresa e dhënë (për …)") reads as in the party text
    d = service.template_paragraphs({**base, "skenari": "D", "fillimi": "mosrespektim i një urdhërese të mëparshme",
                                     "urdhresa_meparshme": {"procesverbali": "PV-2026-0002", "data": "01.12.2026",
                                                            "urdhresa": "largimin e mallrave nga trotuari"}})
    assert d[0] == ("Inspektorati Komunal, me procesverbalin inspektues nr. PV-2026-0002 të dt. 01.12.2026, i kishte "
                    "dhënë urdhëresë subjektit të lartcekur për largimin e mallrave nga trotuari.")


def test_the_template_mentions_the_mpb_date_only_when_entered():
    f = {**FACTS, "skenari": "C", "fillimi": "informacion me dëshmi fotografike", "foto": True,
         "automjeti": {"lloji": "Veturë", "marka": "Golf", "ngjyra": "e kuqe"}}
    without = service.template_paragraphs(f)[1]
    with_date = service.template_paragraphs({**f, "verifikimi_mpb": "12.12.2026"})[1]
    assert "Policisë së Kosovës – njësia Vushtrri, është konstatuar" in without
    assert "Policisë së Kosovës – njësia Vushtrri, me datë 12.12.2026, është konstatuar" in with_date
    assert "Dëshmitë fotografike" in service.template_paragraphs(f)[0]


# --- masking and numbers ------------------------------------------------------------------------------------

@pytest.mark.parametrize("value, masked", [
    ("1006543229", "10065****29"), ("WVWZZZ1JZXW000001", "WVWZZ****01"), ("1234567", "*******"), ("", ""),
    (None, ""), ("10065 43229", "10065****29"),
])
def test_masking(value, masked):
    assert tekst.mask(value) == masked


def test_the_number_and_the_template_texts():
    assert tekst.number_text("13", 45) == "13 Nr.45"
    assert tekst.number_text("13", None) == "13 Nr. ___"
    template = tekst.DEFAULT_TEMPLATE
    assert tekst.fill(template["keshilla_juridike"], template).startswith(
        "Kundër këtij vendimi, pala e pakënaqur mund të ushtrojë ankesë brenda 8 ditëve")
    assert "në afat prej 15 ditësh nga dita e shqiptimit" in tekst.fill(template["verejtja"], template)
    assert tekst.unknown_placeholders("brenda {dite_ankese} ditëve {shuma}") == ["shuma"]


def test_the_party_is_prefilled_from_the_procesverbal_only():
    pv = SimpleNamespace(subjekti="Kafe Bar Dardania", udhehequr_nga="Besnik Hoxha", adresa="Rr. Dëshmorët 5")
    assert service.prefill_party(pv, "A")["emri"] == "Besnik" and service.prefill_party(pv, "A")["mbiemri"] == "Hoxha"
    assert service.prefill_party(pv, "A")["rruga"] == "Dëshmorët 5"  # the street: the texts say "në rrugën" / "rr."
    business = service.prefill_party(pv, "D")
    assert (business["biznesi"], business["pergjegjesi"], business["rruga"]) == ("Kafe Bar Dardania", "Besnik Hoxha",
                                                                                 "Dëshmorët 5")
    assert service.prefill_party(pv, "B")["adresa_selise"] == "Rr. Dëshmorët 5"  # the whole address
    assert service.prefill_party(pv, "A")["nr_personal"] == ""  # never guessed


@pytest.mark.parametrize("address, street", [("Rr. Dëshmorët 5", "Dëshmorët 5"), ("rruga Adem Jashari", "Adem Jashari"),
                                             ("Rr Mbretëresha Teutë", "Mbretëresha Teutë"), ("Lagjja e re", "Lagjja e re"),
                                             ("Rrugica e Re", "Rrugica e Re")])
def test_the_prefilled_street_has_no_prefix_of_its_own(address, street):
    """Bug fixed in STEP 35: "rr. Rr. Dëshmorët 5" (D) and 'në rrugën "Rr. Dëshmorët 5"' (A)."""
    pv = SimpleNamespace(subjekti="Kafe Bar Dardania", udhehequr_nga="Besnik Hoxha", adresa=address)
    assert service.prefill_party(pv, "A")["rruga"] == street
    assert service.prefill_party(pv, "D")["rruga"] == street
