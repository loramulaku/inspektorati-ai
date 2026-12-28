"""The fine decision as a PDF (STEP 37: "Shkarko PDF"), laid out like the page and its printed copy
(frontend/src/pages/vendim/vendim.css): US Letter, 1.27 cm margins, Times New Roman 12 justified, the header
lines in Calibri, a block never split across pages, and page 2 opening with the payment-slip note when the
text still fits on page 1. The blocks come from vendim_gjobe_dokument.build_document (the server's record).

A draft says "DRAFT — jo e lëshuar" at the top of every page and an annulled decision "I ANULUAR", so such a
PDF can never pass for an issued decision.
"""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Table, TableStyle

from app.services.vendim_gjobe_dokument import MISSING

FONT_DIR = Path("C:/Windows/Fonts")
EMBLEMS = Path(__file__).resolve().parents[2] / "data" / "emblema"
MARGIN = 1.27 * cm
MISSING_COLOR = "#fde68a"
_fonts = None


def _register():
    """Times New Roman and Calibri when the system has them (Windows), else the PDF base fonts."""
    global _fonts
    if _fonts is not None:
        return _fonts
    times = {"": "times.ttf", "-Bold": "timesbd.ttf", "-Italic": "timesi.ttf", "-BoldItalic": "timesbi.ttf"}
    calibri = {"": "calibri.ttf", "-Bold": "calibrib.ttf", "-BoldItalic": "calibriz.ttf"}
    try:
        for suffix, file in times.items():
            pdfmetrics.registerFont(TTFont(f"VG-Times{suffix}", str(FONT_DIR / file)))
        for suffix, file in calibri.items():
            pdfmetrics.registerFont(TTFont(f"VG-Calibri{suffix}", str(FONT_DIR / file)))
        pdfmetrics.registerFontFamily("VG-Times", normal="VG-Times", bold="VG-Times-Bold", italic="VG-Times-Italic",
                                      boldItalic="VG-Times-BoldItalic")
        _fonts = {"serif": "VG-Times", "serif_bold": "VG-Times-Bold", "sans_bold": "VG-Calibri-Bold",
                  "sans_bold_italic": "VG-Calibri-BoldItalic"}
    except Exception:  # noqa: BLE001 — no Windows fonts: the built-in Times / Helvetica
        _fonts = {"serif": "Times-Roman", "serif_bold": "Times-Bold", "sans_bold": "Helvetica-Bold",
                  "sans_bold_italic": "Helvetica-BoldOblique"}
    return _fonts


class BreakOnFirstPage(Flowable):
    """Takes the rest of page 1 (so the next block opens page 2); nothing on a later page."""

    def wrap(self, available_width, available_height):
        on_first = self.canv.getPageNumber() == 1
        return available_width, (available_height if on_first else 0)

    def draw(self):
        pass


def _markup(runs):
    parts = []
    for run in runs:
        text = escape(run["t"])
        if run.get("missing") or run["t"] == MISSING and run.get("field"):
            text = f'<span backColor="{MISSING_COLOR}">{text}</span>'
        if run.get("u"):
            text = f"<u>{text}</u>"
        if run.get("i"):
            text = f"<i>{text}</i>"
        if run.get("b"):
            text = f"<b>{text}</b>"
        parts.append(text)
    return "".join(parts)


def _styles(f):
    body = ParagraphStyle("body", fontName=f["serif"], fontSize=12, leading=13.8, alignment=TA_JUSTIFY, spaceAfter=6)
    return {
        "body": body,
        "after": ParagraphStyle("after", parent=body, spaceBefore=-3),
        "center11": ParagraphStyle("c11", fontName=f["sans_bold"], fontSize=11, leading=12.65, alignment=TA_CENTER),
        "center9": ParagraphStyle("c9", fontName=f["sans_bold"], fontSize=9, leading=10.35, alignment=TA_CENTER,
                                  spaceAfter=8),
        "header": ParagraphStyle("hd", fontName=f["sans_bold_italic"], fontSize=11, leading=12.65),
        "header_right": ParagraphStyle("hdr", fontName=f["sans_bold_italic"], fontSize=11, leading=12.65,
                                       alignment=TA_RIGHT),
        "number": ParagraphStyle("nr", fontName=f["serif"], fontSize=12, leading=13.8, alignment=TA_RIGHT),
        "title": ParagraphStyle("t", fontName=f["serif_bold"], fontSize=12, leading=13.8, alignment=TA_CENTER,
                                spaceBefore=6, spaceAfter=6),
        "subtitle": ParagraphStyle("st", fontName=f["serif"], fontSize=12, leading=13.8, alignment=TA_CENTER,
                                   spaceAfter=10),
        "sign": ParagraphStyle("sg", fontName=f["serif"], fontSize=12, leading=13.8),
        "sign_right": ParagraphStyle("sgr", fontName=f["serif"], fontSize=12, leading=13.8, alignment=TA_RIGHT),
    }


