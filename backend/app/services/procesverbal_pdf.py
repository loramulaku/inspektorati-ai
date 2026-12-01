"""The procesverbal as a PDF, laid out like the official two-page template of the
Vushtrri Directorate of Inspection: page 1 = who / where / how the inspection was
carried out, page 2 = findings, decisions, end time and the signature lines
(signed physically on paper).

build_pdf(data) takes plain values (see procesverbal.pdf_data) and returns bytes.
"""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# Arial covers ë ç (and č ć đ š ž in names); Helvetica is the fallback when it is missing.
FONT_DIR = Path("C:/Windows/Fonts")
EMPTY = "—"
VOLUNTARY = " (vullnetar)"


def _fonts():
    regular, bold = FONT_DIR / "arial.ttf", FONT_DIR / "arialbd.ttf"
    if regular.is_file() and bold.is_file():
        if "PV" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("PV", str(regular)))
            pdfmetrics.registerFont(TTFont("PV-Bold", str(bold)))
        return "PV", "PV-Bold"
    return "Helvetica", "Helvetica-Bold"


def _date(value):
    return value.strftime("%d.%m.%Y") if value else EMPTY


def _time(value):
    return value.strftime("%H:%M") if value else EMPTY


def _yes_no(value):
    return "Po" if value else "Jo"


def _text(value):
    """User text, safe for reportlab's markup; line breaks kept."""
    if value is None or value == "":
        return EMPTY
    return escape(str(value)).replace("\n", "<br/>")


