"""The work reports as A4 PDFs (STEP 30), viewed and printed inside the app.

The weekly report follows the official template of the Directorate exactly: "DREJTORIA E
INSPEKCIONIT", the title, "Periudha e raportimit Nga … deri më …", the table of 7 columns in this
order — Nr. rendor | Data | Subjekti / vendi | Aktiviteti / lloji i inspektimit | Veprimi i ndërmarrë |
Hapi pasues / afati | Emri i inspektorit — with a shaded header and thin borders, and the footer
"Shënime ____", "Emri i drejtorit <name>" and "Nënshkrimi ____" on one line. The six-month and annual
reports (and the director's consolidated one) use the same header. The labels are ALWAYS Albanian:
the printed report is an official document, whatever the language of the screen.

build_pdf(data) takes plain values (raportet.pdf_data) and returns bytes.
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
from reportlab.lib.fonts import addMapping
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.raportet_periudha import fmt, label

FONT_DIR = Path("C:/Windows/Fonts")
HEADER_SHADE = colors.HexColor("#d9e2f3")  # the template's light blue-grey header
GROUP_SHADE = colors.HexColor("#eef2f9")
BORDER = colors.HexColor("#7f7f7f")
LINE = "_" * 62
SHORT_LINE = "_" * 34
WIDTH = 175.7  # mm inside the frame (A4: 210 − 2 × 15 margins − 2 × 6 pt padding)

DIRECTORATE = "DREJTORIA E INSPEKCIONIT"
TITLES = {"javor": "Raporti javor i punës së inspekcionit",
          "gjashtemujor": "Raporti gjashtëmujor i punës së inspekcionit",
          "vjetor": "Raporti vjetor i punës së inspekcionit"}
COLUMNS = ["Nr. rendor", "Data", "Subjekti / vendi", "Aktiviteti / lloji i inspektimit", "Veprimi i ndërmarrë",
           "Hapi pasues / afati", "Emri i inspektorit"]
# the template's proportions (measured on the original), scaled to the page width
COLUMN_MM = [w * WIDTH / 180 for w in (16.3, 17.2, 25.2, 30.2, 44.3, 28.3, 18.5)]
MONTHS_SHORT = ("Jan", "Shk", "Mar", "Pri", "Maj", "Qer", "Kor", "Gush", "Sht", "Tet", "Nën", "Dhj")
SECTIONS = ("1. Përmbledhje", "2. Pasqyra në shifra", "3. Aktivitetet kryesore", "4. Sfida dhe rekomandime")


def _fonts():
    """Calibri like the template; Arial, then Helvetica when it is missing (ë ç and č ć đ š ž)."""
    for name, regular, bold in (("RP", "calibri.ttf", "calibrib.ttf"), ("RPA", "arial.ttf", "arialbd.ttf")):
        if (FONT_DIR / regular).is_file() and (FONT_DIR / bold).is_file():
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / regular)))
                pdfmetrics.registerFont(TTFont(f"{name}-Bold", str(FONT_DIR / bold)))
                # <b> in a paragraph switches to the bold file
                addMapping(name, 0, 0, name)
                addMapping(name, 1, 0, f"{name}-Bold")
                addMapping(name, 0, 1, name)
                addMapping(name, 1, 1, f"{name}-Bold")
            return name, f"{name}-Bold"
    return "Helvetica", "Helvetica-Bold"


def _text(value, empty=""):
    if value is None or value == "":
        return empty
    return escape(str(value)).replace("\n", "<br/>")


def _styles():
    regular, bold = _fonts()
    base = ParagraphStyle("r", fontName=regular, fontSize=10, leading=12.5)
    return {
        "regular": regular,
        "base": base,
        "cell": ParagraphStyle("cell", parent=base, fontSize=9, leading=11),
        "cell_center": ParagraphStyle("cellc", parent=base, fontSize=9, leading=11, alignment=TA_CENTER),
        "head": ParagraphStyle("head", parent=base, fontName=bold, fontSize=9, leading=11, alignment=TA_CENTER),
        "directorate": ParagraphStyle("dir", parent=base, fontName=bold, fontSize=8.5, leading=11, alignment=TA_CENTER),
        "title": ParagraphStyle("title", parent=base, fontName=bold, fontSize=16, leading=21, alignment=TA_CENTER,
                                spaceBefore=4, spaceAfter=8),
        "section": ParagraphStyle("section", parent=base, fontName=bold, fontSize=11, spaceBefore=10, spaceAfter=4),
        "group": ParagraphStyle("group", parent=base, fontName=bold, spaceBefore=4, spaceAfter=1),
        "small": ParagraphStyle("small", parent=base, fontSize=7.5, leading=9),
        "small_head": ParagraphStyle("smallh", parent=base, fontName=bold, fontSize=7.5, leading=9, alignment=TA_CENTER),
        "small_center": ParagraphStyle("smallc", parent=base, fontSize=7.5, leading=9, alignment=TA_CENTER),
        "small_group": ParagraphStyle("smallg", parent=base, fontName=bold, fontSize=7.5, leading=9),
    }


def _header(data, s, period_end):
    story = [
        Paragraph(DIRECTORATE, s["directorate"]),
        Paragraph(TITLES[data["lloji"]], s["title"]),
        Paragraph(f"<b>Periudha e raportimit</b>&nbsp;&nbsp;&nbsp;&nbsp;"
                  f"{escape(label(data['periudha_nga'], period_end))}", s["base"]),
    ]
    if data["lloji"] != "javor":
        who = ("Të gjithë inspektorët e drejtorisë" if data["konsoliduar"] else _text(data["inspektori"]))
        story.append(Paragraph(f"<b>{'Raporti i konsoliduar' if data['konsoliduar'] else 'Inspektori'}</b>"
                               f"&nbsp;&nbsp;&nbsp;&nbsp;{who}", s["base"]))
    story.append(Spacer(1, 4 * mm))
    return story


def _footer(data, s, dated):
    notes = _text(data.get("shenime"))
    story = [Spacer(1, 9 * mm),
             Paragraph(f"<b>Shënime</b>&nbsp;&nbsp;{notes if notes else LINE}", s["base"]),
             Spacer(1, 9 * mm)]
    signature = Table([[Paragraph(f"<b>Emri i drejtorit</b>&nbsp;&nbsp;&nbsp;{_text(data.get('drejtori'))}", s["base"]),
                        Paragraph(f"<b>Nënshkrimi</b>&nbsp;&nbsp;{SHORT_LINE}", s["base"])]],
                      colWidths=[WIDTH / 2 * mm, WIDTH / 2 * mm])
    signature.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    story.append(signature)
    if dated:
        story += [Spacer(1, 6 * mm), Paragraph(f"<b>Data</b>&nbsp;&nbsp;&nbsp;{fmt(data['data'])}", s["base"])]
    return story


def _weekly_table(data, s):
    body = [[Paragraph(escape(c), s["head"]) for c in COLUMNS]]
    for row in data["rreshtat"]:
        body.append([
            Paragraph(str(row["nr"]), s["cell_center"]),
            Paragraph(fmt(row["data"]), s["cell"]),
            Paragraph(_text(row["subjekti_vendi"]), s["cell"]),
            Paragraph(_text(row["aktiviteti"]), s["cell"]),
            Paragraph(_text(row["veprimi"]), s["cell"]),
            Paragraph(_text(row["hapi_pasues"]), s["cell"]),
            Paragraph(_text(row["emri_inspektorit"]), s["cell"]),
        ])
    table = Table(body, colWidths=[w * mm for w in COLUMN_MM], repeatRows=1)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("BACKGROUND", (0, 0), (-1, 0), HEADER_SHADE),
        ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
        ("VALIGN", (0, 1), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def _numbers_table(rows, headers, s):
    """A numbers table: a label column, one column per month (or inspector) and "Gjithsej"."""
    label_mm = 58 if len(headers) <= 8 else 46
    other = (WIDTH - label_mm) / (len(headers) + 1)
    body = [[Paragraph("", s["small_head"])] + [Paragraph(escape(h), s["small_head"]) for h in headers]
            + [Paragraph("Gjithsej", s["small_head"])]]
    styles = [("GRID", (0, 0), (-1, -1), 0.5, BORDER), ("BACKGROUND", (0, 0), (-1, 0), HEADER_SHADE),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 2),
              ("RIGHTPADDING", (0, 0), (-1, -1), 2)]
    group = None
    for row in rows:
        if row["grupi"] != group:
            group = row["grupi"]
            styles += [("SPAN", (0, len(body)), (-1, len(body))), ("BACKGROUND", (0, len(body)), (-1, len(body)), GROUP_SHADE)]
            body.append([Paragraph(escape(group), s["small_group"])] + [""] * (len(headers) + 1))
        body.append([Paragraph(escape(row["emri"]), s["small"])]
                    + [Paragraph(str(v), s["small_center"]) for v in row["vlerat"]]
                    + [Paragraph(f"<b>{row['gjithsej']}</b>", s["small_center"])])
    table = Table(body, colWidths=[label_mm * mm] + [other * mm] * (len(headers) + 1), repeatRows=1)
    table.setStyle(TableStyle(styles))
    return table


def _period_story(data, s):
    shifrat = data["shifrat"] or {"muajt": [], "rreshtat": []}
    months = [MONTHS_SHORT[m["muaji"] - 1] for m in shifrat["muajt"]]
    story = [Paragraph(SECTIONS[0], s["section"]), Paragraph(_text(data["permbledhja"], "—"), s["base"]),
             Paragraph(SECTIONS[1], s["section"]), _numbers_table(shifrat["rreshtat"], months, s)]
    per = shifrat.get("sipas_inspektorit")
    if per:
        story += [Spacer(1, 4 * mm),
                  Paragraph("Sipas inspektorëve (një inspektim me disa inspektorë numërohet te secili, "
                            "por një herë në «Gjithsej»)", s["group"]),
                  _numbers_table(per["rreshtat"], [i["emri"] for i in per["inspektoret"]], s)]
    story.append(Paragraph(SECTIONS[2], s["section"]))
    for item in data["aktivitetet"] or []:
        story += [Paragraph(escape(item["grupi"]), s["group"]), Paragraph(_text(item["teksti"], "—"), s["base"])]
    if not data["aktivitetet"]:
        story.append(Paragraph("—", s["base"]))
    story += [Paragraph(SECTIONS[3], s["section"]),
              Paragraph(_text(data["sfidat"]) or f"{LINE}<br/><br/>{LINE}", s["base"])]
    return story


def build_pdf(data):
    s = _styles()
    weekly = data["lloji"] == "javor"
    story = _header(data, s, data["periudha_deri_shfaqur"])
    story += [_weekly_table(data, s)] if weekly else _period_story(data, s)
    story += _footer(data, s, dated=not weekly)
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm,
                            bottomMargin=15 * mm, title=TITLES[data["lloji"]], author="Drejtoria e Inspekcionit")
    doc.build(story)
    return buffer.getvalue()