def _flowables(block, s, width):
    kind = block["kind"]
    if kind == "emblems":
        left = Image(str(EMBLEMS / "kosova.png"), width=1.6 * cm, height=1.9 * cm, kind="proportional")
        right = Image(str(EMBLEMS / "vushtrri.png"), width=1.6 * cm, height=1.9 * cm, kind="proportional")
        table = Table([[left, right]], colWidths=[width / 2, width / 2])
        table.setStyle(TableStyle([("ALIGN", (0, 0), (0, 0), "LEFT"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        return [table]
    if kind == "header":
        table = Table([[Paragraph(escape(block["left"]), s["header"]), Paragraph(escape(block["right"]), s["header_right"])]],
                      colWidths=[width / 2, width / 2])
        table.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.75, colors.black),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
        return [table]
    if kind == "center":
        return [Paragraph(escape(block["text"]), s["center11" if block.get("size") == 11 else "center9"])]
    if kind == "number":
        date = escape(block["date"]) if block["date"] else f'<span backColor="{MISSING_COLOR}">{MISSING}</span>'
        return [Paragraph(f"{escape(block['number'])}<br/>{date}", ParagraphStyle("n", parent=s["number"], spaceAfter=10))]
    if kind == "title":
        return [Paragraph(escape(block["text"]), s["title"])]
    if kind == "subtitle":
        return [Paragraph(f"<b><i><u>{escape(block['text'])}</u></i></b>", s["subtitle"])]
    if kind == "point":
        items = [Paragraph(f"<b>{block['number']}.</b> {_markup(block['runs'])}", s["body"])]
        if block.get("after"):
            items.append(Paragraph(_markup(block["after"]), s["after"]))
        return items
    if kind == "signature":
        rows = []
        for row in range(max(len(block["left"]), len(block["right"]))):
            left = block["left"][row] if row < len(block["left"]) else ""
            right = block["right"][row] if row < len(block["right"]) else ""
            right_text = escape(right).replace("  ", "&nbsp;&nbsp;")
            rows.append([Paragraph(escape(left), s["sign"]),
                         Paragraph(f"<b>{right_text}</b>" if row == 0 else right_text, s["sign_right"])])
        table = Table(rows, colWidths=[width / 2, width / 2], spaceBefore=14, spaceAfter=12)
        table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return [table]
    return [Paragraph(_markup(block["runs"]), s["body"])]


def replaced_mark(version):
    """The stamp of an older version of a corrected decision (STEP 39): never mistaken for the one in force."""
    return f"VERSIONI {version} — I ZËVENDËSUAR NGA NJË KORRIGJIM"


def render(blocks, status="leshuar", title="Vendim për ndëshkim me gjobë", mark=None):
    """The PDF bytes of the decision's blocks; mark: a stamp of its own (else from the status)."""
    fonts = _register()
    styles = _styles(fonts)
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=letter, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
                                 bottomMargin=MARGIN, title=title, author="Inspektorati Komunal Vushtrri", lang="sq")
    width = letter[0] - 2 * MARGIN
    story = []
    for block in blocks:
        if block["id"] == "fletepagesa":
            story.append(BreakOnFirstPage())
        story.append(KeepTogether(_flowables(block, styles, width)))
    mark = mark or {"draft": "DRAFT — jo e lëshuar", "anuluar": "I ANULUAR"}.get(status)

    def stamp(canvas, _document):
        if mark:
            canvas.saveState()
            canvas.setFont(fonts["sans_bold"], 10)
            canvas.setFillColor(colors.HexColor("#b91c1c"))
            canvas.drawCentredString(letter[0] / 2, letter[1] - MARGIN / 2, mark)
            canvas.restoreState()

    document.build(story, onFirstPage=stamp, onLaterPages=stamp)
    return buffer.getvalue()