def build_pdf(data):
    regular, bold = _fonts()
    base = ParagraphStyle("pv", fontName=regular, fontSize=9.5, leading=12.5)
    label = ParagraphStyle("label", parent=base, fontName=bold)
    centered = ParagraphStyle("center", parent=base, alignment=TA_CENTER, fontSize=11, leading=14)
    header = ParagraphStyle("header", parent=centered, fontName=bold)
    title = ParagraphStyle("title", parent=header, fontSize=15, leading=20, spaceBefore=6)
    section = ParagraphStyle("section", parent=label, fontSize=10.5, spaceBefore=8, spaceAfter=3)

    def rows(pairs):
        table = Table([[Paragraph(escape(k), label), Paragraph(v, base)] for k, v in pairs],
                      colWidths=[58 * mm, 112 * mm])
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f2f2")),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return table

    inspectors = data["inspektoret"]

    def who(inspector):  # a voluntary member is marked as such
        return _text(inspector["emri_plote"]) + (VOLUNTARY if inspector.get("vullnetar") else "")

    names = "<br/>".join(who(i) for i in inspectors) or EMPTY
    cards = "<br/>".join(f'{who(i)}: {_text(i["nr_karteles"])}' for i in inspectors) or EMPTY
    contact = inspectors[0] if inspectors else {}
    contact_text = (f'E-mail: {_text(contact.get("email"))}<br/>Tel: {_text(contact.get("telefoni"))}'
                    if contact else EMPTY)
    approval = "Me miratim" if data["me_miratim"] else f'Pa miratim — arsyeja: {_text(data["arsyeja_pa_miratim"])}'
    refusal = _yes_no(data["pranimi_refuzuar"])
    if data["pranimi_refuzuar"] and data.get("pranimi_refuzuar_pershkrimi"):
        refusal += f' — {_text(data["pranimi_refuzuar_pershkrimi"])}'
    if data["devijimi_arsyeja"]:
        deviation = _text(data["devijimi_arsyeja"])
    elif data["devijimi_tjeter"]:
        deviation = f'Tjetër: {_text(data["devijimi_tjeter"])}'
    else:
        deviation = EMPTY
    samples = "<br/>".join(_text(m) for m in data["mostrat"]) or EMPTY
    decision = [f'Masa: {_text(data["masa"])}']
    if data["masa"] and data["masa_data"]:
        decision.append(f'{_text(data["masa_emri_dates"] or "Data")}: {_date(data["masa_data"])}')
    if data["vendimi_detaje"]:
        decision.append(_text(data["vendimi_detaje"]))
    # the legal article(s) confirmed on the request
    for article in data["nenet"]:
        violation = f' — {_text(article["shkelja"])}' if article.get("shkelja") else ""
        decision.append(f'Neni: {_text(article["neni"])}{violation}')

    story = [
        Paragraph("REPUBLIKA E KOSOVËS", header),
        Paragraph("KOMUNA VUSHTRRI", header),
        Paragraph("DREJTORIA PËR INSPEKTIME", header),
        Spacer(1, 4 * mm),
        Paragraph("PROCESVERBAL", title),
        Paragraph("për inspektimin e kryer", centered),
        Spacer(1, 3 * mm),
        Paragraph(f'Nr. serik: <b>{_text(data["numri_serik"])}</b> &nbsp;&nbsp;&nbsp; '
                  f'Nr. i referencës: {_text(data["numri_references"])}', base),
        Spacer(1, 3 * mm),
        rows([
            ("Data e fillimit të inspektimit", f'{_date(data["data_fillimit"])}, ora {_time(data["ora_fillimit"])}'),
            ("Subjekti (emërtimi)", _text(data["subjekti"])),
            ("I udhëhequr nga", _text(data["udhehequr_nga"])),
            ("Adresa", _text(data["adresa"])),
            ("Inspektimi realizuar nga", names),
            ("Nr. i dokumentit të identifikimit", cards),
            ("Informatat kontaktuese", contact_text),
            ("Baza ligjore e inspektimit", "<br/>".join(_text(b) for b in data["bazat"]) or EMPTY),
            ("Lloji i inspektimit", _text(data["lloji_inspektimit"])),
            ("Inspektimi", approval),
            ("Pranimi i inspektimit u refuzua", refusal),
            ("Ka munguar përfaqësuesi i subjektit", _yes_no(data["munguar_perfaqesuesi"])),
            ("Miratimi u vendos fizikisht", _yes_no(data["miratimi_fizikisht"])),
            ("Arsyeja për devijim nga lista e kontrollit", deviation),
            ("Është inspektuar", _text(data["objekti_inspektuar"])),
            ("Me rastin e inspektimit janë marrë", samples),
        ]),
        PageBreak(),
        Paragraph("Gjetjet e inspektimit", section),
        rows([("Gjetjet", _text(data["gjetjet"]))]),
        Paragraph("Deklarimi i subjektit", section),
        rows([
            ("Pretendimet e subjektit", _text(data["pretendimet_subjektit"])),
            ("Subjekti ka vërejtje", _text(data["verejtjet_subjektit"])),
        ]),
        Paragraph("Vendimet e marra", section),
        rows([("Vendimet", "<br/>".join(decision))]),
        Spacer(1, 3 * mm),
        rows([("Inspektimi përfundoi më datë",
               f'{_date(data["data_perfundimit"])}, në orën {_time(data["ora_perfundimit"])}')]),
        Spacer(1, 12 * mm),
    ]

    signatures = [[Paragraph("Inspektori/ët:", label), Paragraph("Përfaqësuesi i subjektit:", label)]]
    for index in range(max(len(inspectors), 1)):
        name = _text(inspectors[index]["emri_plote"]) if index < len(inspectors) else ""
        other = "______________________________" if index == 0 else ""
        signatures.append([Paragraph(f"______________________________<br/>{name}", base), Paragraph(other, base)])
    table = Table(signatures, colWidths=[85 * mm, 85 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 1), (-1, -1), 14)]))
    story.append(table)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 8)
        canvas.drawString(20 * mm, 12 * mm, f'Procesverbal {data["numri_serik"]}')
        canvas.drawRightString(190 * mm, 12 * mm, f"Faqja {doc.page}")
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=16 * mm, bottomMargin=20 * mm,
                            title=f'Procesverbal {data["numri_serik"]}', author="Drejtoria për Inspektime — Vushtrri")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
