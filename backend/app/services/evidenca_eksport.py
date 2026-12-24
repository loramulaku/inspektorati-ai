"""PDF and Excel exports of the register ("Evidenca e lëndëve") and of the statistical report
("Raporti statistikor"). The documents are official, so they are always in Albanian.
"""

from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.afatet import OTHER_BUCKET
from app.services.procesverbal_pdf import _fonts

EMPTY = "—"
RESULTS = {"ne_proces": "Në proces", "miratuar": "Miratuar", "refuzuar": "Refuzuar",
           "hedhur_poshte": "Hedhur poshtë", "pezulluar": "Pezulluar"}
SUMMARY_RESULTS = [("miratuar", "Miratuara"), ("refuzuar", "Refuzuara"), ("hedhur_poshte", "Hedhur poshtë"),
                   ("pezulluar", "Pezulluara"), ("ne_proces", "Në proces")]
REGISTER_HEADERS = ["Nr.", "Nr. i protokollit", "Parashtruesi", "Përshkrimi i shkurtër", "Afati (ditë)",
                    "Lloji i parashtresës", "Statusi / rezultati", "Data e përfundimit", "Kohëzgjatja (ditë)",
                    "Brenda afatit", "Zyrtari që vendosi", "Nr. i references së dokumentit"]
BUCKET_HEADERS = ["Afati", "Numri i lëndëve", "Numri i ditëve", "Jashtë afatit"]
REPORT_BUCKET_HEADERS = ["Kategoria e afatit", "Numri i lëndëve të shqyrtuara", "Numri i ditëve",
                         "Numri i lëndëve me tejkalim afati"]
SIGNATURE = [("Më", "____________________"), ("Nr. protokollit", "____________________"),
             ("Nënshkrimi", "____________________")]


def _date(value):
    return value.strftime("%d.%m.%Y") if value else EMPTY


def _period(nga, deri):
    if nga and deri:
        return f"{_date(nga)} – {_date(deri)}"
    if nga:
        return f"nga {_date(nga)}"
    if deri:
        return f"deri më {_date(deri)}"
    return "të gjitha lëndët"


def _yes_no(value):
    return EMPTY if value is None else ("Po" if value else "Jo")


def _bucket(value):
    return "Të tjera" if value == OTHER_BUCKET else f"{value} ditë"


def register_cells(row, number):
    officer = row["zyrtari"]
    return [
        number, row["numri_protokollit"] or EMPTY, row["parashtruesi"], row["pershkrimi"], row["afati_dite"],
        row["lloji_parashtreses"]["emri"] if row["lloji_parashtreses"] else EMPTY, RESULTS[row["rezultati"]],
        _date(row["data_perfundimit"]), row["kohezgjatja_dite"] if row["kohezgjatja_dite"] is not None else EMPTY,
        _yes_no(row["brenda_afatit"]), f"{officer['emri']} {officer['mbiemri']}" if officer else EMPTY,
        row["numri_references_dokumentit"] or EMPTY,
    ]


def bucket_rows(categories):
    return [[_bucket(c["afati"]), c["lende"], c["dite"], c["jashte_afatit"]] for c in categories]


def summary_lines(summary):
    by_result = summary["sipas_rezultatit"]
    average = summary["mesatarja_vendosjes"]
    lines = [(label, by_result[key]) for key, label in SUMMARY_RESULTS]
    lines += [
        ("Mesatarja e vendosjes (ditë)", EMPTY if average is None else average),
        ("Gjithsej lëndë", summary["totali"]["lende"]),
        ("Të shqyrtuara", summary["totali"]["te_shqyrtuara"]),
        ("Brenda afatit", summary["brenda_afatit"]),
        ("Jashtë afatit", summary["totali"]["jashte_afatit"]),
        ("Kërkesa", summary["sipas_llojit"]["kerkese"]),
        ("Ankesa", summary["sipas_llojit"]["ankese"]),
    ]
    return lines


def report_lines(report):
    return [
        ("Lëndë të drejtuara", report["te_drejtuara"]),
        ("Lëndë të shqyrtuara", report["te_shqyrtuara"]),
        ("Lëndë të shqyrtuara brenda afatit ligjor", report["brenda_afatit"]),
    ]


# --- PDF ---------------------------------------------------------------------------------------------------

def _styles():
    regular, bold = _fonts()
    return (ParagraphStyle("t", fontName=bold, fontSize=13, alignment=TA_CENTER, spaceAfter=2 * mm),
            ParagraphStyle("s", fontName=regular, fontSize=9, alignment=TA_CENTER, spaceAfter=4 * mm),
            ParagraphStyle("c", fontName=regular, fontSize=7, leading=8.5),
            ParagraphStyle("b", fontName=regular, fontSize=9.5, leading=12), regular, bold)


def _table(rows, widths, font, bold, header_rows=1, size=8, leading=None):
    table = Table(rows, colWidths=widths, repeatRows=header_rows)
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), size),
        ("LEADING", (0, 0), (-1, -1), leading or 1.2 * size),
        ("FONTNAME", (0, 0), (-1, header_rows - 1), bold),
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), colors.HexColor("#E8EEF2")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#8A99A6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return table


