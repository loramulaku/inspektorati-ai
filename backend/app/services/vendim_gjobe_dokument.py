"""The fine decision as a document (STEP 37: "Shkarko PDF"): the same blocks, in the same order and with
the same words, as the editor's page and its printed copy (frontend/src/pages/vendim/tekst.js
buildDocument). It is built from the server's own record of the decision (routes.vendim_gjobe.decision_out),
never from text a browser sends, so the PDF of a decision is what the decision says.

A block: {id, kind, ...}; text blocks carry runs [{t, b, i, u, missing, field}]. A value still empty is
the line "________" (missing=True), as on the page.

test_vendim_gjobe_pdf compares the PDF with these blocks; test_step37_vendim_ui compares the page with
the PDF, so the two builders cannot drift apart unnoticed.
"""

import re

MISSING = "________"
REGULATION = "Rregulloren për Shërbimet Publike Komunale Nr. 155/13, datë 27.06.2013"
TEXTS = {
    "republic": "Republika e Kosovës",
    "municipality": "Komuna Vushtrri",
    "directorate": "Drejtoria për Inspektime",
    "inspectorate": "Inspektorati Komunal",
    "title": "V E N D I M",
    "subtitle": "Për ndëshkim me gjobë",
    "suspicion": f"sepse ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje bazuar në {REGULATION}.",
    "inForce": "Vendimi hyn në fuqi ditën e nënshkrimit.",
    "reasoning": "A r s y e t i m",
    "closing": "Andaj, nga e gjithë kjo që u cek më lartë, u vendos si në dispozitivin e këtij vendimi.",
    "paymentCopy": ("Me rastin e pagesës së gjobës, një kopje e fletëpagesës i dorëzohet Inspektoratit Komunal në "
                    "Komunën e Vushtrrisë."),
    "photos": "Bashkëngjitur me vendim mund të gjeni foto-dëshmitë e vendit të ngjarjes.",
    "advice": "Këshillë Juridike:",
    "note": "Vërejtje:",
    "signature": "Inspektorati Komunal:",
    "signLine": "______________",
}
D_ACTIONS = {"nuk_ka_vepruar": "nuk ka vepruar", "pjeserisht": "ka vepruar vetëm pjesërisht"}
STREET_PREFIX = re.compile(r"^\s*(rr\.?|rruga)\s+", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


def filled(value):
    return value is not None and str(value).strip() != ""


def doc_date(value, sep="."):
    """"2026-12-22" (or a date) → "22.12.2026"; sep "/" → "22/12/2026" (the header line)."""
    if not value:
        return ""
    text = value.isoformat() if hasattr(value, "isoformat") else str(value)
    parts = text[:10].split("-")
    return sep.join(reversed(parts)) if len(parts) == 3 else text


def fill_template(text, template):
    template = template or {}
    return PLACEHOLDER.sub(lambda m: str(template[m.group(1)]) if m.group(1) in template else m.group(0), str(text or ""))


def street_name(value):
    return STREET_PREFIX.sub("", value) if isinstance(value, str) else value


def _run(text, **style):
    return {"t": text, **style}


def _value(text, field):
    return _run(str(text).strip(), field=field) if filled(text) else _run(MISSING, missing=True, field=field)


def runs(*pieces):
    """Joins text pieces and values: strings stay as they are, (text, field) becomes a value."""
    result = []
    for piece in pieces:
        if piece is None or piece is False:
            continue
        if isinstance(piece, tuple):
            result.append(_value(piece[0], piece[1]))
        elif isinstance(piece, str):
            result.append(_run(piece))
        else:
            result.append(piece)
    return result


def _amount(value):
    """The amount as the page shows it: 150 (no ".0")."""
    number = float(value)
    return str(int(number)) if number == int(number) else str(number)


def party_runs(v):
    """The fined party (point 1 of the dispositive) of each scenario."""
    p = v.get("pala") or {}
    a = v.get("automjeti") or {}

    def f(key):
        return (street_name(p.get(key)) if key == "rruga" else p.get(key), f"pala.{key}")

    def car(key):
        return (a.get(key), f"automjeti.{key}")

    scenario = v.get("skenari")
    if scenario == "A":
        return runs("Kundër ", f("emri"), " ", f("mbiemri"), ", me nr. të letërnjoftimit ", f("nr_personal"),
                    " të Republikës së Kosovës, me banim në ", f("vendbanimi"), ', komuna Vushtrri, në rrugën "',
                    f("rruga"), '", ', TEXTS["suspicion"])
    if scenario == "B":
        return runs('Kundër pronarit "', f("biznesi"), '" ', f("forma"), " me nr. biznesi ", f("nrb"),
                    ", adresa e selisë ", f("adresa_selise"), ", pronar i automjetit ", car("lloji"), " ", car("marka"),
                    " me ngjyrë ", car("ngjyra"), ", NIA ", car("vin"), " dhe me targa të regjistrimit ", car("targat"),
                    ", ", TEXTS["suspicion"])
    if scenario == "C":
        until = filled(a.get("regjistrim_deri"))
        personal = filled(p.get("nr_personal"))
        return runs("Kundër ", f("emri"), " ", f("mbiemri"), ", me banim në ", f("vendbanimi"), ", pronar i automjetit ",
                    car("lloji"), " ", car("marka"), ", ngjyrë ", car("ngjyra"), ", me nr. të targave ", car("targat"),
                    ", numri identifikues i automjetit ", car("vin"),
                    until and ", me regjistrim deri më ", until and (doc_date(a.get("regjistrim_deri")), "automjeti.regjistrim_deri"),
                    personal and ", me nr. personal ", personal and f("nr_personal"),
                    ", ", TEXTS["suspicion"])
    return runs("Kundër subjektit afarist ", f("forma"), ' "', f("biznesi"), '" (me NRB/Nr. fiskal ', f("nrb"), "), rr. ",
                f("rruga"), ", me seli në ", f("seli"), ", pronar/përgjegjës ", f("pergjegjesi"),
                " (me nr. letërnjoftimi të Republikës së Kosovës ", f("nr_personal"),
                "), pasi ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje duke mos e zbatuar urdhëresën e "
                "Inspektoratit Komunal të lëshuar përmes procesverbalit inspektues, për ", f("urdhresa"),
                ", në kundërshtim me Rregulloren për Shërbimet Publike Komunale Nr. 155/13.")


def own_texts(template):
    """The fixed paragraphs as the template words them: what a decision's own text (v["tekste"]) replaces
    (STEP 39; tekst.js defaultTexts). keshilla / verejtje: the text after the bold label."""
    tpl = template or {}
    return {
        "baza": fill_template(tpl.get("baza_ligjore"), tpl),
        "pika-fuqia": TEXTS["inForce"],
        "andaj": TEXTS["closing"],
        "fletepagesa": TEXTS["paymentCopy"],
        "foto": TEXTS["photos"],
        "keshilla": fill_template(tpl.get("keshilla_juridike"), tpl),
        "verejtje": fill_template(tpl.get("verejtja"), tpl),
    }


def build_document(v, template):
    """The blocks of the decision (see the module docstring), from decision_out's dict."""
    from app.services.vendim_gjobe_tekst import number_words

    tpl = template or {}
    own = {k: t for k, t in (v.get("tekste") or {}).items() if filled(t)}
    standard = own_texts(tpl)

    def text_of(key, **style):
        """A fixed paragraph: the decision's own wording (clickable: it opens its field) or the template's."""
        if key in own:
            return _run(own[key].strip(), field=f"tekste.{key}", **style)
        return _run(standard[key], **style) if style else standard[key]

    is_d = v.get("skenari") == "D"
    amount = _amount(v["shuma"]) if filled(v.get("shuma")) else ""
    words = number_words(float(v["shuma"])) if amount else ""
    blocks = [
        {"id": "emblemat", "kind": "emblems"},
        {"id": "koka", "kind": "header", "left": TEXTS["republic"], "right": TEXTS["municipality"]},
        {"id": "drejtoria", "kind": "center", "text": TEXTS["directorate"], "size": 11},
        {"id": "inspektorati", "kind": "center", "text": TEXTS["inspectorate"], "size": 9},
        {"id": "numri", "kind": "number", "number": v.get("numri_shfaqur") or f"{tpl.get('prefiksi', '')} Nr. ___",
         "date": doc_date(v.get("data_vendimit"), "/")},
        {"id": "baza", "kind": "para", "runs": runs(text_of("baza"))},
        {"id": "titulli", "kind": "title", "text": TEXTS["title"]},
        {"id": "nentitulli", "kind": "subtitle", "text": TEXTS["subtitle"]},
    ]
    n = 1
    blocks.append({"id": "pika-pala", "kind": "point", "number": n, "runs": party_runs(v)})
    n += 1
    if is_d:
        blocks.append({"id": "pika-mosrespektimi", "kind": "point", "number": n, "runs": runs(
            "Gjatë kontrollit inspektues është konstatuar se subjekti ", (D_ACTIONS.get(v.get("d_veprimi")), "d_veprimi"),
            " në zbatimin e urdhëresës së dhënë me procesverbal, ", (v.get("d_pershkrimi"), "d_pershkrimi"),
            ", gjë që paraqet mosrespektim të urdhrit zyrtar të organit kompetent.")})
        n += 1
    invoice = v.get("nr_fatures")
    blocks.append({"id": "pika-gjoba", "kind": "point", "number": n, "runs": runs(
        _run("Shqiptohet gjoba", b=True), " në shumë prej ", (amount, "shuma"), " € (", (words, "shuma"),
        " euro), të cilën gjobë është i obliguar ta paguajë në afat prej ", (tpl.get("dite_pagese"), "dite_pagese"),
        " ditësh në llogarinë rrjedhëse të komunës ", (tpl.get("llogaria"), "llogaria"), ", konform Rregullores së lartcekur."),
        "after": runs(_run(f"Të bashkangjitur keni Faturën Nr {str(invoice).strip()}", i=True, field="nr_fatures"))
        if filled(invoice) else None})
    n += 1
    if is_d:
        blocks.append({"id": "bashkengjitur-pv", "kind": "para", "runs": runs(
            "Bashkëngjitur këtij vendimi e keni: procesverbalin inspektues nr. ", (v.get("pv_meparshem_nr"), "pv_meparshem_nr"),
            " i dt. ", (doc_date(v.get("pv_meparshem_data")), "pv_meparshem_data"),
            " dhe foto." if v.get("foto_bashkangjitur") else ".")})
    blocks.append({"id": "pika-fuqia", "kind": "point", "number": n, "runs": runs(text_of("pika-fuqia"))})
    blocks.append({"id": "arsyetim", "kind": "title", "text": TEXTS["reasoning"]})
    paragraphs = [p for p in (v.get("arsyetimi") or []) if filled(p)]
    if not paragraphs:
        blocks.append({"id": "arsyetimi-0", "kind": "para", "runs": [_value("", "arsyetimi")]})
    for index, text in enumerate(paragraphs):
        blocks.append({"id": f"arsyetimi-{index}", "kind": "para", "runs": runs(_run(text, field=f"arsyetimi.{index}"))})
    blocks.append({"id": "andaj", "kind": "para", "runs": runs(text_of("andaj"))})
    blocks.append({"id": "fletepagesa", "kind": "para", "runs": runs(text_of("fletepagesa", i=True, u=True))})
    if v.get("foto_bashkangjitur"):
        blocks.append({"id": "foto", "kind": "para", "runs": runs(text_of("foto"))})
    blocks.append({"id": "keshilla", "kind": "para", "runs": runs(_run(TEXTS["advice"], b=True), " ", text_of("keshilla"))})
    card = v.get("nr_karteles_nenshkrimi")
    blocks.append({"id": "nenshkrimi", "kind": "signature", "left": list(tpl.get("shperndarja") or []),
                   "right": [TEXTS["signature"], f"{card if filled(card) else ''}  {TEXTS['signLine']}".strip()]})
    blocks.append({"id": "verejtje", "kind": "para", "runs": runs(_run(TEXTS["note"], b=True, u=True), " ", text_of("verejtje"))})
    return blocks


def block_text(block):
    """The plain text of a block (as tekst.js blockText)."""
    if block.get("runs"):
        text = "".join(r["t"] for r in block["runs"])
        return text + ("\n" + "".join(r["t"] for r in block["after"]) if block.get("after") else "")
    if block["kind"] == "header":
        return f"{block['left']} {block['right']}"
    if block["kind"] == "number":
        return f"{block['number']}\n{block['date']}"
    if block["kind"] == "signature":
        return "\n".join([*block["left"], *block["right"]])
    return block.get("text") or ""