def register_pdf(data, nga=None, deri=None):
    title, sub, cell, body, font, bold = _styles()
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title="Evidenca e lëndëve")
    head = [Paragraph(escape(h), cell) for h in REGISTER_HEADERS]
    widths = [w * mm for w in (9, 22, 28, 60, 13, 30, 20, 20, 16, 14, 26, 19)]
    # a value that fits on one line is drawn as plain text (the same font, size and leading): wrapping a
    # Paragraph per cell was most of the export's time (STEP 37: 500 rows 620 ms → see docs/37)
    room = [w - 12 for w in widths]  # Table's default padding is 6 pt on each side

    def fitted(value, column):
        text = str(value)
        if "\n" not in text and stringWidth(text, font, cell.fontSize) <= room[column]:
            return text
        return Paragraph(escape(text), cell)

    rows = [head] + [[fitted(v, c) for c, v in enumerate(register_cells(r, i))]
                     for i, r in enumerate(data["rreshtat"], 1)]
    summary = data["permbledhje"]
    story = [Paragraph("Evidenca e lëndëve", title), Paragraph(escape(_period(nga, deri)), sub),
             _table(rows, widths, font, bold, size=cell.fontSize, leading=cell.leading), Spacer(1, 6 * mm),
             Paragraph("Përmbledhje", body)]
    story.append(_table([["Treguesi", "Numri"]] + [[k, str(v)] for k, v in summary_lines(summary)], [70 * mm, 25 * mm],
                        font, bold, size=8.5))
    story.append(Spacer(1, 4 * mm))
    total = summary["totali"]
    buckets = [BUCKET_HEADERS] + bucket_rows(summary["sipas_afatit"]) + [
        ["Gjithsej", total["te_shqyrtuara"], total["dite"], total["jashte_afatit"]]]
    story.append(_table([[str(v) for v in r] for r in buckets], [35 * mm, 30 * mm, 30 * mm, 30 * mm], font, bold,
                        size=8.5))
    doc.build(story)
    return out.getvalue()


def report_pdf(report):
    title, sub, cell, body, font, bold = _styles()
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title="Raporti statistikor")
    period = report["periudha"]
    story = [Paragraph("Raporti statistikor", title),
             Paragraph(escape(f"Periudha: {_period(period['nga'], period['deri'])}"), sub)]
    story.append(_table([["Treguesi", "Numri"]] + [[k, str(v)] for k, v in report_lines(report)],
                        [120 * mm, 40 * mm], font, bold, size=10))
    story.append(Spacer(1, 6 * mm))
    total = report["totali"]
    rows = bucket_rows(report["sipas_afatit"]) + [
        ["Gjithsej", total["te_shqyrtuara"], total["dite"], total["jashte_afatit"]]]
    head = [Paragraph(escape(h), cell) for h in REPORT_BUCKET_HEADERS]
    story.append(_table([head] + [[str(v) for v in r] for r in rows], [40 * mm, 40 * mm, 35 * mm, 45 * mm],
                        font, bold, size=10))
    story.append(Spacer(1, 18 * mm))
    story.append(_table([[f"{k} {v}" for k, v in SIGNATURE]], [55 * mm, 55 * mm, 55 * mm], font, bold, header_rows=0,
                        size=10))
    story[-1].setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0, colors.white)]))
    doc.build(story)
    return out.getvalue()


# --- Excel -------------------------------------------------------------------------------------------------

BOLD = Font(bold=True)
TITLE = Font(bold=True, size=14)
HEAD_FILL = PatternFill("solid", fgColor="E8EEF2")
THIN = Side(style="thin", color="8A99A6")
GRID = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _write_table(sheet, top, rows, header=True):
    for r, values in enumerate(rows):
        for c, value in enumerate(values, 1):
            cell = sheet.cell(row=top + r, column=c, value=value)
            cell.border = GRID
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if header and r == 0:
                cell.font, cell.fill = BOLD, HEAD_FILL
    return top + len(rows)


def _xlsx(book):
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def register_xlsx(data, nga=None, deri=None):
    book = Workbook()
    sheet = book.active
    sheet.title = "Evidenca"
    sheet["A1"], sheet["A1"].font = "Evidenca e lëndëve", TITLE
    sheet["A2"] = _period(nga, deri)
    rows = [REGISTER_HEADERS] + [register_cells(r, i) for i, r in enumerate(data["rreshtat"], 1)]
    _write_table(sheet, 4, rows)
    for column, width in enumerate((6, 16, 24, 50, 10, 26, 16, 14, 14, 12, 22, 18), 1):
        sheet.column_dimensions[get_column_letter(column)].width = width

    summary_sheet = book.create_sheet("Përmbledhje")
    summary = data["permbledhje"]
    summary_sheet["A1"], summary_sheet["A1"].font = "Përmbledhje", TITLE
    end = _write_table(summary_sheet, 3, [["Treguesi", "Numri"]] + [list(line) for line in summary_lines(summary)])
    total = summary["totali"]
    _write_table(summary_sheet, end + 1, [BUCKET_HEADERS] + bucket_rows(summary["sipas_afatit"]) + [
        ["Gjithsej", total["te_shqyrtuara"], total["dite"], total["jashte_afatit"]]])
    for column, width in enumerate((32, 18, 16, 16), 1):
        summary_sheet.column_dimensions[get_column_letter(column)].width = width
    return _xlsx(book)


def report_xlsx(report):
    book = Workbook()
    sheet = book.active
    sheet.title = "Raporti"
    period = report["periudha"]
    sheet["A1"], sheet["A1"].font = "Raporti statistikor", TITLE
    sheet["A2"] = f"Periudha: {_period(period['nga'], period['deri'])}"
    end = _write_table(sheet, 4, [["Treguesi", "Numri"]] + [list(line) for line in report_lines(report)])
    total = report["totali"]
    end = _write_table(sheet, end + 1, [REPORT_BUCKET_HEADERS] + bucket_rows(report["sipas_afatit"]) + [
        ["Gjithsej", total["te_shqyrtuara"], total["dite"], total["jashte_afatit"]]])
    for i, (label, line) in enumerate(SIGNATURE):
        sheet.cell(row=end + 3, column=1 + i * 2, value=f"{label} {line}")
    for column, width in enumerate((40, 30, 18, 32, 20), 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    return _xlsx(book)
